"""Walk-forward research, actual Calendar option bids/asks. Never changes production."""
import argparse,fcntl,json
from datetime import datetime,timezone
from pathlib import Path
from collections import Counter
import numpy as np
import pandas as pd
from backtest_v11 import digest
from backtest_v12 import atomic_json,save_rows
from backtest_v13 import rates,prior_rate
from backtest_v14 import load
from backtest_v16 import qlog,cashflow
from backtest_v17 import extend_inputs,stats,block_id
from backtest_v18 import shocks,surface,choose,PERIODS,IDS,GOLD,END
from regime_v19 import daily_inputs,walk_states,physical
MODES=("BASE","SSVI","SSVI_VRP","RIDGE_PREMIUM","RIDGE_HMM","RIDGE_BOCPD","RIDGE_DCC","RIDGE_FULL")
FEATURE_SETS={
 "RIDGE_PREMIUM":["premium","short_iv","rate_bp","direction","is_ecb","is_info"],
 "RIDGE_HMM":["high_vol"],
 "RIDGE_BOCPD":["change_recent"],
 "RIDGE_DCC":["dcc_yield","dcc_usd","dcc_gold"],
 "RIDGE_FULL":["near_vrp","forward_vrp","vrp_edge"]}
for prev,cur in zip(("RIDGE_PREMIUM","RIDGE_HMM","RIDGE_BOCPD","RIDGE_DCC"),("RIDGE_HMM","RIDGE_BOCPD","RIDGE_DCC","RIDGE_FULL")):FEATURE_SETS[cur]=FEATURE_SETS[prev]+FEATURE_SETS[cur]
def fit_ridge(train,cols):
    if len(train)<30 or len(set(x["event"] for x in train))<15:return None
    x=np.asarray([[r[k] for k in cols] for r in train],float);y=np.asarray([r["pnl"] for r in train],float)
    m=x.mean(0);s=np.maximum(x.std(0),1e-8);z=(x-m)/s;ym=y.mean()
    b=np.linalg.solve(z.T@z+10*np.eye(len(cols)),z.T@(y-ym))
    return m,s,b,ym
def predict(f,row,cols):
    m,s,b,ym=f
    return float((np.asarray([row[k] for k in cols])-m)@ (b/s)+ym)
def select_train(rows,year):
    cutoff=str((pd.Timestamp(f"{year}-01-01")-pd.Timedelta(days=7)).date())
    return [r for r in rows if r["exit"]<cutoff]
def annual_decisions(rows,audit):
    # Fit only previously exited positions including adverse debit scenario for unresolved quotes.
    labels=rows+[{**r,"pnl":-r["risk"]} for r in audit if r["status"]=="UNRESOLVED_EXIT"]
    out=[];folds={}
    for year in range(2016,2026):
        train=select_train(labels,year);models={m:fit_ridge(train,c) for m,c in FEATURE_SETS.items()}
        folds[str(year)]={"training_n":len(train),"training_dates":len(set(r["event"] for r in train)),"max_exit":max((r["exit"] for r in train),default=None),"ready":all(f is not None for f in models.values())}
        for r in [x for x in audit if x["event"].startswith(str(year)) and x["status"] in ("COMPLETED","UNRESOLVED_EXIT")]:
            if not folds[str(year)]["ready"]:continue
            flags={"BASE":True,"SSVI":bool(r["gate"]),"SSVI_VRP":bool(r["gate"] and r["vrp_edge"]>0)}
            pred={m:predict(f,r,FEATURE_SETS[m]) for m,f in models.items()}
            for m,v in pred.items():flags[m]=bool(r["gate"] and v>0)
            out.append({**r,**{m:flags[m] for m in MODES},**{"pred_"+m:v for m,v in pred.items()}})
    return out,folds
def vrp(slices,fit,p,day,state,ticker,sd):
    vals=[]
    for exp in (p["near_expiry"],p["far_expiry"]):
        i=next(i for i,s in enumerate(slices) if str(s["expiry"].date())==exp);s=slices[i];q,_=qlog(fit["theta"][i],fit["eta"],fit["rho"])
        n=max(1,int(np.busday_count(day.date(),pd.Timestamp(exp).date())))
        vals.append((float(s["T"]),q,physical(state,ticker,n,max(1,int(np.busday_count(sd.date(),day.date()))))))
    (tn,qn,pn),(tf,qf,pf)=vals
    if tf<=tn or qf<qn or pf<pn:return None
    near=(qn-pn)/tn;forward=(qf-qn-pf+pn)/(tf-tn)
    return {"near_vrp":near,"forward_vrp":forward,"vrp_edge":near-forward,"q_near":qn,"q_far":qf,"p_near":pn,"p_far":pf}
