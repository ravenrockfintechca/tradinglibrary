"""V1.3 research: event-calendar proxies, bounded convex call curves and fixed tail replay.
Do not interpret risk-neutral proxies as physical probabilities or tradable signals."""
import argparse, json, os, re, fcntl
from pathlib import Path
from datetime import datetime,timezone
from io import StringIO
from collections import Counter
import numpy as np
import pandas as pd
from scipy.optimize import linprog
from backtest_v11 import (START,END,HOLDOUT,read_events,read_prices,forward_prices,
                          fundamental_backtest,macro_backtest,summarize,digest)
from backtest_v12 import (archive,load_underlying,normalize_contracts,quote_valid,atomic_json,
                          save_rows,option_summary,refresh_one,refresh,run as run_v12,COLS)
BLS={"CPI":"https://www.bls.gov/bls/news-release/cpi.htm","NFP":"https://www.bls.gov/bls/news-release/empsit.htm"}
ECB="https://www.ecb.europa.eu/pub/pdf/annex/Dataset_EA-MPD.xlsx"
BOJ="https://www.boj.or.jp/en/mopo/mpmdeci/state_{year}/index.htm"
RATES="https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS3MO"
STOCKS={"AAPL":"0000320193","MSFT":"0000789019","NVDA":"0001045810","META":"0001326801",
        "GOOG":"0001652044","ORCL":"0001341439","CRM":"0001108524","ADBE":"0000796343",
        "ACN":"0001467373","NFLX":"0001065280","TSLA":"0001318605","AMZN":"0001018724"}
PUB="https://pubmarks.github.io/datasets/stocks/{ticker}/ohlcv.csv"
SEC="https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
MIN_HISTORY=20
EDGE_RATIO=1.5
FEE=.65
GRID=np.array([-.03,0,.03])

def bls_dates(p,name):
    tag="cpi" if name=="CPI" else "empsit"
    ds=sorted(set(re.findall(rf"{tag}_(\d{{8}})\.htm",p.read_text(),re.I)))
    if not ds: raise ValueError("empty BLS archive")
    return pd.DatetimeIndex(pd.to_datetime(ds,format="%m%d%Y",errors="raise")).sort_values()

def ecb_events(p):
    d=pd.read_excel(p,sheet_name="Monetary Event Window")
    d.columns=[str(c).strip() for c in d.columns]
    d["date"]=d["date"].map(lambda x: pd.to_datetime(x,format="%d/%m/%Y",errors="raise") if isinstance(x,str) and "/" in x else pd.Timestamp(x)).dt.normalize()
    if d.date.duplicated().any(): raise ValueError("duplicate ECB event")
    return d.sort_values("date")

def boj_dates(p):
    tables=pd.read_html(StringIO(p.read_text()))
    d=next(t for t in tables if "Date" in t and "Title" in t)
    # Official statement date archive; duplicate references same date removed.
    d=d[~d.Title.astype(str).str.startswith("(Reference)")]
    dates=pd.to_datetime(d.Date.astype(str).str.replace("\xa0"," ",regex=False).str.replace("Sept.","Sep.",regex=False),format="mixed",errors="raise")
    return pd.DatetimeIndex(dates).unique().sort_values()

def rates(p):
    d=pd.read_csv(p)
    s=pd.Series(pd.to_numeric(d.DGS3MO,errors="coerce").to_numpy()/100,index=pd.to_datetime(d.observation_date)).dropna().sort_index()
    if s.empty or s.index.duplicated().any():raise ValueError("bad rate series")
    return s

def prior_rate(s,day):
    x=s[s.index<day]
    if x.empty or (day-x.index[-1]).days>10: return None
    return float(x.iloc[-1])

