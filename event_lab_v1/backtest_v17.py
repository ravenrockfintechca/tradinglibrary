"""Post-announcement repricing, matched-expiry IV event study. Research only."""
import argparse, hashlib,json, fcntl
from pathlib import Path
from datetime import datetime,timezone
from collections import Counter
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from backtest_v12 import BASE,MANIFEST,blob_check,atomic_json,save_rows
from backtest_v11 import fetch,digest
from backtest_v13 import calendar
from backtest_v14 import inputs,load
from backtest_v16 import contract,cashflow
from macro_surprise_v16 import build
EXTRA=json.loads(Path(__file__).with_name("archive_cross_v17.json").read_text())
FAMILIES=("CPI","NFP","FOMC","ECB")
START="2016-01-01";END="2025-12-31";Z=1.;HORIZONS=(1,3,5)
# Primary V16-replication short expiry H1; three common-expiry horizon diagnostics.
VARIANTS=("SHORT_H1","COMMON_H1","COMMON_H3","COMMON_H5")
def extend_inputs(root,ticker,archive,download):
    files,spot,meta=inputs(root,ticker,False)
    if ticker=="SPY":
        entries={f"options_{y}.parquet":MANIFEST["files"][f"options_{y}.parquet"] for y in (2016,2017,2018)}
        folder=root/"raw/archive"
    else:
        entries={k.split("/")[1]:v for k,v in EXTRA["files"].items() if k.startswith(ticker.lower()+"/")}
        folder=archive/ticker.lower()
    folder.mkdir(parents=True,exist_ok=True)
    for name,spec in sorted(entries.items()):
        p=folder/name
        if not blob_check(p,spec):
            if not download:raise ValueError("missing verified extension "+str(p))
            stage=p.with_suffix(".candidate")
            try:
                fetch(BASE+(MANIFEST["commit"] if ticker=="SPY" else EXTRA["commit"])+"/"+ticker.lower()+"/"+name,stage)
                if not blob_check(stage,spec):raise ValueError("hash mismatch")
                stage.replace(p)
            finally:stage.unlink(missing_ok=True)
        files.append(p);meta.append({"name":ticker+"/"+name,"rows":pq.ParquetFile(p).metadata.num_rows,"bytes":spec["bytes"],"sha256":digest(p)})
    return files,spot,meta
def eligible_macro(macro,cal):
    n=cal.groupby("date").family.nunique()
    return macro[macro.family.isin(FAMILIES)&macro.actual_check.isin(["BLS_ACTUAL_MATCH","OFFICIAL_HIGH_FREQUENCY"])&
                 macro.date.map(n).eq(1)&macro.z.notna()&np.isfinite(macro.z)&macro.date.between(START,END)].copy()
def plan(g,day,last,spot,side,maxday):
    if g is None:return None,"NO_CHAIN"
    v=g[(g.expiry>last)&(g.expiry<=day+pd.Timedelta(days=maxday))&g.type.eq(side)]
    if v.empty:return None,"NO_EXPIRY"
    v=v[v.expiry.eq(v.expiry.min())];ks=np.sort(v.strike.unique())
    a=float(ks[np.argmin(abs(ks-spot))]);target=spot*(.99 if side=="put" else 1.01)
    k=ks[ks<a] if side=="put" else ks[ks>a]
    if not len(k):return None,"NO_WING"
    b=float(k[np.argmin(abs(k-target))]);c1=contract(v,side,a);c2=contract(v,side,b)
    if not c1 or not c2:return None,"SIGNAL_QUOTE"
    return ([(c1,1),(c2,-1)],100*abs(a-b),v.expiry.iloc[0]),None
