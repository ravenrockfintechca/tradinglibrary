"""V18 offline cross-asset transmission, sign-restricted shock proxy and SSVI spreads."""
import argparse,fcntl,json,hashlib
from pathlib import Path
from collections import Counter
from datetime import datetime,timezone
import numpy as np
import pandas as pd
from backtest_v11 import digest,fetch
from backtest_v12 import atomic_json,save_rows,blob_check
from backtest_v13 import calendar,ecb_events,pair_quotes,rates,prior_rate
from backtest_v14 import load,fit_surface,ssvi,MAX_IV_RMSE
from backtest_v16 import contract,cashflow
from backtest_v17 import extend_inputs,stats
START="2016-01-01";END="2025-12-31"
PERIODS={"backcast":("2016-01-01","2019-12-31"),"development":("2020-01-01","2022-12-31"),"holdout":("2023-01-01","2025-12-31")}
IDS=("DGS2","DGS5","DGS10","DGS30","DTWEXBGS")
GOLD={"XAUUSD.csv":("https://raw.githubusercontent.com/FeziweMelvin/XAUUSD-Gold-Price/main/XAU_1d_data.csv",289359,"31236e0f8587e164be3598d2027b2e51c35ef4dc"),
      "gold2025.csv":("https://raw.githubusercontent.com/Touhid-HZ/xauusd-tick-data-2025/main/data/daily/XAUUSD_2025_daily_ohlcv.csv",24135,"050909b933852e971e5c59d533dc64b76797030b")}
# Prior to results: 1 bp min rate shock, 3 sessions post-entry, near 7-14 and far 21-45 DTE;
# compare ungated vs SSVI near-IV premium >=2 percentage points. One contract per leg.
def source_url(i):return "https://fred.stlouisfed.org/graph/fredgraph.csv?id="+i+"&cosd=2015-01-01&coed=2025-12-31"
def prepare(raw):
    raw.mkdir(parents=True,exist_ok=True)
    for i in IDS:fetch(source_url(i),raw/(i+".csv"))
    for n,(url,sz,sha) in GOLD.items():
        fetch(url,raw/n)
        if not blob_check(raw/n,{"bytes":sz,"git_blob_sha1":sha}):raise ValueError("gold archive hash changed "+n)
def series(f,date,value,sep=","):
    x=pd.read_csv(f,sep=sep); t=pd.to_datetime(x[date],errors="raise").dt.normalize()
    s=pd.Series(pd.to_numeric(x[value],errors="coerce").to_numpy(),index=t).dropna().sort_index()
    if s.index.has_duplicates or not np.isfinite(s).all():raise ValueError("invalid "+str(f))
    return s
def load_macro(raw):
    a={i:series(raw/(i+".csv"),"observation_date",i) for i in IDS}
    for n,(url,sz,sha) in GOLD.items():
        if not blob_check(raw/n,{"bytes":sz,"git_blob_sha1":sha}):raise ValueError("unverified gold archive "+n)
    g=series(raw/"XAUUSD.csv","Date","Close",";");h=series(raw/"gold2025.csv","date","close")
    # Separate source by year: never compute a return across the boundary.
    a["XAUUSD"]=pd.concat([g[g.index.year<2025],h[h.index.year==2025]]).sort_index()
    if (a["XAUUSD"]<=0).any() or (a["DTWEXBGS"]<=0).any():raise ValueError("invalid prices")
    common=g.index.intersection(h.index)
    cross={"overlap":len(common),"median_abs_pct_diff":float(np.median(abs(g.loc[common]/h.loc[common]-1))*100)}
    a["SLOPE_2S10S"]=a["DGS10"]-a["DGS2"];a["SLOPE_5S30S"]=a["DGS30"]-a["DGS5"]
    return a,cross
def classify(rate_bp,equity):
    if not np.isfinite([rate_bp,equity]).all() or abs(rate_bp)<1 or equity==0:return None
    return "INFORMATION_PROXY" if rate_bp*equity>0 else "POLICY_PROXY"
def shocks(root,ext):
    cal,_=calendar(ext,root/"raw");counts=cal.groupby("date").family.nunique()
    f=pd.read_excel(root/"raw/USMPD.xlsx",sheet_name="Monetary Events");e=ecb_events(ext/"ECB.xlsx")
    out=[]
    for name,df,daycol,rcol,ecol,scale in [("FOMC",f[f.Unscheduled.eq(0)],"Date","UST2Y","SP500",100),("ECB",e,"date","OIS_2Y","STOXX50",1)]:
        for _,r in df.iterrows():
            day=pd.Timestamp(r[daycol]).normalize();rb=float(r[rcol])*scale;eq=float(r[ecol]);c=classify(rb,eq)
            if c is None or not START<=str(day.date())<=END or counts.get(day,0)!=1:continue
            out.append({"event":str(day.date()),"family":name,"shock":c,"rate_bp":rb,"equity_window":eq,"direction":int(np.sign(eq))})
    return sorted(out,key=lambda x:x["event"])
