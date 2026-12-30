"""New real-quote research cohort: official CPI/NFP dates, post-event equity response.
No consensus forecast needed, no new data onboarding."""
import argparse,fcntl,json
from pathlib import Path
from collections import Counter
import numpy as np
import pandas as pd
from backtest_v11 import digest
from backtest_v12 import atomic_json,save_rows
from backtest_v13 import calendar,rates,prior_rate
from backtest_v14 import load
from backtest_v16 import cashflow
from backtest_v17 import extend_inputs,plan
from backtest_v18 import surface,choose
from backtest_v20 import REGIME
def candidates(cal):
    c=cal.groupby("date").family.nunique()
    return cal[cal.family.isin(["CPI","NFP"])&cal.date.map(c).eq(1)&cal.date.between("2016-01-01","2025-12-31")].sort_values("date")
def replay(t,files,spot,ev,rs,st):
    rows=[];audit=[]
    for year in range(2016,2026):
        book=[];needed=set()
        for r in ev[ev.date.dt.year==year].itertuples():
            day=r.date
            if day not in spot.index:continue
            a=spot.index[spot.index>day];p=spot.index[spot.index<day]
            if len(a)<6 or not len(p) or a[5]>pd.Timestamp("2025-12-31"):continue
            past=st.loc[:day-pd.Timedelta(days=8)]
            if past.empty or (day-past.index[-1]).days>16:continue
            ret=float(np.log(spot.loc[day]/spot.loc[p[-1]]))
            if not np.isfinite(ret) or ret==0:continue
            sd=past.index[-1];book.append((r,day,a,ret,sd,past.iloc[-1]));needed.update((day,a[0],a[3]))
        groups=load(files,needed,t)
        for r,day,a,ret,sd,s in book:
            entry,exit=a[0],a[3];side="call" if ret>0 else "put";g=groups.get(day)
            b={"event":str(day.date()),"family":r.family,"ticker":t,"entry":str(entry.date()),"exit":str(exit.date()),"state_date":str(sd.date()),"event_reaction":ret,"direction":int(np.sign(ret)),"shock_size":abs(ret)*100,"is_ecb":0,"vrp_edge":0.,**{k:float(s[k]) for k in REGIME},"cohort":"BLS_CLOSE_RESPONSE"}
            rr=prior_rate(rs,day);slices,fit=surface(g,float(spot.loc[day]),rr,day) if g is not None and rr is not None else (None,None)
            for name in ("CALENDAR","DIAGONAL","DEBIT"):
                x={**b,"structure":name};width=None
                if name=="DEBIT":
                    p,err=plan(g,day,a[5],float(spot.loc[day]),side,21)
                    if p is None:audit.append({**x,"status":err});continue
                    legs,width,exp=p;x.update({"gate":True,"premium":0.,"short_iv":0.,"expiry":str(exp.date())})
                else:
                    if fit is None:audit.append({**x,"status":"SURFACE_REJECT"});continue
                    p,err=choose(slices,fit,day,exit,float(spot.loc[day]),side,name)
                    if p is None:audit.append({**x,"status":err});continue
                    legs=p.pop("legs");x.update(p)
                x["contracts"]="|".join(c for c,_ in legs)
                op=cashflow(legs,groups.get(entry),True)
                if op is None or op>=0 or (width is not None and -op>=width):audit.append({**x,"status":"INVALID_ENTRY"});continue
                x["risk"]=-op;cl=cashflow(legs,groups.get(exit),False)
                if cl is None:
                    x.update({"status":"UNRESOLVED_EXIT","pnl":-x["risk"],"y":-1.})
                else:
                    x.update({"status":"COMPLETED","pnl":op+cl,"y":(op+cl)/x["risk"]})
                audit.append(x);rows.append(x)
        print(t,year,len(rows),flush=True)
    return rows,audit
def run(root,ext,archive):
    out=root/"backtest_v21";out.mkdir(parents=True,exist_ok=True)
    cal,_=calendar(ext,root/"raw");ev=candidates(cal);st=pd.read_csv(root/"backtest_v19/daily_states.csv",parse_dates=["date"]).set_index("date").sort_index();rs=rates(ext/"rates.csv")
    rows=[];audit=[];coverage={}
    for t in ("SPY","QQQ","IWM"):
        files,spot,meta=extend_inputs(root,t,archive,False);a,b=replay(t,files,spot,ev,rs,st);rows+=a;audit+=b
        coverage[t]={"rows":len(a),"audit":dict(Counter(x["status"] for x in b)),"archive_rows":sum(x["rows"] for x in meta if "options_" in x["name"])}
    save_rows(out/"expanded_candidates.csv",rows);save_rows(out/"expanded_audit.csv",audit)
    r={"cohort":"BLS_CLOSE_RESPONSE","calendar":dict(Counter(ev.family)),"coverage":coverage,"filled":len(rows),"completed":sum(x["status"]=="COMPLETED" for x in rows),"unresolved":sum(x["status"]=="UNRESOLVED_EXIT" for x in rows),"source_hashes":{str(p.name):digest(p) for p in [ext/"cpi.html",ext/"nfp.html",ext/"rates.csv",root/"raw/USMPD.xlsx",ext/"ECB.xlsx",root/"backtest_v19/daily_states.csv"]}}
    atomic_json(out/"expansion.json",r);return r
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");p.add_argument("--extended",type=Path);p.add_argument("--archive",type=Path);a=p.parse_args()
    with (a.state/"v12.lock").open("a") as l:
        fcntl.flock(l,fcntl.LOCK_EX|fcntl.LOCK_NB);print(run(a.state,a.extended or a.state/"raw/v13",a.archive or a.state/"raw/v17_staged/archive"))