def term_pair(g0,g1,pre,event,spot,lo,hi):
    # Same expiry and strike, both call and put. Nearest to upper bucket bound.
    # No re-striking after event. Change includes spot movement/moneyness effect.
    if g0 is None or g1 is None:return None
    v=g0[(g0.expiry>event)&((g0.expiry-event).dt.days.between(lo,hi))]
    if v.empty:return None
    expiry=max(v.expiry.unique());v=v[v.expiry.eq(expiry)]
    cp=set(v.loc[v.type.eq("call"),"strike"])&set(v.loc[v.type.eq("put"),"strike"])
    if not cp:return None
    k=float(min(cp,key=lambda s:(abs(s-spot),s)))
    ids=[contract(v,"call",k),contract(v,"put",k)]
    if not all(ids):return None
    def values(g):
        x=g[g.contract_id.isin(ids)]
        if len(x)!=2:return None
        iv=x.implied_volatility.to_numpy(float)
        if vs_bad(x) or not np.isfinite(iv).all() or np.any(iv<=0) or np.any(iv>=5):return None
        return float(iv.mean())
    a=values(g0);b=values(g1)
    if a is None or b is None:return None
    return {"expiry":str(pd.Timestamp(expiry).date()),"strike":k,"iv_pre":a,"iv_post":b,"iv_change":b-a,
            "w_pre":a*a*(pd.Timestamp(expiry)-pre).days/365,"w_post":b*b*(pd.Timestamp(expiry)-event).days/365}
def vs_bad(x):
    from backtest_v12 import quote_valid
    return not all(quote_valid(r) for r in x.itertuples())
def block_id(day):
    d=pd.Timestamp(day);return f"{d.year}-{(d.month-1)//2+1}"
def stats(rows,key="pnl",risk=True):
    if not rows:return {"n":0}
    x=np.asarray([r[key] for r in rows],float);groups={}
    for r in rows:groups.setdefault(block_id(r["event"]),[]).append(r[key])
    s=np.array([sum(a) for a in groups.values()]);n=np.array([len(a) for a in groups.values()])
    ir=np.random.default_rng(170).integers(len(s),size=(10000,len(s)));boot=s[ir].sum(1)/n[ir].sum(1)
    lo,hi=map(float,np.quantile(boot,[.025,.975]));clo,chi=map(float,np.quantile(boot,[.05/(2*4),1-.05/(2*4)]))
    d={"n":len(rows),"event_dates":len(set(r["event"] for r in rows)),"two_month_blocks":len(s),"sum":float(x.sum()),"mean":float(x.mean()),"win_rate":float(np.mean(x>0)),
       "ci95":[lo,hi],"four_variant_adjusted_ci":[clo,chi],"qualifies":bool(risk and len(set(r["event"] for r in rows))>=20 and len(s)>=12 and clo>0)}
    if risk:d["risk_sum"]=float(sum(r["risk"] for r in rows));d["risk_weighted_return"]=d["sum"]/d["risk_sum"]
    return d
