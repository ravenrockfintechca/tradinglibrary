"""V2.0 shadow competition on previously replayed real bid/ask option cashflows."""
import argparse,fcntl,json
from pathlib import Path
from datetime import datetime,timezone
from collections import Counter,defaultdict
import numpy as np
import pandas as pd
from backtest_v11 import digest
from backtest_v12 import atomic_json,save_rows
from backtest_v17 import stats,block_id
from adaptive_v20 import EXPERTS,ridge,predict_ridge,weights,loss_update,distribution,reject,sharpe,dsr
STRUCTURES={"CALENDAR":("19",None),"DIAGONAL":("18","DIAGONAL"),"DEBIT":("17","COMMON_H3")}
MODES=("CALENDAR_SSVI","DIAGONAL_SSVI","DEBIT_BASE","EQUAL_EXPERT","ONLINE_MEAN","ONLINE_NO_TRADE")
REGIME=["high_vol","change_recent","dcc_yield","dcc_usd","dcc_gold"]
SIMPLE=["is_ecb","direction","shock_size","gate","premium","short_iv"]
def load_candidates(root):
    st=pd.read_csv(root/"backtest_v19/daily_states.csv",parse_dates=["date"]).set_index("date").sort_index()
    rows=[];audit=[];hashes={};tally={}
    p=root/"backtest_v19/daily_states.csv";hashes[str(p.relative_to(root))]=digest(p)
    for name,(ver,variant) in STRUCTURES.items():
        for t in ("SPY","QQQ","IWM"):
            dr=root/("backtest_v"+ver);ap=dr/(t+"_audit.csv");tp=dr/(t+"_trades.csv")
            for p in (ap,tp):hashes[str(p.relative_to(root))]=digest(p)
            a=pd.read_csv(ap);q=pd.read_csv(tp)
            if variant is not None:a=a[a.variant.eq(variant)];q=q[q.variant.eq(variant)]
            a=a[a.family.isin(["FOMC","ECB"])];q=q[q.family.isin(["FOMC","ECB"])]
            # unique candidate per structure, asset, event. Status only used to distinguish fill or no fill.
            if a.event.duplicated().any() or q.event.duplicated().any():raise ValueError("duplicate event")
            q=q.set_index("event")
            if set(q.index)!=set(a.loc[a.status.eq("COMPLETED"),"event"]):raise ValueError("quote/audit coverage mismatch")
            for r in a.to_dict("records"):
                event=r["event"];status=r["status"];base={"structure":name,"ticker":t,"event":event,"family":r["family"],"status":status}
                if status not in ("COMPLETED","UNRESOLVED_EXIT"):
                    audit.append(base);continue
                day=pd.Timestamp(event);past=st.loc[:day-pd.Timedelta(days=8)]
                if past.empty or (day-past.index[-1]).days>16:audit.append({**base,"status":"NO_REGIME"});continue
                sd=past.index[-1];s=past.iloc[-1]
                # Fill availability is known at entry, not inferred from exit quality; unresolved retained.
                if status=="COMPLETED":
                    if event not in q.index:raise ValueError("missing real quote outcome")
                    tr=q.loc[event]
                    if str(tr.entry)!=str(r["entry"]) or str(tr.exit)!=str(r["exit"]):raise ValueError("date mismatch")
                    risk=float(tr.risk);pnl=float(tr.pnl);contracts=str(tr.contracts)
                    if "risk" in r and pd.notna(r["risk"]) and abs(risk-float(r["risk"]))>1e-8:raise ValueError("entry mismatch")
                    if "pnl" in r and pd.notna(r["pnl"]) and abs(pnl-float(r["pnl"]))>1e-8:raise ValueError("pnl mismatch")
                    if "contracts" in r and pd.notna(r["contracts"]) and contracts!=str(r["contracts"]):raise ValueError("contract mismatch")
                else:
                    risk=float(r["risk"]);pnl=-risk;contracts=str(r.get("contracts","UNRESOLVED"))
                if risk<=0 or not np.isfinite([risk,pnl]).all():raise ValueError("bad quote label")
                # Unit-debit return is a research score, not a certified maximum loss.
                gate=True if name=="DEBIT" else bool(r["gate"])
                direction=int(-np.sign(r["z"])) if name=="DEBIT" else int(r["direction"])
                mag=abs(float(r["z"])) if name=="DEBIT" else abs(float(r["rate_bp"]))/10
                x={**base,"entry":str(r["entry"]),"exit":str(r["exit"]),"risk":risk,"pnl":pnl,"y":pnl/risk,"contracts":contracts,
                   "gate":gate,"direction":direction,"shock_size":mag,"is_ecb":int(r["family"]=="ECB"),"premium":0. if name=="DEBIT" else float(r["premium"]),"short_iv":0. if name=="DEBIT" else float(r["short_iv"]),
                   "vrp_edge":float(r["vrp_edge"]) if name=="CALENDAR" else 0.,"state_date":str(sd.date()),**{k:float(s[k]) for k in REGIME}}
                rows.append(x);audit.append(base)
            tally[name+"/"+t]={"audited":len(a),"completed_source":len(q)}
    return rows,audit,hashes,tally