def replay(ticker,files,spot,events,rs,states):
    rows=[];audit=[];idx=pd.DatetimeIndex(sorted(states))
    for year in range(2016,2026):
        book=[];needed=set()
        for e in events:
            day=pd.Timestamp(e["event"])
            if day.year!=year or day not in spot.index:continue
            a=spot.index[spot.index>day];prev=idx[idx<=day-pd.Timedelta(days=8)]
            if len(a)<4 or a[3]>pd.Timestamp(END):continue
            if not len(prev) or (day-prev[-1]).days>16: audit.append({**e,"ticker":ticker,"status":"NO_PRIOR_REGIME"});continue
            book.append((e,day,a[0],a[3],prev[-1]));needed.update((day,a[0],a[3]))
        groups=load(files,needed,ticker)
        for e,day,entry,exit,sd in book:
            b={**e,"ticker":ticker,"entry":str(entry.date()),"exit":str(exit.date()),"state_date":str(sd.date())}
            rr=prior_rate(rs,day);g=groups.get(day)
            slices,fit=surface(g,float(spot.loc[day]),rr,day) if g is not None and rr is not None else (None,None)
            if fit is None:audit.append({**b,"status":"SURFACE_REJECT"});continue
            p,err=choose(slices,fit,day,exit,float(spot.loc[day]),"call" if e["direction"]>0 else "put","CALENDAR")
            if p is None:audit.append({**b,"status":err});continue
            st=states[sd];v=vrp(slices,fit,p,day,st,ticker,sd)
            if v is None:audit.append({**b,"status":"VRP_REJECT"});continue
            legs=p.pop("legs");b.update(p);b.update(v)
            b.update({k:st[k] for k in ("high_vol","change_recent","dcc_yield","dcc_usd","dcc_gold","fit_end","train_n")})
            b.update({"is_ecb":int(e["family"]=="ECB"),"is_info":int(e["shock"]=="INFORMATION_PROXY"),"contracts":"|".join(c for c,_ in legs)})
            op=cashflow(legs,groups.get(entry),True)
            if op is None or op>=0:audit.append({**b,"status":"INVALID_ENTRY"});continue
            b["risk"]=-op;cl=cashflow(legs,groups.get(exit),False)
            if cl is None:audit.append({**b,"status":"UNRESOLVED_EXIT"});continue
            b["pnl"]=op+cl;audit.append({**b,"status":"COMPLETED"});rows.append(b)
        print(ticker,year,"completed",len(rows),flush=True)
    return rows,audit
def metrics(rows):
    if not rows:return {"n":0}
    r=stats(rows);s={};n={}
    for x in rows:
        k=block_id(x["event"]);s[k]=s.get(k,0)+x["pnl"];n[k]=n.get(k,0)+1
    k=list(s);ss=np.array([s[a] for a in k]);nn=np.array([n[a] for a in k])
    j=np.random.default_rng(190).integers(len(k),size=(10000,len(k)));b=ss[j].sum(1)/nn[j].sum(1)
    lo,hi=map(float,np.quantile(b,[.05/(2*len(MODES)),1-.05/(2*len(MODES))]))
    r.pop("four_variant_adjusted_ci",None);r["eight_variant_adjusted_ci"]=[lo,hi]
    r["qualifies"]=bool(r["event_dates"]>=20 and r["two_month_blocks"]>=12 and lo>0)
    return r
def summarize(decisions,lo,hi):
    x=[r for r in decisions if lo<=r["event"]<=hi and r["exit"]<=hi];out={}
    for m in MODES:
        a=[r for r in x if r[m]];q=[r for r in a if r["status"]=="COMPLETED"]
        stress=q+[{**r,"pnl":-r["risk"]} for r in a if r["status"]=="UNRESOLVED_EXIT"]
        out[m]={"quote":metrics(q),"stress":metrics(stress),"unresolved":len(a)-len(q)}
    return out
def run(root,ext,raw,archive):
    out=root/"backtest_v19";out.mkdir(parents=True,exist_ok=True)
    ev=shocks(root,ext);rs=rates(ext/"rates.csv");sources={};spots={}
    for t in ("SPY","QQQ","IWM"):
        files,spot,meta=extend_inputs(root,t,archive,False);sources[t]=files;spots[t]=spot
    z=daily_inputs(raw,spots);st=walk_states(z)
    save_rows(out/"daily_states.csv",[{k:(str(v.date()) if k=="date" else v) for k,v in r.items() if k not in ("p","A","daily")} for r in st.values()])
    r={"version":"1.9","utc":datetime.now(timezone.utc).isoformat(),"rules":{"annual_daily_training":"trailing 504 common returns; min 200; forward filtered; state as-of at least 8 calendar days before event, max 16; physical state propagated over weekday gap","annual_pnl_training":"all exited positions before seven-calendar-day embargo, min30 trades and15 event dates; ridge L2=10; positive predicted net dollars; all ridge variants additionally SSVI gated","models":FEATURE_SETS,"options":"same as V18; eight variant correction"},"daily_rows":len(z),"state_rows":len(st),"state_first":str(min(st).date()),"state_last":str(max(st).date()),"source_hashes":{n:digest(raw/n) for n in [*(i+".csv" for i in IDS),*GOLD]},"event_source_hashes":{p.name:digest(p) for p in (root/"raw/USMPD.xlsx",ext/"ECB.xlsx",ext/"rates.csv")},"assets":{}}
    rows=[];audit=[]
    for t in spots:
        a,b=replay(t,sources[t],spots[t],ev,rs,st);rows+=a;audit+=b;save_rows(out/(t+"_trades.csv"),a);save_rows(out/(t+"_audit.csv"),b)
    dec,folds=annual_decisions(rows,audit);r.update({"folds":folds,"completed":len(rows),"audit":dict(Counter(x["status"] for x in audit)),"decision_rows":len(dec)})
    save_rows(out/"decisions.csv",dec)
    for k,p in PERIODS.items():r[k]=summarize(dec,*p)
    for t in spots:r["assets"][t]=summarize([x for x in dec if x["ticker"]==t],*PERIODS["holdout"])
    r["annual"]={str(y):summarize(dec,f"{y}-01-01",f"{y}-12-31") for y in range(2016,2026)}
    atomic_json(out/"report.json",r);return r
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");p.add_argument("--extended",type=Path);p.add_argument("--macro",type=Path);p.add_argument("--archive",type=Path);a=p.parse_args()
    with (a.state/"v12.lock").open("a") as l:
        fcntl.flock(l,fcntl.LOCK_EX|fcntl.LOCK_NB)
        r=run(a.state,a.extended or a.state/"raw/v13",a.macro or a.state/"raw/v18_staged",a.archive or a.state/"raw/v17_staged/archive")
        print("V19_REPORT_COMPLETE",r["completed"],r["decision_rows"])
