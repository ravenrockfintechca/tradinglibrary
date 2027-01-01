"""Event-conditioned execution surface. Existing verified V24 EOD paths only."""
import argparse, fcntl, math
from pathlib import Path
from collections import defaultdict
import numpy as np
import pandas as pd
from execution_v23 import certainty_equivalent as ce
from qualify_v24 import valid, maxhold, eligible_history, metrics, mark
from backtest_v12 import atomic_json, save_rows
from backtest_v11 import digest

ACTIONS=((1,2),(1,3),(1,5),(2,3))
MODES=("BASE_H3","FAMILY_SURFACE","ADAPTIVE_EXIT","STRICT_GATE")
MIN_DATES=15; FAMILY_MIN=8; SHRINK=10; BOOT=2000

def clusters(rows):
    g=defaultdict(list)
    for date,y in rows:g[date].append(float(y))
    return np.array([np.mean(g[d]) for d in sorted(g)],float)
def ci(x,alpha=.05):
    if len(x)<2:return [None,None]
    rng=np.random.default_rng(2501)
    means=x[rng.integers(0,len(x),size=(BOOT,len(x)))].mean(1)
    return [float(np.quantile(means,alpha/2)),float(np.quantile(means,1-alpha/2))]
def action_value(o,p,e,h):
    a=p.get(e,{})
    # No entry = zero opportunity score. Missing exit = debit loss stress, not realized.
    if maxhold(o,p,e)<h or not valid(a,"debit"):return 0.
    b=p.get(e+h,{})
    return (b["credit"]-a["debit"])/a["debit"] if valid(b,"credit") else -1.
def action_key(e,h):return f"E{e}_H{h}"
def fit_surface(train,family):
    result={}
    for e,h in ACTIONS:
        pool=clusters([(o["event"],action_value(o,p,e,h)) for o,p in train])
        local=clusters([(o["event"],action_value(o,p,e,h)) for o,p in train if o["family"]==family])
        w=len(local)/(len(local)+SHRINK) if len(local)>=FAMILY_MIN else 0.
        score=(1-w)*ce(pool)+w*ce(local) if len(pool)>=MIN_DATES and w else ce(pool) if len(pool)>=MIN_DATES else None
        # Unshrunk local mean CI, conservative multiple-action correction. No selection on test outcomes.
        bounds=ci(local,.05/len(ACTIONS)) if len(local)>=MIN_DATES else [None,None]
        result[action_key(e,h)]=dict(pool_dates=len(pool),family_dates=len(local),ce=score,local_ce=ce(local) if len(local) else None,local_mean=float(local.mean()) if len(local) else None,mean_ci=bounds,weight=w)
    eligible=[(e,h) for e,h in ACTIONS if result[action_key(e,h)]["ce"] is not None]
    chosen=max(eligible,key=lambda a:result[action_key(*a)]["ce"]) if eligible else (1,3)
    q=result[action_key(*chosen)]
    strict=q["ce"] is not None and q["ce"]>0 and q["local_ce"] is not None and q["local_ce"]>0 and q["mean_ci"][0] is not None and q["mean_ci"][0]>0
    return dict(actions=result,chosen=list(chosen),strict=bool(strict))

def transition(train,family):
    # One-step continuation versus exit NEXT close, both labels in past training data.
    out={}
    for age in (1,2,3):
        for state in ("UP","DOWN"):
            rows=[]
            for o,p in train:
                a=p.get(1,{})
                if maxhold(o,p,1)<age+2 or not valid(a,"debit") or mark(p.get(1+age,{}),a["debit"])!=state:continue
                rows.append((o,action_value(o,p,1,age+2)-action_value(o,p,1,age+1)))
            pool=clusters([(o["event"],z) for o,z in rows]);loc=clusters([(o["event"],z) for o,z in rows if o["family"]==family])
            w=len(loc)/(len(loc)+SHRINK) if len(loc)>=FAMILY_MIN else 0.
            v=(1-w)*ce(pool)+(w*ce(loc) if w else 0.) if len(pool)>=MIN_DATES else None
            out[f"{age}/{state}"]=dict(ce_increment=v,pool_dates=len(pool),family_dates=len(loc))
    return out

def execute(o,p,mode,f):
    e,h=(1,3) if mode in ("BASE_H3","ADAPTIVE_EXIT") else f["surface"]["chosen"]
    if mode=="STRICT_GATE" and not f["surface"]["strict"]:return None,"NO_QUALIFIED_TRAIN_CELL"
    if maxhold(o,p,e)<h or not valid(p.get(e,{}),"debit"):return None,"NO_ENTRY_OR_WINDOW"
    reason="FIXED_SURFACE";a=p[e]
    if mode=="ADAPTIVE_EXIT":
        n=maxhold(o,p,e);h=n;reason="MAX_HOLD"
        for age in range(1,n):
            state=mark(p.get(e+age,{}),a["debit"])
            val=f["transition"].get(f"{age}/{state}",{}).get("ce_increment")
            if state=="MISSING" or (val is None and age>=2) or (val is not None and val<=0):
                h=age+1;reason="CONDITIONAL_EXIT";break
    b=p[e+h];ok=valid(b,"credit");d=a["debit"];pnl=b["credit"]-d if ok else -d
    r={k:o[k] for k in ("key","ticker","structure","event","family","contracts")}
    r.update(mode=mode,entry=a["day"],exit=b["day"],entry_decision=p[e-1]["day"],exit_decision=p[e+h-1]["day"],hold=h,risk=d,pnl=pnl,y=pnl/d,status="COMPLETED" if ok else "UNRESOLVED_EXIT",reason=reason)
    return r,reason

