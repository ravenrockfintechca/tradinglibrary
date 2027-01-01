"""Chronological utility competition + retrospective purged combinatorial paths."""
import argparse,fcntl,itertools
from pathlib import Path
from collections import defaultdict,Counter
import numpy as np
import pandas as pd
from backtest_v12 import atomic_json,save_rows
from backtest_v11 import digest
from execution_v23 import SIZES,VARIANTS,certainty_equivalent
STRUCTURES=("CALENDAR","DEBIT")
MODES=VARIANTS+("UTILITY_RANK","UTILITY_GATE")
def key(r):return r["event"],r["ticker"],r["structure"]
def eligible(r):return bool(r["gate"])
def opportunities(rows):
    return {key(r):r for r in rows if r["variant"]=="BASE" and eligible(r)}
def score(g):
    q=[x for x in g if x["status"]=="COMPLETED"];total=sum(x["pnl"] for x in q);risk=sum(x["risk"] for x in q)
    u=np.array([r["y"] for r in q]);win=u[u>0];loss=u[u<0]
    return {"n":len(q),"dates":len({x["event"] for x in q}),"unresolved":len(g)-len(q),"pnl":float(total),"debit":float(risk),"return":float(total/risk) if risk else None,"stress_pnl":float(sum(x["pnl"] for x in g)),"extra_slippage":float(sum(x["extra_slippage"] for x in q)),"quote_pnl":float(sum(x["quote_pnl"] for x in q)),"win_rate":float(np.mean(u>0)) if len(u) else None,
    "mean_return":float(u.mean()) if len(u) else None,"payoff_ratio":float(win.mean()/-loss.mean()) if len(win) and len(loss) else None,"es10":float(np.sort(u)[:max(1,int(np.ceil(len(u)*.1)))].mean()) if len(u) else None}
def fit(train,lookup,st):
    # Opportunity zero on absent entry, actual debit-normalized PnL or loss-of-debit stress on fills.
    keys=[k for k in train if k[2]==st];days=sorted({k[0] for k in keys})
    if len(keys)<30 or len(days)<15:return None
    out={}
    for m in VARIANTS:
        d=defaultdict(list)
        for k in keys:
            r=lookup.get((k,m));d[k[0]].append(r["y"] if r else 0.)
        out[m]=certainty_equivalent([np.mean(d[i]) for i in days],1.)
    m=max(VARIANTS,key=lambda x:(out[x],-VARIANTS.index(x)))
    return {"rank":m,"gate":m if out[m]>0 else "NO_TRADE","ce":out,"train_dates":len(days),"train_opportunities":len(keys)}
def walk(opp,lookup):
    out=[];folds={}
    for yr in range(2019,2026):
        cut=str((pd.Timestamp(f"{yr}-01-01")-pd.Timedelta(days=7)).date())
        train=[k for k,r in opp.items() if r["exit"]<cut]
        f={s:fit(train,lookup,s) for s in STRUCTURES};folds[str(yr)]=f
        for k,r in opp.items():
            if not r["event"].startswith(str(yr)):continue
            for m in MODES:
                if m in VARIANTS:src=m
                else:src=(f[k[2]] or {}).get("rank" if m=="UTILITY_RANK" else "gate")
                a=lookup.get((k,src))
                if a:out.append({**a,"mode":m,"chosen":src})
    return out,folds
def purge(train,opp,test,embargo=7):
    dates=sorted(test)
    # caller passes group intervals, preserve gaps between disjoint test groups.
    intervals=[(min(k[0] for k in group),str((pd.Timestamp(max(opp[k]["exit"] for k in group))+pd.Timedelta(days=embargo)).date())) for group in dates]
    return [k for k in train if all(opp[k]["exit"]<a or k[0]>b for a,b in intervals)]
def paths_for(folds,n):
    # Edge-color group/fold incidences: every group occurs once per path,
    # and the two test groups in a fold are assigned distinct paths.
    avail={g:[i for i,f in enumerate(folds) if g in f] for g in range(n)}
    count=len(avail[0]);chosen={}
    def solve(g):
        if g==n:return True
        for perm in itertools.permutations(range(count)):
            if g==0 and perm!=tuple(range(count)):continue
            d=dict(zip(avail[g],perm))
            if any(d[i]==old[i] for old in chosen.values() for i in d.keys()&old.keys()):continue
            chosen[g]=d
            if solve(g+1):return True
            del chosen[g]
        return False
    if not solve(0):raise ValueError("path coloring")
    return [{g:next(i for i,c in chosen[g].items() if c==path) for g in range(n)} for path in range(count)]
