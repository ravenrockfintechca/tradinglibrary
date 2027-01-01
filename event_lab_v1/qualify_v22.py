"""Annual expanding conditional alpha surfaces and fixed-family multiplicity audit."""
import argparse,fcntl,json
from pathlib import Path
from collections import defaultdict,Counter
import numpy as np
import pandas as pd
from scipy.stats import norm
from backtest_v12 import atomic_json,save_rows
from backtest_v11 import digest
from backtest_v20 import summary
from backtest_v17 import block_id
from qualification_v21 import date_means
STRUCTURES=("CALENDAR","DEBIT")
MODES=("BASE","ROBUST","STRUCTURAL","CONDITIONAL","STRICT")
FEATURES={"CALENDAR":("event_q_minus_p","q_minus_p_var","post_iv_premium"),"DEBIT":("directional_p_minus_q","q_minus_p_var","signal_friction")}
def finite(x):return x is not None and np.isfinite(x)
def ready(r):
    return all(finite(r.get(k)) for k in FEATURES[r["structure"]])
def eligible(r):
    if r["structure"]=="DEBIT":return True
    if r["variant"]=="BASE":return bool(r["gate"])
    return finite(r.get("post_iv_premium")) and r["post_iv_premium"]>=.02
def cell(r):
    if not ready(r):return None
    s=r["structure"];edge=(r["event_q_minus_p"]>0 and r["q_minus_p_var"]>0) if s=="CALENDAR" else r["directional_p_minus_q"]>0
    return int(edge),int(r["high_vol"]>=.5)
def alpha(train,r):
    # 2D conditional alpha surface: edge sign × lagged high-vol regime.
    # Four cells per structure, date clusters; fixed skeptical zero prior,
    # disjoint siblings used as parent, variance floor and between-cell variance.
    if not ready(r):return None
    t=[x for x in train if ready(x)]
    y=date_means(t)
    if len(t)<30 or len(y)<15:return None
    c=cell(r);local=[x for x in t if cell(x)==c];other=[x for x in t if cell(x)!=c]
    z=date_means(other);w=date_means(local);sig=max(.25**2,float(y.var(ddof=1)))
    v=1/(16+len(z)/sig);m=float(v*z.sum()/sig);v+=.15**2
    v2=1/(1/v+len(w)/sig);m2=float(v2*(m/v+w.sum()/sig))
    return {"alpha_mean":m2,"alpha_lcb":m2-norm.ppf(.95)*np.sqrt(v2),"alpha_p_positive":float(norm.cdf(m2/np.sqrt(v2))),"alpha_cell_dates":len(w),"alpha_train_dates":len(y),"alpha_cell":str(c)}
def walk(rows):
    rows=sorted(rows,key=lambda x:(x["event"],x["ticker"],x["variant"],x["structure"]))
    sel=[];forecasts=[];folds={}
    for yr in range(2019,2026):
        cutoff=str((pd.Timestamp(f"{yr}-01-01")-pd.Timedelta(days=7)).date())
        trains={s:[r for r in rows if r["structure"]==s and r["variant"]=="ROBUST" and r["exit"]<cutoff and eligible(r)] for s in STRUCTURES}
        folds[str(yr)]={s:{"rows":len(t),"dates":len(date_means(t)),"max_exit":max((x["exit"] for x in t),default=None)} for s,t in trains.items()}
        for r in rows:
            if r["event"][:4]!=str(yr):continue
            if not eligible(r):continue
            mode=r["variant"];sel.append({**r,"mode":mode})
            if mode!="ROBUST":continue
            c=cell(r);a=alpha(trains[r["structure"]],r)
            forecasts.append({**r,**(a or {}),"cell_ready":c is not None,"structural_pass":bool(c and c[0]),"strict_pass":bool(a and a["alpha_lcb"]>0 and a["alpha_cell_dates"]>=20)})
            if c and c[0]:sel.append({**r,"mode":"STRUCTURAL"})
            if a and a["alpha_mean"]>0:sel.append({**r,**a,"mode":"CONDITIONAL"})
            if a and a["alpha_lcb"]>0 and a["alpha_cell_dates"]>=20:sel.append({**r,**a,"mode":"STRICT"})
    return sel,forecasts,folds
def block_p(rows):
    # Event means of unit-debit returns, clustered into contiguous two-month groups.
    # Random sign test under symmetric independent block null: diagnostic only.
    d=defaultdict(list)
    for r in rows:d[r["event"]].append(r["y"])
    b=defaultdict(list)
    for k,v in d.items():b[block_id(k)].append(float(np.mean(v)))
    z=np.array([sum(b[k]) for k in sorted(b)])
    if len(z)<12 or len(d)<20:return {"p":1.,"blocks":len(z),"dates":len(d),"tested":False}
    rng=np.random.default_rng(220);sim=rng.choice([-1,1],size=(20000,len(z)))@z
    return {"p":float((1+sum(sim>=z.sum()))/20001),"blocks":len(z),"dates":len(d),"tested":True}
def holm(ps):
    order=sorted(ps,key=lambda k:(ps[k],k));m=len(order);last=0.;out={}
    for j,k in enumerate(order):
        last=max(last,min(1.,(m-j)*ps[k]));out[k]=last
    return out