def replay(files,spot,cal,macro,ticker):
    macro=eligible_macro(macro,cal);n=cal.groupby("date").family.nunique()
    events=cal[cal.family.isin(FAMILIES)&cal.date.map(n).eq(1)&cal.date.between(START,END)]
    rows=[];audit=[];drift=[];terms=[];term_audit=[]
    for year,ev in events.groupby(events.date.dt.year):
        needed=set();book=[]
        for e in ev.itertuples():
            day=e.date
            if day not in spot.index:continue
            pre=spot.index[spot.index<day];after=spot.index[spot.index>day]
            if not len(pre) or len(after)<6 or after[5]>pd.Timestamp(END):continue
            book.append((day,e.family,pre[-1],after[:6]))
            needed.update([pre[-1],day,*after[:6]])
        groups=load(files,needed,ticker)
        for day,family,pre,after in book:
            rec={"ticker":ticker,"event":str(day.date()),"family":family};g=groups.get(day);g0=groups.get(pre)
            for label,lo,hi in [("NEAR_3_7",3,7),("MID_8_14",8,14),("FAR_15_30",15,30)]:
                x=term_pair(g0,g,pre,day,float(spot.loc[pre]),lo,hi)
                term_audit.append({**rec,"bucket":label,"status":"MATCHED" if x else "MISSING_OR_INVALID"})
                if x:terms.append({**rec,"bucket":label,**x})
            m=macro[(macro.date==day)&(macro.family==family)]
            if len(m)!=1:continue
            f=next(m.itertuples());z=float(f.z)
            if z==0:continue
            direction=-int(np.sign(z));reaction=float(np.log(spot.loc[day]/spot.loc[pre]))
            for h in HORIZONS:
                raw=float(np.log(spot.loc[after[h]]/spot.loc[after[0]]))
                drift.append({**rec,"z":z,"strong":bool(abs(z)>=Z),"aligned":bool(direction*reaction>0),"horizon":h,
                              "exit":str(after[h].date()),"event_signed_return":direction*reaction,"post_signed_return":direction*raw})
            if abs(z)<Z:continue
            side="put" if z>0 else "call"
            entry=after[0];short,rs=plan(g,day,after[1],float(spot.loc[day]),side,14)
            common,rc=plan(g,day,after[5],float(spot.loc[day]),side,21)
            for variant,h,p,reason in [("SHORT_H1",1,short,rs)]+[(f"COMMON_H{h}",h,common,rc) for h in HORIZONS]:
                base={**rec,"variant":variant,"z":z,"entry":str(entry.date()),"exit":str(after[h].date()),"aligned":bool(direction*reaction>0)}
                def reject(status,**extra):audit.append({**base,"status":status,**extra})
                if p is None:reject(reason);continue
                legs,width,expiry=p
                e=cashflow(legs,groups.get(entry),True)
                if e is None or not 0<-e<width:reject("INVALID_ENTRY");continue
                x=cashflow(legs,groups.get(after[h]),False)
                if x is None:reject("UNRESOLVED_EXIT",risk=-e);continue
                rows.append({**base,"risk":-e,"pnl":e+x,"expiry":str(expiry.date()),"contracts":"|".join(c for c,_ in legs)})
                reject("COMPLETED")
        print(ticker,year,"trades",len(rows),"IV pairs",len(terms),"drift",len(drift),flush=True)
    return rows,audit,drift,terms,term_audit
def matched_iv(terms):
    g={}
    for x in terms:g.setdefault((x["ticker"],x["event"]),{})[x["bucket"]]=x["iv_change"]
    labels=("NEAR_3_7","MID_8_14","FAR_15_30")
    a=[v for v in g.values() if all(k in v for k in labels)]
    return {"n":len(a),"mean_iv_change":{k:float(np.mean([x[k] for x in a])) if a else None for k in labels}}
def summarize(rows,audit,drift,terms,term_audit):
    out={"variants":{},"drift":{},"iv":{},"term_audit":dict(Counter(x["status"] for x in term_audit))}
    for v in VARIANTS:
        r=[x for x in rows if x["variant"]==v];a=[x for x in audit if x["variant"]==v]
        miss=[x for x in a if x["status"]=="UNRESOLVED_EXIT"]
        out["variants"][v]={"quote":stats(r),"missing_exit":len(miss),"stress":stats(r+[{**x,"pnl":-x["risk"]} for x in miss]),
                            "audit":dict(Counter(x["status"] for x in a)),
                            "by_family":{k:stats([x for x in r if x["family"]==k]) for k in FAMILIES},
                            "aligned":stats([x for x in r if x["aligned"]]),"not_aligned":stats([x for x in r if not x["aligned"]])}
    for h in HORIZONS:
        for name,p in [("ALL",lambda x:True),("STRONG",lambda x:x["strong"]),("STRONG_ALIGNED",lambda x:x["strong"] and x["aligned"])]:
            d=[x for x in drift if x["horizon"]==h and p(x)]
            out["drift"][f"H{h}_{name}"]=stats(d,"post_signed_return",False)
    for label in ("NEAR_3_7","MID_8_14","FAR_15_30"):
        r=[x for x in terms if x["bucket"]==label]
        out["iv"][label]={"n":len(r),"event_dates":len(set(x["event"] for x in r)),
                         "mean_iv_change":float(np.mean([x["iv_change"] for x in r])) if r else None,
                         "fraction_down":float(np.mean([x["iv_change"]<0 for x in r])) if r else None}
    out["matched_iv"]=matched_iv(terms)
    return out