def descriptive(rows):
    # Same-entry, same-horizon comparison; separate coverage. Cluster event-date effects.
    surface=[];survival=[];latency=[]
    for kind in ("CALENDAR","DEBIT"):
        for family in sorted({o["family"] for o,p in rows if o["structure"]==kind}|{"ALL"}):
            group=[(o,p) for o,p in rows if o["structure"]==kind and (family=="ALL" or o["family"]==family)]
            for e in (1,2):
                for h in range(1,6):
                    v=[(o["event"],action_value(o,p,e,h)) for o,p in group if maxhold(o,p,e)>=h and valid(p.get(e,{}),"debit")]
                    x=clusters(v);surface.append(dict(structure=kind,family=family,entry=e,hold=h,n=len(v),dates=len(x),mean=float(x.mean()) if len(x) else None,ce=ce(x) if len(x) else None,ci=ci(x)))
            # latency on common valid entry + exit pairs; not effect of delay in unmatched candidates
            pairs=[(o["event"],action_value(o,p,2,3)-action_value(o,p,1,3)) for o,p in group if maxhold(o,p,2)>=3 and all(valid(p.get(e,{}),"debit") and valid(p.get(e+3,{}),"credit") for e in (1,2))]
            x=clusters(pairs);latency.append(dict(structure=kind,family=family,n=len(pairs),dates=len(x),mean_delta=float(x.mean()) if len(x) else None,ci=ci(x)))
            # Empirical survival of first positive H1 liquidation mark: first nonpositive is failure.
            # missing quote or end of available path right-censors at last observed age.
            alive=[(o,p) for o,p in group if valid(p.get(1,{}),"debit") and valid(p.get(2,{}),"credit") and p[2]["credit"]>p[1]["debit"]]
            prob=1.;half=None
            for h in range(2,6):
                obs=[];censored=0;fails=0;at_risk=len(alive)
                for o,p in alive:
                    if maxhold(o,p,1)<h or not valid(p.get(1+h,{}),"credit"):censored+=1
                    elif p[1+h]["credit"]<=p[1]["debit"]:fails+=1
                    else:obs.append((o,p))
                den=at_risk-censored
                if den:prob*=1-fails/den
                if den and prob<=.5 and half is None:half=h
                survival.append(dict(structure=kind,family=family,age=h,at_risk=at_risk,observed=den,fail=fails,censored=censored,survival=prob if den else None,half_life_age=half))
                alive=obs
    return dict(surface=surface,survival=survival,latency=latency)

def run(root):
    src=root/"backtest_v24";out=root/"backtest_v25";out.mkdir(parents=True,exist_ok=True)
    paths={k:{int(r["step"]):r for r in g.to_dict("records")} for k,g in pd.read_csv(src/"paths.csv").groupby("key")}
    rows=[(o,paths.get(o["key"],{})) for o in pd.read_csv(src/"opportunities.csv").to_dict("records")]
    selected=[];audit=[];folds={}
    for year in range(2019,2026):
        for kind in ("CALENDAR","DEBIT"):
            train=eligible_history(rows,year,kind)
            for family in sorted({o["family"] for o,p in rows if o["structure"]==kind}):
                f=dict(surface=fit_surface(train,family),transition=transition(train,family))
                folds[f"{year}/{kind}/{family}"]=f
                for o,p in rows:
                    if o["structure"]!=kind or o["family"]!=family or not o["event"].startswith(str(year)):continue
                    for mode in MODES:
                        r,why=execute(o,p,mode,f)
                        audit.append(dict(key=o["key"],event=o["event"],structure=kind,ticker=o["ticker"],mode=mode,reason=why,status=r["status"] if r else "NO_ENTRY"))
                        if r:selected.append(r)
    report=dict(version="2.5",qualification="RESEARCH_ONLY",promoted=0,input_sha256={n:digest(src/n) for n in ("paths.csv","opportunities.csv","replay.json")},folds=folds,notes="Restricted V24 cohort, historical reuse, no fresh prospective test; no actual fills, no data onboarding. Date-cluster CE, fixed shrinkage, four prespecified actions; bootstrap descriptive, does not prove independent events; survival conditional on H1 positive mark, not alpha half-life.")
    for name,lo,hi in (("walk_forward","2019","2025"),("holdout","2023","2025")):
        report[name]={}
        for kind in ("CALENDAR","DEBIT"):
            report[name][kind]={}
            for mode in MODES:
                rr=[r for r in selected if r["structure"]==kind and r["mode"]==mode and lo<=r["event"][:4]<=hi]
                aa=[a for a in audit if a["structure"]==kind and a["mode"]==mode and lo<=a["event"][:4]<=hi]
                m=metrics(rr,len(aa));x=clusters([(a["event"],next((r["y"] for r in rr if r["key"]==a["key"]),0.)) for a in aa])
                m.update(opportunity_mean=float(x.mean()) if len(x) else None,opportunity_ci=ci(x),event_clusters=len(x))
                report[name][kind][mode]=m
        report[name]["diagnostic"]=descriptive([(o,p) for o,p in rows if lo<=o["event"][:4]<=hi])
    save_rows(out/"selections.csv",selected);save_rows(out/"audit.csv",audit);atomic_json(out/"report.json",report)
    print("V25",len(rows),len(selected),len(audit))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");a=p.parse_args()
    with (a.state/"v12.lock").open("a") as f:
        fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB);run(a.state)
