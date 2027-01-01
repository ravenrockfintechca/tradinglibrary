"""V2.1 expanding annual qualification on actual crossed option quotes."""
import argparse,fcntl,json
from pathlib import Path
from collections import Counter,defaultdict
import numpy as np
import pandas as pd
from backtest_v20 import load_candidates,summary,STRUCTURES
from backtest_v11 import digest
from backtest_v12 import atomic_json,save_rows
from adaptive_v20 import dsr,sharpe
from qualification_v21 import posterior,gate,pbo,mintrl,sequential
from shadow_ledger_v21 import replay
MODES=("CALENDAR","DIAGONAL","DEBIT","POOLED","PARTIAL","BAYES_GATE")
def inputs(root):
    rows,_,hashes,_=load_candidates(root)
    for r in rows:r["cohort"]="CB_WINDOW"
    p=root/"backtest_v21/expanded_candidates.csv";hashes[str(p.relative_to(root))]=digest(p)
    rows+=pd.read_csv(p).to_dict("records")
    keys=[(r["event"],r["ticker"],r["structure"]) for r in rows]
    if len(keys)!=len(set(keys)):raise ValueError("duplicate candidates")
    for r in rows:
        if not r["state_date"]<r["event"]<r["entry"]<r["exit"] or not np.isfinite([r["y"],r["risk"],r["pnl"]]).all() or r["risk"]<=0:raise ValueError("bad candidate")
    return rows,hashes
def walk(rows):
    predictions=[];selections=[];opps=[];folds={}
    for year in range(2016,2026):
        cutoff=str((pd.Timestamp(f"{year}-01-01")-pd.Timedelta(days=7)).date())
        train={s:[r for r in rows if r["structure"]==s and r["gate"] and r["exit"]<cutoff] for s in STRUCTURES}
        folds[str(year)]={s:{"rows":len(t),"event_dates":len(set(r["event"] for r in t)),"max_exit":max((r["exit"] for r in t),default=None)} for s,t in train.items()}
        groups=defaultdict(list)
        for r in rows:
            if r["event"][:4]!=str(year):continue
            a=posterior(train[r["structure"]],r,False);b=posterior(train[r["structure"]],r,True)
            if a is None or b is None:continue
            z={**r,"pooled_mean":a["mean"],**{"partial_"+k:v for k,v in b.items()},"bayes_pass":bool(r["gate"] and gate(b))}
            predictions.append(z);groups[r["event"],r["ticker"]].append(z)
        for (day,t),g in sorted(groups.items()):
            elig=[r for r in g if r["gate"]]
            picks={m:next((r for r in elig if r["structure"]==m),None) for m in STRUCTURES}
            for m,k in (("POOLED","pooled_mean"),("PARTIAL","partial_mean")):
                picks[m]=max((r for r in elig if r[k]>0),key=lambda r:(r[k],r["structure"]),default=None)
            picks["BAYES_GATE"]=max((r for r in elig if r["bayes_pass"]),key=lambda r:(r["partial_lcb"],r["structure"]),default=None)
            opps.append({"event":day,"ticker":t,**{m:p["structure"] if p else "NO_TRADE" for m,p in picks.items()}})
            for m,p in picks.items():
                if p:selections.append({**p,"mode":m})
    return predictions,selections,opps,folds
def score(rows,lo,hi):
    months=pd.period_range(lo,hi,freq="M");v=pd.Series(0.,index=months);excluded=0;cl=defaultdict(list)
    for r in rows:
        a,b,c=[pd.Period(r[k],freq="M") for k in ("event","entry","exit")]
        if a!=b or b!=c:excluded+=1;continue
        v.loc[c]+=r["y"];cl[c].append(r["y"])
    # Same-month maturity; one equal-weight bounded cluster per active month.
    return v.to_numpy(),excluded,[float(np.mean(cl[m])) for m in months if cl[m]]
def report(sel,opps,lo,hi):
    g={m:[r for r in sel if r["mode"]==m and lo<=r["event"]<=hi and r["exit"]<=hi] for m in MODES}
    sc={m:score(v,lo,hi) for m,v in g.items()};s={m:x[0] for m,x in sc.items()}
    sr=[z for a in s.values() if (z:=sharpe(a)) is not None];sd=float(np.std(sr,ddof=1)) if len(sr)>1 else None
    out={}
    for m,v in g.items():
        ret=summary(v);x,ex,seq=sc[m];d=dsr(x,sd,64) if sd is not None else None
        ret.update({"min_months_sr0":mintrl(x),"min_months_dsr64":mintrl(x,d["benchmark"]) if d else None,"dsr64":d,"monthly_observations":len(x),"cross_month_excluded_for_inference":ex,"sequential":sequential(seq,20*len(MODES)),"qualified":False})
        out[m]=ret
    return {"modes":out,"opportunities":sum(lo<=r["event"]<=hi for r in opps),"pbo":{str(b):pbo(s,b) for b in (6,12) if len(next(iter(s.values())))%b==0}}
def run(root):
    out=root/"backtest_v21";rows,hashes=inputs(root);pr,sel,op,folds=walk(rows)
    for p,v in (("predictions",pr),("selections",sel),("opportunities",op)):save_rows(out/(p+".csv"),v)
    # Research replay timestamps are dates, not fabricated contemporaneous quotes.
    payload=[]
    for r in sel:
        if r["mode"] not in ("PARTIAL","BAYES_GATE"):continue
        i="|".join([r["mode"],r["event"],r["ticker"],r["structure"]])
        payload.append((r["entry"],0,{"type":"HISTORY_SIGNAL","id":i,"event":r["event"],"entry":r["entry"],"exit":r["exit"],"contracts":r["contracts"],"debit":r["risk"],"forecast":r["partial_mean"]}))
        if r["status"]=="COMPLETED":payload.append((r["exit"],1,{"type":"HISTORY_SETTLEMENT","id":i,"exit":r["exit"],"pnl":r["pnl"]}))
    led=replay(out/"shadow_history.jsonl",[p for _,_,p in sorted(payload,key=lambda x:(x[0],x[1],x[2]["id"]))])
    r={"version":"2.1","input_hashes":hashes,"candidates":len(rows),"cohorts":dict(Counter(x["cohort"] for x in rows)),"status":dict(Counter(x["status"] for x in rows)),"predictions":len(pr),"opportunities":len(op),"folds":folds,"historical_ledger":led,"forward_signals":0,"promoted":0,"rules":"annual expanding, 7-day embargo, cross-date clustering, 2023-25 reused temporal holdout not independent forward validation; e-process clipped active-month mean only; all modes research only"}
    for k,l,h in (("holdout","2023-01-01","2025-12-31"),("walk_forward","2019-01-01","2025-12-31"),("development","2020-01-01","2022-12-31")):r[k]=report(sel,op,l,h)
    r["holdout_by_cohort"]={c:report([x for x in sel if x["cohort"]==c],[x for x in op if x["event"] in {v["event"] for v in rows if v["cohort"]==c}],"2023-01-01","2025-12-31") for c in r["cohorts"]}
    atomic_json(out/"report.json",r);return r
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");a=p.parse_args()
    with (a.state/"v12.lock").open("a") as l:
        fcntl.flock(l,fcntl.LOCK_EX|fcntl.LOCK_NB);r=run(a.state);print("V21_REPORT",r["candidates"],r["predictions"],r["opportunities"])