def calendar(raw,base):
    records=[]; status={}
    def add(name,ds,source):
        ds=pd.DatetimeIndex(ds).unique().sort_values()
        ds=ds[(ds>=START)&(ds<=END)]
        status[name]={"source":source,"dates":len(ds),"first":str(ds.min().date()) if len(ds) else None,"last":str(ds.max().date()) if len(ds) else None}
        records.extend({"date":d,"family":name} for d in ds)
    add("FOMC",read_events(base/"USMPD.xlsx").query("unscheduled == 0").date,"SF Fed scheduled flag")
    for n in ("CPI","NFP"):
        p=raw/(n.lower()+".html")
        if p.exists():add(n,bls_dates(p,n),BLS[n])
        else:status[n]={"status":"DATA_GATED"}
    if (raw/"ECB.xlsx").exists():add("ECB",ecb_events(raw/"ECB.xlsx").date,ECB)
    else:status["ECB"]={"status":"DATA_GATED"}
    bj=[boj_dates(p) for p in sorted(raw.glob("boj_20*.html"))]
    if bj:add("BOJ",pd.DatetimeIndex([d for x in bj for d in x]),"BOJ official statement dates; historical schedule publication not verified")
    else:status["BOJ"]={"status":"DATA_GATED"}
    return pd.DataFrame(records).drop_duplicates().sort_values(["date","family"]),status

def pair_quotes(g,spot,rate,day):
    """Observed paired quotes with local forward proxy. SPY American exercise is a limitation."""
    g=g.copy()
    valid=(g.bid>0)&(g.ask>=g.bid)&(g.ask_size>0)&(g.bid_size>0)&((g.ask-g.bid)/g.ask<=.25)&np.isfinite(g.implied_volatility)&(g.implied_volatility>0)&(g.implied_volatility<5)
    g=g[valid]
    if g.empty:return None
    c=g[g.type=="call"].set_index("strike");p=g[g.type=="put"].set_index("strike")
    if c.index.duplicated().any() or p.index.duplicated().any(): return None
    both=c.index.intersection(p.index).sort_values()
    if len(both)<7:return None
    c,p=c.loc[both],p.loc[both]
    k=both.to_numpy(float); T=(g.expiry.iloc[0]-day).days/365
    if T<=0:return None
    df=np.exp(-rate*T); cm=(c.bid+c.ask).to_numpy()/2;pm=(p.bid+p.ask).to_numpy()/2
    near=abs(k/spot-1)<=.02
    if near.sum()<3:return None
    forwards=k[near]+(cm[near]-pm[near])/df
    F=float(np.median(forwards))
    if not .95*spot<F<1.05*spot:return None
    iv=(c.implied_volatility.to_numpy()+p.implied_volatility.to_numpy())/2
    logk=np.log(k/F)
    if logk[0]>GRID[0] or logk[-1]<GRID[-1]:return None
    w=np.interp(GRID,logk,iv**2*T)
    return dict(k=k,F=F,T=T,df=df,w=w,c=c,p=p,expiry=g.expiry.iloc[0])

def convex_cdf(k,bid,ask,df):
    """Bounded LP: monotone convex calls, slope [-discount,0]. No extrapolated tails."""
    k,bid,ask=map(lambda x:np.asarray(x,float),(k,bid,ask))
    n=len(k)
    if n<7 or not np.isfinite([k,bid,ask]).all() or np.any(np.diff(k)<=0) or np.any(bid<0) or np.any(bid>ask) or df<=0:return None
    mid=(bid+ask)/2; obj=np.r_[np.zeros(n),np.ones(n)]
    A=[];b=[]
    for i in range(n):
        a=np.zeros(2*n);a[i]=1;a[n+i]=-1;A.append(a);b.append(mid[i])
        a=np.zeros(2*n);a[i]=-1;a[n+i]=-1;A.append(a);b.append(-mid[i])
    slopes=[]
    for i,h in enumerate(np.diff(k)):
        a=np.zeros(2*n);a[i]=-1/h;a[i+1]=1/h;slopes.append(a)
        A.extend([a,-a]);b.extend([0,df])
    for i in range(len(slopes)-1):A.append(slopes[i]-slopes[i+1]);b.append(0)
    res=linprog(obj,A_ub=np.array(A),b_ub=np.array(b),bounds=list(zip(bid,ask))+[(0,None)]*n,method="highs")
    if not res.success:return None
    price=res.x[:n];cdf=1+np.diff(price)/np.diff(k)/df
    if np.min(cdf)<-1e-7 or np.max(cdf)>1+1e-7 or np.min(np.diff(cdf))<-1e-7:return None
    return {"cdf":np.clip(cdf,0,1),"strikes":k,"interior_mass":float(cdf[-1]-cdf[0]),"left_unresolved":float(cdf[0]),"right_unresolved":float(1-cdf[-1]),"fit_mae":float(np.mean(abs(price-mid)))}