def fit_models(train,structure):
    if len(train)<30 or len(set(r["event"] for r in train))<15:return None
    simple=SIMPLE;reg=SIMPLE+REGIME+(["vrp_edge"] if structure=="CALENDAR" else [])
    y=np.array([r["y"] for r in train]);return {"mean":float(y.mean()),"train":train,"simple":ridge([[r[k] for k in simple] for r in train],y),"regime":ridge([[r[k] for k in reg] for r in train],y),"cols":reg}
def forecast(f,r):
    g=[x["y"] for x in f["train"] if x["family"]==r["family"] and x["gate"]==r["gate"]]
    conditional=(sum(g)+20*f["mean"])/(len(g)+20)
    return np.array([f["mean"],conditional,predict_ridge(f["simple"],[r[k] for k in SIMPLE]),predict_ridge(f["regime"],[r[k] for k in f["cols"]])])
def annual_models(rows):
    models={};folds={}
    for year in range(2016,2026):
        cutoff=str((pd.Timestamp(f"{year}-01-01")-pd.Timedelta(days=7)).date())
        d={};f={}
        for name in STRUCTURES:
            tr=[r for r in rows if r["structure"]==name and r["exit"]<cutoff]
            d[name]=fit_models(tr,name);f[name]={"training_n":len(tr),"dates":len(set(r["event"] for r in tr)),"max_exit":max((r["exit"] for r in tr),default=None),"ready":d[name] is not None}
        models[year]=d;folds[str(year)]=f
    return models,folds
def compete(rows):
    models,folds=annual_models(rows);loss={s:np.zeros(len(EXPERTS)) for s in STRUCTURES};history={s:[] for s in STRUCTURES};pending=[];predictions=[];selected=[];opportunities=[]
    events=sorted(set(r["event"] for r in rows))
    for day in events:
        # Entire event/structure batch settles only when the last hypothetical exit has occurred.
        mature=[b for b in pending if b["settled"]<day];pending=[b for b in pending if b["settled"]>=day]
        for b in sorted(mature,key=lambda x:(x["settled"],x["event"],x["structure"])):
            name=b["structure"];g=b["rows"]
            loss[name]+=np.mean([loss_update(r["pred"],r["y"]) for r in g],axis=0)
            history[name]+=[{"event":r["event"],"high_vol":r["high_vol"],"gate":r["gate"],"residual":r["y"]-r["online"]} for r in g]
        yr=int(day[:4]);f=models[yr]
        if not any(x is not None for x in f.values()):continue
        g=[r for r in rows if r["event"]==day and f[r["structure"]] is not None];ranked=[]
        for r in g:
            name=r["structure"];p=forecast(f[name],r);w=weights(loss[name]);online=float(w@p);equal=float(p.mean());d=distribution(history[name],r,online);why=reject(r["gate"],d)
            x={**r,"equal":equal,"online":online,"pred":p,"weights":w,"distribution":d,"reason":why}
            ranked.append(x)
            predictions.append({**r,"equal":equal,"online":online,**{"pred_"+k:float(v) for k,v in zip(EXPERTS,p)},**{"weight_"+k:float(v) for k,v in zip(EXPERTS,w)},**({"dist_"+k:v for k,v in d.items()} if d else {}),"reason":why})
        for name in STRUCTURES:
            g2=[r for r in ranked if r["structure"]==name]
            if g2:pending.append({"event":day,"structure":name,"settled":max(r["exit"] for r in g2),"rows":g2})
        for t in sorted(set(r["ticker"] for r in ranked)):
            g2=[r for r in ranked if r["ticker"]==t];eligible=[r for r in g2 if r["gate"]]
            picks={}
            for mode,name in (("CALENDAR_SSVI","CALENDAR"),("DIAGONAL_SSVI","DIAGONAL"),("DEBIT_BASE","DEBIT")):
                picks[mode]=next((r for r in eligible if r["structure"]==name),None)
            for mode,key in (("EQUAL_EXPERT","equal"),("ONLINE_MEAN","online")):
                cand=[r for r in eligible if r[key]>0];picks[mode]=max(cand,key=lambda r:(r[key],r["structure"])) if cand else None
            cand=[r for r in eligible if r["reason"]=="PASS"]
            picks["ONLINE_NO_TRADE"]=max(cand,key=lambda r:(r["distribution"]["lcb"],r["structure"])) if cand else None
            opportunities.append({"event":day,"ticker":t,"eligible_structures":len(eligible),"available_structures":len(g2),"all_models_ready":all(x is not None for x in f.values()),**{m:(p["structure"] if p else "NO_TRADE") for m,p in picks.items()}})
            for m,p in picks.items():
                if p:selected.append({k:v for k,v in p.items() if k not in ("pred","weights","distribution")} | {"mode":m})
    return predictions,selected,opportunities,folds
