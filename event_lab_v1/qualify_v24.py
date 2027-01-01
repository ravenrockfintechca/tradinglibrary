"""Annual frozen conditional execution policy; no future-row features at decision."""
import argparse, math, fcntl
from collections import Counter
from pathlib import Path
import numpy as np
import pandas as pd
from execution_v23 import certainty_equivalent as ce
from backtest_v12 import atomic_json,save_rows
from backtest_v11 import digest

MODES=("E1_H3","E2_H3","ENTRY_RANK","STOPPING","RISK_EXIT","CONDITIONAL_GATE")
MIN_DATES=15; MIN_ROWS=30
def finite(x):return x is not None and math.isfinite(x)
def valid(p,k):return finite(p.get(k))
def budget(p,debit):
    return debit>0 and all(valid(p,k) and p[k]/debit<=v for k,v in (("delta_1pct",.75),("gamma_1pct",.35),("vega_1pp",.35)))
def liquid(p,debit):
    return debit>0 and valid(p,"exit_depth") and p["exit_depth"]>=2 and valid(p,"spread_dollars") and p["spread_dollars"]/debit<=.25
def mark(p,debit):
    return "UP" if valid(p,"credit") and p["credit"]>=debit else "DOWN" if valid(p,"credit") else "MISSING"
def outcome(path,e,x):
    a=path.get(e,{});b=path.get(x,{})
    if not valid(a,"debit"):return None
    d=a["debit"]
    return (b["credit"]-d)/d if valid(b,"credit") else -1.
def maxhold(o,path,e):
    # maximum scheduled pre-expiry exit; path includes missing quote days.
    return min(5,max(path,default=0)-e)
def choose_stop(model,age,p,debit):
    k=f"{age}/{mark(p,debit)}"
    return model.get(k,age<2)
def planned_exit(o,path,e,model,dynamic,guard):
    n=maxhold(o,path,e)
    if n<1:return None,"NO_PREEXPIRY_EXIT"
    if not dynamic:return min(e+3,e+n),"FIXED_H3" if n>=3 else "EXPIRY_CAP"
    d=path[e]["debit"]
    # first post-entry close is the first decision (next close fills; min 2 sessions)
    for age in range(1,n):
        p=path.get(e+age,{})
        if guard and (not budget(p,d) or not liquid(p,d)):
            return e+age+1,"RISK_OR_LIQUIDITY_EXIT"
        if not choose_stop(model,age,p,d):return e+age+1,"STOP_POLICY"
    return e+n,"MAX_HOLD"
def dates_n(rows):return len({o["event"] for o,*_ in rows})
def fit(train):
    # fixed entry comparison uses same paired historical cohort; costs and missing exit stress included
    paired=[]
    for o,p in train:
        if maxhold(o,p,1)<3 or maxhold(o,p,2)<3:continue
        a,b=outcome(p,1,4),outcome(p,2,5)
        if a is not None and b is not None:paired.append((o,a,b))
    qualified=len(paired)>=MIN_ROWS and dates_n(paired)>=MIN_DATES
    c={str(e):ce([z[e] for z in paired]) for e in (1,2)} if qualified else {}
    rank=max((1,2),key=lambda e:c[str(e)]) if qualified else 1
    # backward induction on historical paths: compare exit next session to future frozen stop policy.
    # Pool E1/E2 and assets within structure; use event-date count to temper dependent paths.
    model={};counts={}
    for age in (4,3,2,1):
        grouped={}
        for o,p in train:
            for e in (1,2):
                n=maxhold(o,p,e)
                if n<=age+1 or not valid(p.get(e,{}),"debit"):continue
                d=p[e]["debit"];state=mark(p.get(e+age,{}),d)
                stop=outcome(p,e,e+age+1)
                # continuation begins at next decision close, cannot execute there immediately
                x=e+n
                for j in range(age+1,n):
                    if not choose_stop(model,j,p.get(e+j,{}),d):
                        x=e+j+1;break
                cont=outcome(p,e,x)
                grouped.setdefault(state,[]).append((o,stop,cont))
        for state,rr in grouped.items():
            key=f"{age}/{state}";counts[key]={"rows":len(rr),"dates":dates_n(rr)}
            if len(rr)>=MIN_ROWS and dates_n(rr)>=MIN_DATES:
                model[key]=ce([z[2] for z in rr])>ce([z[1] for z in rr])
    return dict(rank=rank,ce=c,entry_dates=dates_n(paired),entry_rows=len(paired),policy=model,counts=counts)
def eligible_history(allrows,year,kind):
    cutoff=(pd.Timestamp(f"{year}-01-01")-pd.Timedelta(days=7)).strftime("%Y-%m-%d")
    return [(o,p) for o,p in allrows if o["structure"]==kind and p and max(r["day"] for r in p.values())<cutoff]