def cpcv(opp,lookup):
    days=sorted({k[0] for k in opp});groups=[set(g) for g in np.array_split(days,6)]
    blocks=[sorted(k for k in opp if k[0] in group) for group in groups]
    folds=list(itertools.combinations(range(6),2));pred={};audit=[]
    for i,fg in enumerate(folds):
        test=[blocks[j] for j in fg];test_keys=set(k for g in test for k in g);train=[k for k in opp if k not in test_keys]
        clean=purge(train,opp,test)
        f={s:fit(clean,lookup,s) for s in STRUCTURES}
        audit.append({"fold":i,"test":list(fg),"train_before":len(train),"train_after":len(clean),"fits":f})
        for j in fg:
            for mode in ("UTILITY_RANK","UTILITY_GATE"):
                p=[]
                for k in blocks[j]:
                    src=(f[k[2]] or {}).get("rank" if mode=="UTILITY_RANK" else "gate")
                    z=lookup.get((k,src))
                    if z:p.append(z)
                pred[i,j,mode]=p
    paths=paths_for(folds,6)
    return {"groups":[{"first":min(z),"last":max(z),"dates":len(z)} for z in groups],"folds":audit,"paths":[{"mapping":p,**{m:score([r for j,i in p.items() for r in pred[i,j,m]]) for m in ("UTILITY_RANK","UTILITY_GATE")}} for p in paths],"interpretation":"retrospective CPCV can train on future nonoverlapping blocks; not forward deployment and not independent from Walk-Forward"}
def report(rows,selected,opp,lo,hi,audit):
    sels=[r for r in selected if lo<=r["event"]<=hi and r["exit"]<=hi]
    eligible_keys={k for k,r in opp.items() if lo<=r["event"]<=hi and r["exit"]<=hi}
    ret={}
    for st in STRUCTURES:
        kset={k for k in eligible_keys if k[2]==st}
        m={mode:{**score([r for r in sels if r["structure"]==st and r["mode"]==mode]),"opportunities":len(kset)} for mode in MODES}
        cap={}
        for mode in VARIANTS:
            cap[mode]={str(size):{**score([r for r in rows if key(r) in kset and r["size"]==size and r["variant"]==mode]),"opportunities":len(kset),"entry_reject_or_no_pair":len(kset)-sum(key(r) in kset and r["size"]==size and r["variant"]==mode for r in rows)} for size in SIZES}
        ret[st]={"modes":m,"capacity":cap}
    return ret
def run(root):
    out=root/"backtest_v23";p=out/"candidates.csv";rows=pd.read_csv(p).to_dict("records");audit=pd.read_csv(out/"audit.csv").to_dict("records")
    # Construct opportunities from audit, including baseline q=1 rejected (observed V22 filled cohort).
    a=[r for r in audit if r["variant"]=="BASE" and (r.get("size")==1 or r["status"] in ("INVALID_SIGNAL","NO_SIGNAL_PAIR"))]
    opp=opportunities(a);lookup={(key(r),r["variant"]):r for r in rows if r["size"]==1 and key(r) in opp}
    selected,folds=walk(opp,lookup)
    save_rows(out/"selections.csv",selected)
    r={"version":"2.3","input_sha256":digest(p),"opportunities":len(opp),"rules":"baseline gated V22 opportunity cohort, q1 dynamic stress, adverse 0.10 + 0.25 sqrt(q/depth) quoted spread on each leg and side; min 30 opportunities/15 event dates for annual CE; strictly prior Jan1-7d; CPCV 6 groups 2 test, overlap purge + 7d embargo; all research, no promotion","folds":folds,"cpcv":cpcv(opp,lookup),"promoted":0}
    for k,l,h in (("holdout","2023-01-01","2025-12-31"),("walk_forward","2019-01-01","2025-12-31"),("development","2019-01-01","2022-12-31")):r[k]=report(rows,selected,opp,l,h,audit)
    atomic_json(out/"report.json",r);return r
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");a=p.parse_args()
    with (a.state/"v12.lock").open("a") as l:
        fcntl.flock(l,fcntl.LOCK_EX|fcntl.LOCK_NB);r=run(a.state);print("V23_REPORT",r["opportunities"],len(r["cpcv"]["paths"]))