def response(s,signal,entry,exit,asset):
    # no forward-fill, no return across gold source boundary, no yield converted to bond return
    if asset=="XAUUSD" and signal.year!=exit.year and exit.year==2025:return None
    if any(d not in s.index for d in (signal,entry,exit)):return None
    if asset.startswith(("DGS","SLOPE")):return float((s.loc[exit]-s.loc[entry])*100)
    a,b=s.loc[entry],s.loc[exit]
    if min(a,b)<=0:return None
    return float(np.log(b/a)*100)
def transmission(events,seriesmap,spot):
    res=[]
    for e in events:
        d=pd.Timestamp(e["event"])
        if d not in spot.index:continue
        after=spot.index[spot.index>d]
        if len(after)<6 or after[5]>pd.Timestamp(END):continue
        for name,s in seriesmap.items():
            # fixed baseline directions: equities follow local announcement equity,
            # US yields follow local rates (hypothesis for ECB); USD opposite for ECB;
            # gold opposite USD. Curve slope reported unsigned.
            rs=np.sign(e["rate_bp"]);usd=rs if e["family"]=="FOMC" else -rs
            sign=rs if name.startswith("DGS") else usd if name=="DTWEXBGS" else -usd if name=="XAUUSD" else e["direction"] if name in ("SPY","QQQ","IWM") else 1
            for hold in (1,3,5):
                v=response(s,d,after[0],after[hold],name)
                if v is not None:res.append({**e,"asset":name,"horizon":hold,"entry":str(after[0].date()),"exit":str(after[hold].date()),"raw":v,"signed":float(sign*v)})
    return res
def surface(g,spot,r,day):
    slices=[]
    for exp,gg in g.groupby("expiry"):
        if exp<=day:continue
        s=pair_quotes(gg,spot,r,day)
        if s is not None:slices.append(s)
    fit=fit_surface(slices)
    if not fit or fit["iv_rmse"]>MAX_IV_RMSE:return None,None
    return slices,fit
def choose(slices,fit,day,exit,spot,side,variant):
    # deterministic expiries closest to lower bucket bound and strictly before/after exit constraints
    near=[(i,s) for i,s in enumerate(slices) if 7<= (s["expiry"]-day).days<=14 and s["expiry"]>exit+pd.Timedelta(days=1)]
    far=[(i,s) for i,s in enumerate(slices) if 21<=(s["expiry"]-day).days<=45]
    if not near or not far:return None,"NO_EXPIRY"
    i,n=near[0];j,f=far[0]
    nn=n["c"] if side=="call" else n["p"];ff=f["c"] if side=="call" else f["p"]
    if variant=="CALENDAR":
        ks=sorted(set(nn.index)&set(ff.index))
        if not ks:return None,"NO_COMMON_STRIKE"
        k1=k2=min(ks,key=lambda k:(abs(k-spot),k))
    else:
        k2=min(ff.index,key=lambda k:(abs(k-spot),k));target=spot*(1.01 if side=="call" else .99)
        ks=[k for k in nn.index if (k>k2 if side=="call" else k<k2)]
        if not ks:return None,"NO_DIAGONAL_STRIKE"
        k1=min(ks,key=lambda k:(abs(k-target),k))
    # No extrapolated strike choice; use model only on observed paired strikes.
    v1=float(np.sqrt(ssvi(np.log(k1/n["F"]),fit["theta"][i],fit["eta"],fit["rho"])/n["T"]))
    v2=float(np.sqrt(ssvi(np.log(k2/f["F"]),fit["theta"][j],fit["eta"],fit["rho"])/f["T"]))
    return {"legs":[(str(ff.loc[k2,"contract_id"]),1),(str(nn.loc[k1,"contract_id"]),-1)],"short_iv":v1,"long_iv":v2,"premium":v1-v2,"gate":bool(v1-v2>=.02),"near_expiry":str(n["expiry"].date()),"far_expiry":str(f["expiry"].date()),"short_strike":float(k1),"long_strike":float(k2)},None