def density_slice(s):
    k=s["k"];c=s["c"]
    # Fixed observed moneyness interval; no extrapolation, nor forced probability normalization.
    idx=np.flatnonzero(abs(k/s["F"]-1)<=.10)
    if len(idx)>61:idx=idx[np.argsort(abs(k[idx]-s["F"]))[:61]];idx=np.sort(idx)
    fit=convex_cdf(k[idx],c.bid.to_numpy()[idx],c.ask.to_numpy()[idx],s["df"])
    if fit is None:return None
    q=fit["cdf"]; ks=fit["strikes"]
    if q[0]>.25 or q[-1]<.75:return None
    # CDF jumps at interior knots; select first strike crossing each quantile.
    put=float(ks[1+np.searchsorted(q,.25)]);call=float(ks[1+np.searchsorted(q,.75)])
    if not put<s["F"]<call:return None
    return {**fit,"put_strike":put,"call_strike":call}

def event_variance(a,b,c):
    # All terms at common log-moneyness; local background slope from later post-event interval.
    if not a["T"]<b["T"]<c["T"]: return None
    W=np.stack([a["w"],b["w"],c["w"]])
    if np.any(np.diff(W,axis=0)<-1e-9):return None
    background=(W[2,1]-W[1,1])/(c["T"]-b["T"])
    event=float(W[1,1]-W[0,1]-background*(b["T"]-a["T"]))
    return event,float(background),W

def slices(g,day,event,spot,rate):
    results={}
    # Nearest available dates on both sides followed by next expiry. Do not select by later outcomes.
    exp=sorted(x for x in g.expiry.unique() if day<x<=day+pd.Timedelta(days=45))
    before=[x for x in exp if x<event];after=[x for x in exp if event<x<=event+pd.Timedelta(days=14)]
    if not before or not after:return None
    a=before[-1];b=after[0];later=[x for x in exp if x>b]
    if not later:return None
    for e in (a,b,later[0]):
        v=pair_quotes(g[g.expiry==e],spot,rate,day)
        if v is None:return None
        results[e]=v
    return tuple(results.values())

def load_year(files,dates):
    # Year partition and narrow early maturity filter; no all-history in-memory concat.
    parts=[]
    for f in files:
        if not f.name.startswith("options_"):continue
        y=f.stem[-4:];ds=[d.strftime("%Y-%m-%d") for d in dates if str(d.year)==y]
        if not ds:continue
        d=pd.read_parquet(f,columns=COLS+["implied_volatility"],filters=[("date","in",ds)])
        d=d[(pd.to_datetime(d.expiration)-pd.to_datetime(d.date)).dt.days.between(0,45)]
        parts.append(normalize_contracts(d))
    x=pd.concat(parts,ignore_index=True) if parts else pd.DataFrame()
    return {d:g for d,g in x.groupby("date")} if not x.empty else {}

