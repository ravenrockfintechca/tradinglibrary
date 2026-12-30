"""Reread untouched historical archive; original candidates and robust alternatives."""
import argparse,fcntl
from pathlib import Path
from collections import Counter
import numpy as np
import pandas as pd
from backtest_v21 import inputs
from backtest_v17 import extend_inputs
from backtest_v18 import surface
from backtest_v14 import load
from backtest_v13 import calendar,rates,prior_rate
from backtest_v16 import cashflow
from backtest_v12 import save_rows,atomic_json
from backtest_v11 import digest
from structural_v22 import event_variance,empirical,robust,attributions,density_features

def run(root,ext,archive,output=None):
    out=output or root/"backtest_v22";out.mkdir(parents=True,exist_ok=True)
    rows,hashes=inputs(root);rows=[r for r in rows if (r["structure"]=="CALENDAR" and r["family"] in ("CPI","NFP")) or (r["structure"]=="DEBIT" and r["family"] in ("FOMC","ECB"))]
    cal,_=calendar(ext,root/"raw");all_dates=pd.DatetimeIndex(cal.date.unique()).sort_values();cal=cal[cal.date.map(cal.groupby("date").family.nunique()).eq(1)]
    rs=rates(ext/"rates.csv");records=[];audit=[];meta={}
    for ticker in ("SPY","QQQ","IWM"):
        files,spot,m=extend_inputs(root,ticker,archive,False);meta[ticker]=m
        for yr in range(2016,2026):
            group=[r for r in rows if r["ticker"]==ticker and r["event"][:4]==str(yr)]
            days=set();plans=[]
            for r in group:
                d,e,x=map(pd.Timestamp,[r["event"],r["entry"],r["exit"]]);pr=spot.index[spot.index<d]
                if len(pr)<2:continue
                pre=pr[-2];days.update((pre,d,e,x));plans.append((r,pre,d,e,x))
            # Cross-year prior chain: loader selects correct year from all files.
            gg=load(files,days,ticker)
            for r,pre,d,e,x in plans:
                signal,entry,exit,pg=[gg.get(t) for t in (d,e,x,pre)]
                if signal is None or entry is None:raise ValueError("source candidate missing chain")
                rate=prior_rate(rs,d);prate=prior_rate(rs,pre);er=prior_rate(rs,e);xr=prior_rate(rs,x)
                ss,fit=surface(signal,float(spot.loc[d]),rate,d) if rate is not None else (None,None)
                family_dates=pd.DatetimeIndex(cal.loc[cal.family.eq(r["family"]),"date"]).sort_values().unique()
                evq=None;evp=None;ev_n=0
                previous=spot.index[spot.index<d][-1]
                if r["structure"]=="CALENDAR" and pg is not None and prate is not None:
                    ps,pfit=surface(pg,float(spot.loc[pre]),prate,pre)
                    if pfit is not None:evq=event_variance(ps,pfit,d,all_dates)
                    hist=[float(np.log(spot.loc[v]/spot.iloc[spot.index.get_loc(v)-1])**2) for v in family_dates if v<pre and v in spot.index and spot.index.get_loc(v)>0][-60:]
                    ev_n=len(hist);evp=float(np.mean(hist)) if ev_n>=20 else None
                original=list(zip(r["contracts"].split("|"),(1,-1)))
                if len(original)!=2:raise ValueError("leg count")
                alt=robust(signal,original,float(spot.loc[d]),r["structure"])
                qmap={z.contract_id:z for z in signal.itertuples()}
                for variant,legs in (("BASE",original),("ROBUST",alt)):
                    b={**r,"variant":variant,"pre":str(pre.date()),"event_q":evq,"event_p":evp,"event_p_n":ev_n,"event_q_minus_p":evq-evp if evq is not None and evp is not None else None}
                    if legs is None:audit.append({**b,"status":"NO_ROBUST_CONTRACT"});continue
                    a,c=[qmap.get(k) for k,_ in legs]
                    if a is None or c is None:raise ValueError("missing signal legs")
                    b["contracts"]="|".join(k for k,_ in legs);b["changed"]=legs!=original
                    b["signal_friction"]=100*((a.ask-a.bid)+(c.ask-c.bid))/max(1.,100*(a.ask-c.bid)+1.3)
                    b["post_iv_premium"]=None
                    if fit is not None and r["structure"]=="CALENDAR":
                        ix=[next((i for i,s in enumerate(ss) if s["expiry"]==z.expiry),None) for z in (a,c)]
                        if None not in ix:
                            vols=[]
                            for z,i in zip((a,c),ix):
                                s=ss[i]
                                if not s["k"][0]<=z.strike<=s["k"][-1]:break
                                from backtest_v14 import ssvi
                                vols.append(float(np.sqrt(ssvi(np.log(z.strike/s["F"]),fit["theta"][i],fit["eta"],fit["rho"])/s["T"])))
                            if len(vols)==2:b["post_iv_premium"]=vols[1]-vols[0]
                    # Shorter maturity for Calendar, long/ATM expiry for Debit.
                    leg=c if r["structure"]=="CALENDAR" else a
                    h=(leg.expiry-d).days;sign=int(np.sign(np.log(spot.loc[d]/spot.loc[previous])))
                    p=empirical(spot,family_dates,d,h,sign)
                    ptype="SAME_CLOSE_SIGN"
                    if len(p)<20:p=empirical(spot,family_dates,d,h);ptype="FAMILY"
                    feat=density_features(ss,fit,leg,float(spot.loc[d]),p,rate) if fit is not None else None
                    b.update(feat or {});b["p_condition"]=ptype if feat else "UNAVAILABLE"
                    op=cashflow(legs,entry,True)
                    if op is None or op>=0 or (r["structure"]=="DEBIT" and -op>=abs(a.strike-c.strike)*100):
                        if variant=="BASE":raise ValueError("baseline entry differs")
                        audit.append({**b,"status":"INVALID_ENTRY"});continue
                    cl=cashflow(legs,exit,False)
                    b.update(risk=-op,status="COMPLETED" if cl is not None else "UNRESOLVED_EXIT",pnl=op+cl if cl is not None else op)
                    b["y"]=b["pnl"]/b["risk"]
                    if variant=="BASE" and (abs(b["pnl"]-r["pnl"])>1e-6 or abs(b["risk"]-r["risk"])>1e-6 or b["status"]!=r["status"]):raise ValueError("baseline reproduction")
                    if cl is not None and er is not None and xr is not None:
                        att=attributions(legs,entry,exit,float(spot.loc[e]),float(spot.loc[x]),e,x,er,xr)
                        if att:
                            if abs(att["net_pnl"]-b["pnl"])>1e-6:raise ValueError("attribution mismatch")
                            b.update({"greek_"+k:v for k,v in att.items()})
                    records.append(b);audit.append(b)
            print(ticker,yr,len(records),flush=True)
    save_rows(out/"candidates.csv",records);save_rows(out/"audit.csv",audit)
    r={"archive":meta,"input_hashes":hashes,"official_hashes":{p.name:digest(p) for p in (ext/"cpi.html",ext/"nfp.html",ext/"rates.csv",ext/"ECB.xlsx",root/"raw/USMPD.xlsx")},"base_expected":len(rows),"records":dict(Counter(x["variant"] for x in records)),"audit":dict(Counter(x["variant"]+"/"+x["status"] for x in audit))}
    atomic_json(out/"replay.json",r);return r
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");a.add_argument("--extended",type=Path);a.add_argument("--archive",type=Path);p=a.parse_args()
    with (p.state/"v12.lock").open("a") as l:
        fcntl.flock(l,fcntl.LOCK_EX|fcntl.LOCK_NB);print(run(p.state,p.extended or p.state/"raw/v13",p.archive or p.state/"raw/v17_staged/archive"))