def replay(files,spot,events,rs,ticker):
    out=[];audit=[]
    for year in range(2016,2026):
        book=[];needed=set()
        for e in events:
            day=pd.Timestamp(e["event"])
            if day.year!=year or day not in spot.index:continue
            a=spot.index[spot.index>day]
            if len(a)<4 or a[3]>pd.Timestamp(END):continue
            entry,exit=a[0],a[3];book.append((e,day,entry,exit));needed.update((day,entry,exit))
        groups=load(files,needed,ticker)
        for e,day,entry,exit in book:
            base={**e,"ticker":ticker,"entry":str(entry.date()),"exit":str(exit.date())}
            rr=prior_rate(rs,day);g=groups.get(day)
            slices,fit=surface(g,float(spot.loc[day]),rr,day) if g is not None and rr is not None else (None,None)
            for var in ("CALENDAR","DIAGONAL"):
                b={**base,"variant":var}
                if fit is None:audit.append({**b,"status":"SURFACE_REJECT"});continue
                p,err=choose(slices,fit,day,exit,float(spot.loc[day]),"call" if e["direction"]>0 else "put",var)
                if p is None:audit.append({**b,"status":err});continue
                legs=p.pop("legs");b.update(p);b["iv_rmse"]=fit["iv_rmse"]
                b["contracts"]="|".join(c for c,_ in legs)
                op=cashflow(legs,groups.get(entry),True)
                if op is None or op>=0:audit.append({**b,"status":"INVALID_ENTRY"});continue
                b["risk"]=-op
                cl=cashflow(legs,groups.get(exit),False)
                if cl is None:audit.append({**b,"status":"UNRESOLVED_EXIT"});continue
                out.append({**b,"pnl":op+cl});audit.append({**b,"status":"COMPLETED"})
        print(ticker,year,len(out),flush=True)
    return out,audit
def split(rows,lo,hi):return [r for r in rows if lo<=r["event"]<=hi and r.get("exit",r["event"])<=hi]
def report_options(rows,audit):
    ret={}
    for v in ("CALENDAR","DIAGONAL"):
        for mode in ("BASE","SSVI_GATE"):
            k=v+"_"+mode;pred=lambda x:x["variant"]==v and (mode=="BASE" or x.get("gate",False))
            a=[x for x in audit if pred(x)];r=[x for x in rows if pred(x)]
            missing=[{**x,"pnl":-x["risk"]} for x in a if x["status"]=="UNRESOLVED_EXIT"]
            ret[k]={"quote":stats(r),"debit_loss_scenario":stats(r+missing),"audit":dict(Counter(x["status"] for x in a))}
    return ret
def report_trans(rows):
    out={}
    for a in sorted(set(x["asset"] for x in rows)):
        out[a]={}
        for family in ("ALL","FOMC","ECB"):
            for shock in ("ALL","POLICY_PROXY","INFORMATION_PROXY"):
                for n in (1,3,5):
                    g=[r for r in rows if r["asset"]==a and r["horizon"]==n and (family=="ALL" or r["family"]==family) and (shock=="ALL" or r["shock"]==shock)]
                    if g:
                        v=stats(g,"signed",False);v["raw_mean"]=float(np.mean([r["raw"] for r in g]));out[a][f"{family}_{shock}_H{n}"]=v
    return out
def run(root,ext,raw,archive):
    out=root/"backtest_v18";out.mkdir(parents=True,exist_ok=True)
    a,goldcheck=load_macro(raw);ev=shocks(root,ext);rs=rates(ext/"rates.csv")
    manifest={i:dict(n=len(s.loc[START:END]),first=str(s.loc[START:END].index.min().date()),last=str(s.loc[START:END].index.max().date())) for i,s in a.items()}
    report={"version":"1.8","utc":datetime.now(timezone.utc).isoformat(),"source_hashes":{n:digest(raw/n) for n in [*(i+".csv" for i in IDS),*GOLD]},"event_source_hashes":{p.name:digest(p) for p in (root/"raw/USMPD.xlsx",ext/"ECB.xlsx",ext/"rates.csv")},"daily_coverage":manifest,"gold_overlap":goldcheck,"events":dict(Counter(e["family"]+"_"+e["shock"] for e in ev)),"assets":{}}
    save_rows(out/"shocks.csv",ev);rows=[];audit=[];spots={}
    for t in ("SPY","QQQ","IWM"):
        files,spot,meta=extend_inputs(root,t,archive,False);spots[t]=spot
        rr,aa=replay(files,spot,ev,rs,t);rows+=rr;audit+=aa
        save_rows(out/(t+"_trades.csv"),rr);save_rows(out/(t+"_audit.csv"),aa)
        report["assets"][t]={k:report_options(split(rr,*p),split(aa,*p)) for k,p in PERIODS.items()}
    tr=transmission(ev,{**a,**spots},spots["SPY"]);save_rows(out/"transmission.csv",tr)
    for k,p in PERIODS.items():
        report[k]={"options":report_options(split(rows,*p),split(audit,*p)),"transmission":report_trans(split(tr,*p))}
    atomic_json(out/"report.json",report);return report
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");p.add_argument("--extended",type=Path);p.add_argument("--macro",type=Path);p.add_argument("--archive",type=Path);p.add_argument("--prepare",action="store_true");a=p.parse_args()
    raw=a.macro or a.state/"raw/v18_staged"
    if a.prepare:prepare(raw)
    with (a.state/"v12.lock").open("a") as l:
        fcntl.flock(l,fcntl.LOCK_EX|fcntl.LOCK_NB)
        r=run(a.state,a.extended or a.state/"raw/v13",raw,a.archive or a.state/"raw/v17_staged/archive")
        print("V18_REPORT_COMPLETE",r["events"])