def event_replay(cal,files,spot,rate_series):
    rows=[];selected=[];audit=[];features=[];hist={};pending=[];sessions=spot.index
    unique=cal.groupby("date").family.agg(lambda x:tuple(sorted(set(x))))
    for year in range(2011,2026):
        event_days=[d for d in unique.index if d.year==year and d in sessions]
        needed=set(event_days)
        for d in event_days: needed.update(sessions[sessions<d][-2:])
        groups=load_year(files,needed)
        for d in sorted(event_days):
            fs=unique.loc[d]; family="+".join(fs); prev=sessions[sessions<d]
            if len(prev)<2:continue
            signal,entry=prev[-2:]; rec={"event":str(d.date()),"family":family,"signal":str(signal.date()),"entry":str(entry.date())}
            def reject(reason):audit.append({**rec,"status":reason})
            # Use only completed event returns before signal; overlapping dates not double-counted.
            for when,f,val in list(pending):
                if when<signal:hist.setdefault(f,[]).append(val);pending.remove((when,f,val))
            if len(fs)>1:reject("MULTI_EVENT_COLLISION");continue
            f=fs[0]
            pending.append((d,f,float(np.log(spot.loc[d]/spot.loc[entry])**2)))
            if signal not in groups or entry not in groups:reject("MISSING_PRE_EVENT_CHAIN");continue
            r=prior_rate(rate_series,signal)
            if r is None:reject("MISSING_RATE");continue
            sl=slices(groups[signal],signal,d,float(spot.loc[signal]),r)
            if sl is None:reject("NO_VALID_BRACKETING_SURFACE");continue
            a,b,c=sl
            ev=event_variance(a,b,c)
            if ev is None:reject("CALENDAR_VARIANCE_VIOLATION");continue
            variance,background,w=ev
            fit=density_slice(b)
            if fit is None:reject("NO_FEASIBLE_BOUNDED_RND_QUANTILES");continue
            history=hist.get(f,[])
            realized=float(np.mean(history[-40:])) if len(history)>=MIN_HISTORY else None
            gate=realized is not None and variance>0 and realized>EDGE_RATIO*variance
            feat={**rec,"event_variance_proxy":variance,"background_annual_variance":background,"pre_expiry":str(a["expiry"].date()),
                  "post_expiry":str(b["expiry"].date()),"later_expiry":str(c["expiry"].date()),"w_pre":float(w[0,1]),"w_post":float(w[1,1]),"w_later":float(w[2,1]),
                  "interior_mass":fit["interior_mass"],"left_unresolved":fit["left_unresolved"],"right_unresolved":fit["right_unresolved"],"forward_proxy":b["F"],
                  "put_strike":fit["put_strike"],"call_strike":fit["call_strike"],"past_event_variance_proxy":realized,"train_n":len(history),"gate":bool(gate)}
            features.append(feat)
            # Quantile strangle selected at signal, same IDs (no re-strike on entry).
            ids=[b["p"].loc[fit["put_strike"],"contract_id"],b["c"].loc[fit["call_strike"],"contract_id"]]
            def exact(day):
                g=groups.get(day)
                if g is None:return None
                x=g[g.contract_id.isin(ids)]
                return x if len(x)==2 else None
            aa=exact(entry)
            if aa is None or not all(quote_valid(x) for x in aa.itertuples()):reject("INVALID_ENTRY");continue
            debit=float(100*aa.ask.sum()+2*FEE)
            bb=exact(d)
            if bb is None or not all(quote_valid(x,"exit") for x in bb.itertuples()):reject("UNRESOLVED_EXIT");continue
            pnl=float(100*bb.bid.sum()-2*FEE-debit)
            row={**feat,"exit":str(d.date()),"contracts":"|".join(ids),"debit_usd":debit,"pnl_usd":pnl,"return_net":pnl/debit}
            rows.append(row)
            if gate:selected.append(row)
            audit.append({**rec,"status":"COMPLETED_SELECTED" if gate else "COMPLETED_BASELINE"})
        print("YEAR",year,"features",len(features),"baseline",len(rows),"selected",len(selected),flush=True)
    return rows,selected,audit,features

def surface_example(features,files,spot,rate_series,out):
    """Latest eligible historical feature, selected chronologically, never by P&L."""
    if not features:return None
    f=max(features,key=lambda x:x["signal"]); signal=pd.Timestamp(f["signal"]); event=pd.Timestamp(f["event"])
    g=load_year(files,[signal]).get(signal)
    sl=slices(g,signal,event,float(spot.loc[signal]),prior_rate(rate_series,signal))
    a,b,c=sl; fit=density_slice(b)
    grid=[{"signal":f["signal"],"expiry":str(v["expiry"].date()),"log_forward_moneyness":float(k),
           "total_variance":float(w),"implied_volatility_proxy":float(np.sqrt(w/v["T"]))}
          for v in sl for k,w in zip(GRID,v["w"])]
    cdf=[{"strike_left":float(l),"strike_right":float(r),"cdf_proxy":float(q)}
         for l,r,q in zip(fit["strikes"][:-1],fit["strikes"][1:],fit["cdf"])]
    mass=[{"strike":float(k),"probability_mass_proxy":float(q)}
          for k,q in zip(fit["strikes"][1:-1],np.diff(fit["cdf"]))]
    save_rows(out/"surface_grid.csv",grid);save_rows(out/"rnd_cdf.csv",cdf);save_rows(out/"rnd_interior_mass.csv",mass)
    return {"signal":f["signal"],"event":f["event"],"expiry":f["post_expiry"],"grid_nodes":len(grid),
            "cdf_intervals":len(cdf),"interior_mass":fit["interior_mass"],"left_unresolved":fit["left_unresolved"],
            "right_unresolved":fit["right_unresolved"],"fit_mae":fit["fit_mae"],"selection":"latest eligible signal; not P&L based"}