def summary(rows):
    if not rows:return {"quote":{"n":0},"stress":{"n":0},"unresolved":0,"structures":{}}
    q=[x for x in rows if x["status"]=="COMPLETED"]
    def met(x):
        if not x:return {"n":0}
        r=stats(x);r.pop("four_variant_adjusted_ci",None);r.pop("qualifies",None)
        groups=defaultdict(list)
        for z in x:groups[block_id(z["event"])].append(z["pnl"])
        s=np.asarray([sum(v) for v in groups.values()]);n=np.asarray([len(v) for v in groups.values()])
        j=np.random.default_rng(200).integers(len(s),size=(10000,len(s)));b=s[j].sum(1)/n[j].sum(1)
        lo,hi=map(float,np.quantile(b,[.05/(2*len(MODES)),1-.05/(2*len(MODES))]))
        r["six_variant_ci"]=[lo,hi];r["numerical_gate"]=bool(r["event_dates"]>=20 and r["two_month_blocks"]>=12 and lo>0)
        return r
    return {"quote":met(q),"stress":met(rows),"unresolved":len(rows)-len(q),"structures":dict(Counter(x["structure"] for x in rows))}
def month_scores(rows,lo,hi):
    months=pd.period_range(lo,hi,freq="M");s=pd.Series(0.,index=months)
    for r in rows:s.loc[pd.Period(r["exit"],freq="M")]+=r["y"]
    return s.to_numpy()