def run(root,ext,raw,archive,download=False):
    out=root/"backtest_v17";out.mkdir(parents=True,exist_ok=True)
    cal,_=calendar(ext,root/"raw");macro,ma=build(root,ext,raw);macro.to_csv(out/"macro_surprise.csv",index=False);save_rows(out/"macro_reject.csv",ma)
    result={"version":"1.7","utc":datetime.now(timezone.utc).isoformat(),"rules":{"primary":"SHORT_H1","diagnostics":["COMMON_H1","COMMON_H3","COMMON_H5"],"z":Z,"bootstrap":"two-month blocks, 4-variant Bonferroni CI"},"assets":{},
            "macro_source_manifest":{"snapshot_sha256":digest(raw/"forex_factory_cache.csv") if (raw/"forex_factory_cache.csv").exists() else None,"bls_files":{p.name:digest(p) for p in sorted((raw/"bls").glob("*.htm"))},"official_event_sources":{str(p.name):digest(p) for p in [root/"raw/USMPD.xlsx",ext/"ECB.xlsx",ext/"cpi.html",ext/"nfp.html",*sorted(ext.glob("boj_20*.html"))] if p.exists()}},"macro_count":[{"family":a,"check":b,"n":int(v)} for (a,b),v in macro.groupby(["family","actual_check"]).size().items()],
            "limitations":["historical backcast 2016-19 separated, 2020-22 development, 2023-25 previously used time holdout, no prospective qualification","community forecasts not vintage certified; BLS actual only, official rates shocks are post-event measures","fixed-strike IV changes include moneyness; no intraday time sequencing; ETF American assignment and execution/legging not modeled","same dates and overlapping holdings correlated; two-month blocks approximate; no portfolio P&L; adverse full debit stress not guaranteed bound"]}
    total=[[],[],[],[],[]];bundles={}
    for t in ("SPY","QQQ","IWM"):
        files,spot,meta=extend_inputs(root,t,archive,download);bundle=replay(files,spot,cal,macro,t);bundles[t]=bundle
        for name,items,tot in zip(("trades","audit","drift","iv","iv_audit"),bundle,total):save_rows(out/(t+"_"+name+".csv"),items);tot.extend(items)
        result["assets"][t]={"archive_rows":sum(x["rows"] for x in meta if "options_" in x["name"]),"new_2016_18_rows":sum(x["rows"] for x in meta if any(f"options_{y}" in x["name"] for y in (2016,2017,2018))),"extension_manifest":[x for x in meta if any(f"options_{y}" in x["name"] for y in (2016,2017,2018))]}
    for name,lo,hi in [("backcast","2016-01-01","2019-12-31"),("development","2020-01-01","2022-12-31"),("holdout","2023-01-01","2025-12-31")]:
        # Purge horizon crossing split boundary, using actual fixed entry/exit dates.
        def filt(items):
            return [x for x in items if lo<=x["event"]<=hi and x.get("exit",x["event"])<=hi]
        result[name]=summarize(*(filt(x) for x in total))
        for t,bu in bundles.items():result["assets"][t][name]=summarize(*(filt(x) for x in bu))
    atomic_json(out/"report.json",result);return result
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");p.add_argument("--extended",type=Path);p.add_argument("--macro",type=Path);p.add_argument("--archive",type=Path);p.add_argument("--download-extension",action="store_true");a=p.parse_args()
    with (a.state/"v12.lock").open("a") as l:
        fcntl.flock(l,fcntl.LOCK_EX|fcntl.LOCK_NB)
        print(json.dumps(run(a.state,a.extended or a.state/"raw/v13",a.macro or a.state/"raw/v17_staged",a.archive or a.state/"raw/v17_staged/archive",a.download_extension),indent=2,allow_nan=False))