def macro_proxy(cal,prices):
    """Post-event observed close reaction, then next-session close entry. Not consensus surprise."""
    rows=[];hist={}
    for d,group in cal.groupby("date"):
        if d not in prices.index:continue
        prev=prices.loc[prices.index<d]
        if prev.empty:continue
        ret=float(np.log(prices.loc[d]/prev.iloc[-1]))
        for f in group.family:
            h=hist.setdefault(f,[])
            if len(h)>=30:
                scale=np.std(h[-60:],ddof=1)
                if scale>0:
                    z=(ret-np.mean(h[-60:]))/scale
                    if abs(z)>=1.5:
                        v=forward_prices(prices,d)
                        if v and str(v[1].date())<=END:
                            ent,ex,p,q=v;direction=-int(np.sign(z))
                            rows.append({"family":f,"event":str(d.date()),"entry":str(ent.date()),"exit":str(ex.date()),"z":float(z),"direction":direction,"return_net":direction*(q/p-1)-.001})
            h.append(ret)
    return rows

def grouped_metrics(rows,key,fn=summarize):
    return {str(k):fn([r for r in rows if r[key]==k]) for k in sorted(set(r[key] for r in rows))}

def fundamental_pool(raw,base):
    rows=[];status={}
    for ticker,cik in STOCKS.items():
        p=base/"AAPL_pubmarks.csv" if ticker=="AAPL" else raw/(ticker+".csv")
        f=base/"apple.json" if ticker=="AAPL" else raw/(ticker+".json")
        if not p.exists() or not f.exists():status[ticker]={"status":"DATA_GATED"};continue
        try:
            s=read_prices(p,"close");j=json.loads(f.read_text())
            if int(j["cik"])!=int(cik):raise ValueError("CIK mismatch")
            r,m=fundamental_backtest(j,s)
            rows.extend({**x,"ticker":ticker} for x in r)
            status[ticker]={"status":"REPLAYED","price_rows":len(s),"first":str(s.index.min().date()),"last":str(s.index.max().date()),"metrics":summarize(r),**m}
        except Exception as exc:status[ticker]={"status":"DATA_GATED","error":type(exc).__name__}
    return rows,status

def refresh_extended(raw,contact):
    raw.mkdir(parents=True,exist_ok=True); status={}
    items=[("CPI",BLS["CPI"],raw/"cpi.html",lambda p:bls_dates(p,"CPI"),None),
           ("NFP",BLS["NFP"],raw/"nfp.html",lambda p:bls_dates(p,"NFP"),None),
           ("ECB",ECB,raw/"ECB.xlsx",ecb_events,None),("rates",RATES,raw/"rates.csv",rates,None)]
    for y in range(2011,datetime.now().year+1):
        p=raw/f"boj_{y}.html"
        if y==datetime.now().year or not p.exists():items.append((f"BOJ_{y}",BOJ.format(year=y),p,boj_dates,None))
    for t,cik in STOCKS.items():
        if t=="AAPL":continue
        items.append((t+"_price",PUB.format(ticker=t),raw/(t+".csv"),lambda p:read_prices(p,"close"),None))
        if contact and "@" in contact:items.append((t+"_facts",SEC.format(cik=cik),raw/(t+".json"),lambda p,c=cik:assert_cik(p,c),contact))
        else:status[t+"_facts"]={"status":"CONTACT_REQUIRED","cached":(raw/(t+".json")).exists()}
    # Keep request pacing for SEC; all calls sequential, validated atomic refresh.
    for key,url,path,validator,agent in items:
        try:refresh_one(url,path,validator,agent or "Z Event Lab research");status[key]={"status":"REFRESHED","sha256":digest(path)}
        except Exception as exc:status[key]={"status":"REFRESH_FAILED","cached":path.exists(),"error_type":type(exc).__name__}
    atomic_json(raw/"refresh_status_v13.json",status)
    return status

def assert_cik(p,c):
    j=json.loads(p.read_text())
    if int(j["cik"])!=int(c):raise ValueError("CIK mismatch")
    return j["facts"]["us-gaap"]