def summarize(pred,selected,opp,lo,hi):
    picks=[r for r in selected if lo<=r["event"]<=hi and r["exit"]<=hi]
    pr=[r for r in pred if lo<=r["event"]<=hi and r["exit"]<=hi]
    o=[r for r in opp if lo<=r["event"]<=hi]
    ret={m:summary([r for r in picks if r["mode"]==m]) for m in MODES}
    score={m:month_scores([r for r in picks if r["mode"]==m],lo,hi) for m in MODES}
    sr=[v for x in score.values() if (v:=sharpe(x)) is not None];sd=float(np.std(sr,ddof=1)) if len(sr)>=2 else None
    for m in MODES:
        ret[m]["dsr"]=({str(n):dsr(score[m],sd,n) for n in (6,64,512)} if sd is not None else {})
        ret[m]["opportunities"]=len(o);ret[m]["selected"]=sum(r["mode"]==m for r in picks)
    p=[r for r in pr if "dist_q10" in r and r["status"]=="COMPLETED"]
    cal={name:{"n":len(g),"coverage_80":float(np.mean([r["dist_q10"]<=r["y"]<=r["dist_q90"] for r in g])),"below_q10":float(np.mean([r["y"]<r["dist_q10"] for r in g])),"mean_error":float(np.mean([r["dist_mean"]-r["y"] for r in g])),"equal_mae":float(np.mean([abs(r["equal"]-r["y"]) for r in g])),"online_mae":float(np.mean([abs(r["online"]-r["y"]) for r in g])),"average_weights":{k:float(np.mean([r["weight_"+k] for r in g])) for k in EXPERTS}} for name in STRUCTURES if (g:=[r for r in p if r["structure"]==name])}
    experts={}
    for name in STRUCTURES:
        g=[r for r in pr if r["structure"]==name and r["status"]=="COMPLETED"]
        if not g:continue
        experts[name]={"n":len(g),"equal_mae":float(np.mean([abs(r["equal"]-r["y"]) for r in g])),"online_mae":float(np.mean([abs(r["online"]-r["y"]) for r in g])),"average_weights":{k:float(np.mean([r["weight_"+k] for r in g])) for k in EXPERTS},"last_weights":{k:g[-1]["weight_"+k] for k in EXPERTS},"expert_mae":{k:float(np.mean([abs(r["pred_"+k]-r["y"]) for r in g])) for k in EXPERTS}}
        if name in cal:
            d=[r for r in p if r["structure"]==name]
            def pinball(q,tag):
                return float(np.mean([max(q*(r["y"]-r[tag]),(q-1)*(r["y"]-r[tag])) for r in d]))
            tail=[r for r in d if r["y"]<r["dist_q10"]]
            cal[name].update({"q10_pinball":pinball(.1,"dist_q10"),"q90_pinball":pinball(.9,"dist_q90"),"mean_es10":float(np.mean([r["dist_es10"] for r in d])),"breach_n":len(tail),"breach_actual_mean":float(np.mean([r["y"] for r in tail])) if tail else None})
    return {"modes":ret,"opportunities":len(o),"all_models_ready_opportunities":sum(r["all_models_ready"] for r in o),"candidate_predictions":len(pr),"rejections":dict(Counter(r["reason"] for r in pr)),"distribution_calibration":cal,"expert_competition":experts,"dsr_cross_trial_std":sd}
def run(root):
    out=root/"backtest_v20";out.mkdir(parents=True,exist_ok=True)
    rows,audit,hashes,tally=load_candidates(root);pred,sel,opp,folds=compete(rows)
    for n,x in (("candidate_audit",audit),("predictions",pred),("selections",sel),("opportunities",opp)):save_rows(out/(n+".csv"),x)
    r={"version":"2.0","utc":datetime.now(timezone.utc).isoformat(),"input_hashes":hashes,"source_tally":tally,"candidates":len(rows),"candidate_audit":dict(Counter(x["status"] for x in audit)),"prediction_count":len(pred),"opportunity_count":len(opp),"folds":folds,"rules":{"experts":EXPERTS,"modes":MODES,"readiness":"enable each structure only after prior annual minimum 30 entries/15 dates; all three ready from 2023; earlier partial universe reported separately","feedback":"all observed shadow trades; group by event/structure; last exit strictly before next event; bounded loss, eta .5","risk":"entry debit-conditional unit return, not max loss","gate":"SSVI >=2pp or eligible V17 debit, min20 residual dates/30 rows, effective>=15, LCB>0, win>=.55, ES10>=-.75","dsr":"calendar month sum of unit-debit opportunity scores incl zero months, not account returns; across six variants, sensitivity 64/512 prior trials not known exact"}}
    for k,lo,hi in (("backcast","2016-01-01","2019-12-31"),("development","2020-01-01","2022-12-31"),("holdout","2023-01-01","2025-12-31"),("walk_forward","2019-01-01","2025-12-31")):r[k]=summarize(pred,sel,opp,lo,hi)
    r["annual"]={str(y):summarize(pred,sel,opp,f"{y}-01-01",f"{y}-12-31") for y in range(2019,2026)}
    atomic_json(out/"report.json",r);return r
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");a=p.parse_args()
    with (a.state/"v12.lock").open("a") as l:
        fcntl.flock(l,fcntl.LOCK_EX|fcntl.LOCK_NB);r=run(a.state);print("V20_REPORT_COMPLETE",r["candidates"],r["prediction_count"],r["opportunity_count"])