def trade(o,p,mode,f):
    e=2 if mode=="E2_H3" else f["rank"] if mode in ("ENTRY_RANK","CONDITIONAL_GATE") else 1
    if mode=="CONDITIONAL_GATE" and (not f["ce"] or f["ce"][str(e)]<=0):return None,"NO_POSITIVE_TRAIN_CE"
    if maxhold(o,p,e)<3:return None,"NO_H3_WINDOW"
    guard=mode in ("RISK_EXIT","CONDITIONAL_GATE");dynamic=mode in ("STOPPING","RISK_EXIT","CONDITIONAL_GATE")
    if guard:
        before=p.get(e-1,{});d=before.get("debit")
        if not finite(d) or not budget(before,d) or not liquid(before,d):return None,"PRE_ENTRY_RISK_OR_LIQUIDITY"
    a=p.get(e,{})
    if not valid(a,"debit"):return None,"ENTRY_REJECT"
    x,reason=planned_exit(o,p,e,f["policy"],dynamic,guard)
    b=p[x];debit=a["debit"];ok=valid(b,"credit")
    pnl=b["credit"]-debit if ok else -debit
    r={k:o[k] for k in ("key","ticker","structure","event","family","contracts")}
    r.update(mode=mode,entry=a["day"],exit=b["day"],entry_decision=p[e-1]["day"],exit_decision=p[x-1]["day"],hold=x-e,risk=debit,pnl=pnl,y=pnl/debit,status="COMPLETED" if ok else "UNRESOLVED_EXIT",reason=reason,extra_slippage=a["entry_extra"]+(b.get("exit_extra",0) if ok else 0))
    return r,reason
def metrics(rr,opportunities):
    q=[r for r in rr if r["status"]=="COMPLETED"];n=len(q);d=sum(r["risk"] for r in q);p=sum(r["pnl"] for r in q)
    return dict(n=n,dates=len({r["event"] for r in q}),opportunities=opportunities,no_entry=opportunities-len(rr),unresolved=len(rr)-n,pnl=p,debit=d,ret=p/d if d else None,stress_pnl=sum(r["pnl"] for r in rr),mean_hold=float(np.mean([r["hold"] for r in q])) if n else None,win_rate=float(np.mean([r["pnl"]>0 for r in q])) if n else None,es10=float(np.mean(sorted(r["y"] for r in q)[:max(1,math.ceil(.1*n))])) if n else None)
def run(root):
    out=root/"backtest_v24";p=out/"paths.csv";o=out/"opportunities.csv"
    paths={k:{int(r["step"]):r for r in g.to_dict("records")} for k,g in pd.read_csv(p).groupby("key")}
    allrows=[(r,paths.get(r["key"],{})) for r in pd.read_csv(o).to_dict("records")]
    selected=[];audit=[];folds={}
    for year in range(2019,2026):
        for kind in ("CALENDAR","DEBIT"):
            f=fit(eligible_history(allrows,year,kind));folds[f"{year}/{kind}"]=f
            for r,path in allrows:
                if r["structure"]!=kind or not r["event"].startswith(str(year)):continue
                for mode in MODES:
                    tr,reason=trade(r,path,mode,f);audit.append(dict(key=r["key"],event=r["event"],ticker=r["ticker"],structure=kind,mode=mode,reason=reason,status=tr["status"] if tr else "NO_ENTRY"))
                    if tr:selected.append(tr)
    report=dict(version="2.4",input_sha256={x.name:digest(x) for x in (p,o)},folds=folds,qualification="RESEARCH_ONLY",promoted=0,notes="Restricted V22 historical filled cohort; EOD snapshots, no actual fills; missing exit debit-loss stress not maximum loss. Prior-year fit, 7-day embargo; 2023-25 repeatedly examined, not fresh holdout.")
    for name,lo,hi in (("walk_forward","2019","2025"),("holdout","2023","2025"),("development","2019","2022")):
        report[name]={}
        for kind in ("CALENDAR","DEBIT"):
            report[name][kind]={}
            for mode in MODES:
                rr=[r for r in selected if r["structure"]==kind and r["mode"]==mode and lo<=r["event"][:4]<=hi]
                aa=[a for a in audit if a["structure"]==kind and a["mode"]==mode and lo<=a["event"][:4]<=hi]
                report[name][kind][mode]=metrics(rr,len(aa))
                report[name][kind][mode]["by_asset"]={t:metrics([r for r in rr if r["ticker"]==t],sum(a["ticker"]==t for a in aa)) for t in ("SPY","QQQ","IWM")}
    save_rows(out/"selections.csv",selected);save_rows(out/"audit.csv",audit);atomic_json(out/"report.json",report)
    print("V24",len(allrows),len(selected),len(audit))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");a=p.parse_args()
    with (a.state/"v12.lock").open("a") as f:
        fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB);run(a.state)