def run(root,download=False,extended=None):
    root=Path(root);base=root/"raw";raw=Path(extended) if extended else base/"v13";out=root/"backtest_v13";out.mkdir(parents=True,exist_ok=True)
    files,arch,n=archive(base,download);u=load_underlying(base/"archive"/"underlying_prices.parquet")
    cal,status=calendar(raw,base)
    baseline,selected,audit,features=event_replay(cal,files,u.close,rates(raw/"rates.csv")) if (raw/"rates.csv").exists() else ([],[],[],[])
    example=surface_example(features,files,u.close,rates(raw/"rates.csv"),out) if features else None
    macro=macro_proxy(cal,u.adjusted_close)
    ecb=[]
    if (raw/"ECB.xlsx").exists():
        ec=ecb_events(raw/"ECB.xlsx").rename(columns={"OIS_2Y":"rate","STOXX50":"reaction"})
        if {"rate","reaction"}<=set(ec):
            for c in ("rate","reaction"):ec[c]=pd.to_numeric(ec[c],errors="coerce")
            ecb=macro_backtest(ec,u.adjusted_close)
    fund,pool=fundamental_pool(raw,base)
    for name,rows in [("event_baseline",baseline),("event_selected",selected),("event_audit",audit),("surface_features",features),("macro_event_proxy",macro),("ecb_residual",ecb),("fundamental_pool",fund)]:
        save_rows(out/(name+".csv"),rows)
    cal.to_csv(out/"calendar.csv",index=False)
    report={"version":"1.3","utc":datetime.now(timezone.utc).isoformat(),"live_orders":False,"archive_rows":n,"archive_commit":"4b8be62fb9bfa8463f49d82639ba39bb22c95478",
            "window":{"start":START,"holdout":HOLDOUT,"end":END},"event_calendar":status,"calendar_rows":len(cal),
            "options":{"status":"REPLAY_RESEARCH" if baseline else "DATA_GATED","feature_count":len(features),"audit":dict(Counter(r["status"] for r in audit)),
                       "surface_example":example,"baseline":option_summary(baseline),"selected":option_summary(selected),"baseline_by_event":grouped_metrics(baseline,"family",option_summary),"selected_by_event":grouped_metrics(selected,"family",option_summary)},
            "macro_close_proxy":{"metrics":summarize(macro),"by_event":grouped_metrics(macro,"family"),"ecb_ois_equity_residual":summarize(ecb)},
            "fundamental_pool":{"metrics":summarize(fund),"symbols":pool},
            "source_manifest":[{"name":p.name,"sha256":digest(p),"bytes":p.stat().st_size} for p in sorted(raw.glob("*")) if p.is_file() and p.suffix in (".csv",".html",".xlsx",".json")],
            "limitations":["SPY American-style quotes, vendor IV and local put-call forward/European convex CDF are proxies; no full density or exact probability; no global surface arbitrage guarantee","Event calendars are ex-post, not archived announcement availability; BOJ dates may include unscheduled releases; no consensus surprise for CPI/NFP/BOJ","Returns are research quote replay or daily close proxy; no portfolio metrics, no live qualification","2020–2025 is historical temporal holdout, not prospectively unseen after project design; fixed rules not tuned on results","Stock pool selected from currently surviving names; accession-based reported revenue changes, not analyst revisions"]}
    atomic_json(out/"report.json",report);return report

def main():
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab")
    p.add_argument("--extended",type=Path);p.add_argument("--refresh",action="store_true");p.add_argument("--download-archive",action="store_true");a=p.parse_args()
    a.state.mkdir(parents=True,exist_ok=True);base=a.state/"raw";raw=a.extended or base/"v13"
    contact=os.environ.get("SEC_USER_AGENT");conf=a.state/"sec_user_agent.txt"
    if not contact and conf.exists():contact=conf.read_text().strip()
    token=os.environ.get("MARKETDATA_TOKEN");tf=a.state/"marketdata_token.txt"
    if not token and tf.exists(): token=tf.read_text().strip()
    with (a.state/"v12.lock").open("a") as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise SystemExit("Existing research data job running")
        if a.refresh:
            refresh(base,contact,True,token);refresh_extended(raw,contact)
        if a.refresh or a.download_archive: run_v12(a.state,a.download_archive)
        print(json.dumps(run(a.state,a.download_archive,raw),indent=2,allow_nan=False))
if __name__=="__main__":main()