def greek(g):
    z=[r for r in g if finite(r.get("greek_net_pnl"))]
    ks=("delta","gamma","vega","theta","rho","nonlinear_model_residual","market_model_residual","execution_drag","net_pnl","mid_pnl","exact_spot","exact_iv","exact_time","exact_rate")
    v={k:float(sum(r["greek_"+k] for r in z)) for k in ks}
    resid=sum(v[k] for k in ks[:8])-v["net_pnl"]
    if abs(resid)>1e-5:raise ValueError("Greeks not reconciled")
    return {"n":len(z),"total":v,"unattributed_completed":sum(r["status"]=="COMPLETED" for r in g)-len(z),"reconciliation_error":resid}
def features(g):
    result={}
    for k in ("event_q","event_p","event_q_minus_p","q_cdf","p_cdf","directional_p_minus_q","q_logvar","p_realized_var","q_minus_p_var","post_iv_premium","signal_friction"):
        z=[float(r[k]) for r in g if finite(r.get(k))]
        result[k]={"n":len(z),"mean":float(np.mean(z)) if z else None,"median":float(np.median(z)) if z else None}
    for suffix in ("m3","m1","0","1","3"):
        z=[r for r in g if finite(r.get("q_cdf_"+suffix)) and finite(r.get("p_cdf_"+suffix))]
        result["cdf_"+suffix]={"n":len(z),"q":float(np.mean([r["q_cdf_"+suffix] for r in z])) if z else None,"p":float(np.mean([r["p_cdf_"+suffix] for r in z])) if z else None}
    return result
def asymmetry(rows):
    q=[r for r in rows if r["status"]=="COMPLETED"]
    if not q:return {"n":0}
    y=np.array([r["y"] for r in q]);win=y[y>0];loss=y[y<0]
    return {"n":len(y),"mean_unit_return":float(y.mean()),"mean_win":float(win.mean()) if len(win) else None,"mean_loss":float(loss.mean()) if len(loss) else None,
            "payoff_ratio":float(win.mean()/-loss.mean()) if len(win) and len(loss) else None,"es10":float(np.sort(y)[:max(1,int(np.ceil(.1*len(y))))].mean())}
def report(rows,sel,lo,hi):
    w=[x for x in rows if lo<=x["event"]<=hi and x["exit"]<=hi];s=[x for x in sel if lo<=x["event"]<=hi and x["exit"]<=hi]
    g={f"{st}/{m}":[r for r in s if r["structure"]==st and r["mode"]==m] for st in STRUCTURES for m in MODES}
    # 8 extra exploratory surface cells included in the same 18-test family.
    for st in STRUCTURES:
        for a in (0,1):
            for b in (0,1):g[f"{st}/CELL_{a}{b}"]=[r for r in w if r["structure"]==st and r["variant"]=="ROBUST" and eligible(r) and cell(r)==(a,b)]
    p={k:block_p(v) for k,v in g.items()};adj=holm({k:v["p"] for k,v in p.items()})
    result={}
    for k,v in g.items():
        metric=summary(v)
        for q in ("quote","stress"):
            metric[q].pop("six_variant_ci",None);metric[q].pop("numerical_gate",None)
        result[k]={**metric,"asymmetry":asymmetry(v),"greeks":greek(v),"test":{**p[k],"holm_p":adj[k]},"qualified":False}
        if "/CELL_" not in k:
            result[k]["ticker_breakdown"]={t:{"n":len(z),"pnl":float(sum(r["pnl"] for r in z)),"risk":float(sum(r["risk"] for r in z))} for t in ("SPY","QQQ","IWM") if (z:=[r for r in v if r["ticker"]==t and r["status"]=="COMPLETED"])}
    # Paired alternative versus baseline (includes identical contracts), no statistical promotion.
    paired={}
    for st in STRUCTURES:
        q={x["variant"]:{(r["event"],r["ticker"]):r for r in w if r["structure"]==st and r["variant"]==x["variant"] and eligible(r)} for x in ({"variant":"BASE"},{"variant":"ROBUST"})}
        keys=q["BASE"].keys()&q["ROBUST"].keys()
        keys=[k for k in keys if q["BASE"][k]["status"]==q["ROBUST"][k]["status"]=="COMPLETED"]
        paired[st]={"n":len(keys),"changed":sum(q["ROBUST"][k]["changed"] for k in keys),"base_pnl":sum(q["BASE"][k]["pnl"] for k in keys),"robust_pnl":sum(q["ROBUST"][k]["pnl"] for k in keys),"base_friction":float(np.mean([q["BASE"][k]["signal_friction"] for k in keys])) if keys else None,"robust_friction":float(np.mean([q["ROBUST"][k]["signal_friction"] for k in keys])) if keys else None}
    return {"modes":result,"features":{st:features([r for r in w if r["structure"]==st and r["variant"]=="BASE"]) for st in STRUCTURES},"paired":paired}
def run(root):
    out=root/"backtest_v22";p=out/"candidates.csv";rows=pd.read_csv(p).to_dict("records")
    sel,f,folds=walk(rows);save_rows(out/"selections.csv",sel);save_rows(out/"conditional_forecasts.csv",f)
    r={"version":"2.2","candidate_sha256":digest(p),"candidates":len(rows),"forecast_count":len(f),"folds":folds,"promoted":0,"forward_signals":0}
    for key,l,h in (("holdout","2023-01-01","2025-12-31"),("walk_forward","2019-01-01","2025-12-31"),("development","2019-01-01","2022-12-31")):r[key]=report(rows,sel,l,h)
    atomic_json(out/"report.json",r);return r
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");p=a.parse_args()
    with (p.state/"v12.lock").open("a") as l:
        fcntl.flock(l,fcntl.LOCK_EX|fcntl.LOCK_NB);r=run(p.state);print("V22_REPORT",r["candidates"],r["forecast_count"])
