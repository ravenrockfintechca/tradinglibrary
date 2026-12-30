"""Offline VRP, event IV crush, Greek attribution and post-release surprise replay."""
import argparse,json,fcntl
from pathlib import Path
from datetime import datetime,timezone
from collections import Counter
import numpy as np
import pandas as pd
from scipy.special import ndtr
from scipy.integrate import trapezoid
from backtest_v12 import atomic_json,save_rows,quote_valid
from backtest_v13 import calendar,rates,prior_rate,pair_quotes,FEE
from backtest_v14 import inputs,load,fit_surface,ssvi,cdf,MAX_IV_RMSE
from backtest_v15 import garch_fit,tail_fit,evt_sample
from macro_surprise_v16 import build,HOLDOUT
# Predeclared decision rules. No optimization from results.
VRP_RATIO=1.25;SURPRISE_Z=1.;WINDOW=1250;MIN_EVENT=20

def bs(s,k,t,r,v,side):
    if min(s,k,t,v)<=0:raise ValueError("BS inputs")
    d1=(np.log(s/k)+(r+v*v/2)*t)/(v*np.sqrt(t));d2=d1-v*np.sqrt(t)
    call=s*ndtr(d1)-k*np.exp(-r*t)*ndtr(d2)
    return call if side=="call" else call-s+k*np.exp(-r*t)
def qlog(theta,eta,rho):
    # Model-implied truncated log contract integral; not an observed variance swap.
    k=np.linspace(-2,2,8001);w=ssvi(k,theta,eta,rho);d1=-k/np.sqrt(w)+np.sqrt(w)/2;d2=d1-np.sqrt(w)
    K=np.exp(k);call=ndtr(d1)-K*ndtr(d2);put=K*ndtr(-d2)-ndtr(-d1)
    y=2*np.where(k<0,put,call)/K
    return float(trapezoid(y,k)),float(trapezoid(y[(k>=-1)&(k<=1)],k[(k>=-1)&(k<=1)]))
def physical_var(train,event_idx,horizon,step):
    g=garch_fit(train);z=g["residuals"];z=(z-z.mean())/z.std()
    ev=z[np.asarray(event_idx,dtype=int)]
    if len(ev)<MIN_EVENT:raise ValueError("event history")
    evt=evt_sample(tail_fit(z),np.random.default_rng(160),32768)
    mult=float(np.mean(evt**2));jump=len(ev)/(len(ev)+20)*float(np.mean(ev**2))+20/(len(ev)+20)*mult
    result=[]
    for base,j in [(1.,1.),(mult,mult),(mult,jump)]:
        h=g["next"];total=0.
        for i in range(horizon):
            ez=j if i==step else base
            total+=h*ez/10000;h=g["omega"]+(g["beta"]+g["alpha"]*ez)*h
        result.append(total)
    return result
def contract(g,side,k):
    x=g[g.type.eq(side)&g.strike.eq(float(k))]
    if len(x)!=1:return None
    r=next(x.itertuples())
    return r.contract_id if quote_valid(r) else None
def cashflow(positions,chain,opening):
    if chain is None:return None
    by={r.contract_id:r for r in chain.itertuples()};val=0.
    for cid,sign in positions:
        r=by.get(cid)
        if r is None or not quote_valid(r,"entry" if opening else "exit"):return None
        buy=(opening and sign>0) or (not opening and sign<0)
        if buy and r.ask_size<=0:return None
        val+=(-1 if buy else 1)*100*(r.ask if buy else r.bid)-FEE
    return float(val)
def attribution(legs,entry,exit,s0,s1,t0,t1,r0,r1):
    if min(t0,t1)<=0:return None
    out={k:0. for k in ("delta","gamma","vega","theta","rho","nonlinear_model_residual","market_model_residual","execution_drag","net_pnl","mid_pnl","exact_spot","exact_iv","exact_time","exact_rate")}
    iv=[]
    for a,b,sign in legs:
        v0=float(a.implied_volatility);v1=float(b.implied_volatility);k=float(a.strike);side=a.type
        if not np.isfinite([v0,v1]).all() or not 0<v0<5 or not 0<v1<5:return None
        d1=(np.log(s0/k)+(r0+v0*v0/2)*t0)/(v0*np.sqrt(t0));d2=d1-v0*np.sqrt(t0);pdf=np.exp(-d1*d1/2)/np.sqrt(2*np.pi)
        delta=ndtr(d1)-(side=="put");gamma=pdf/(s0*v0*np.sqrt(t0));vega=s0*pdf*np.sqrt(t0)
        rho=k*t0*np.exp(-r0*t0)*(ndtr(d2) if side=="call" else -ndtr(-d2))
        # dV/dT (remaining maturity); standard calendar theta is negative of this.
        dt=s0*pdf*v0/(2*np.sqrt(t0))+r0*k*np.exp(-r0*t0)*(ndtr(d2) if side=="call" else -ndtr(-d2))
        mult=sign*100;ds=s1-s0
        first={"delta":delta*ds,"gamma":.5*gamma*ds**2,"vega":vega*(v1-v0),"theta":dt*(t1-t0),"rho":rho*(r1-r0)}
        vals=[bs(s0,k,t0,r0,v0,side),bs(s1,k,t0,r0,v0,side),bs(s1,k,t0,r0,v1,side),bs(s1,k,t1,r0,v1,side),bs(s1,k,t1,r1,v1,side)]
        model=vals[-1]-vals[0];mid=(b.bid+b.ask-a.bid-a.ask)/2
        market=mult*mid
        net=100*((b.bid-a.ask) if sign>0 else (a.bid-b.ask))-2*FEE
        for name,v in first.items():out[name]+=mult*v
        for name,v in zip(("exact_spot","exact_iv","exact_time","exact_rate"),np.diff(vals)):out[name]+=mult*v
        out["nonlinear_model_residual"]+=mult*(model-sum(first.values()))
        out["market_model_residual"]+=mult*(mid-model)
        out["execution_drag"]+=net-market;out["net_pnl"]+=net;out["mid_pnl"]+=market
        iv.append((v0,v1))
    out["iv_entry"]=float(np.mean([v[0] for v in iv]));out["iv_exit"]=float(np.mean([v[1] for v in iv]));out["iv_change"]=out["iv_exit"]-out["iv_entry"]
    return out
def summary(rows):
    if not rows:return {"trades":0}
    p=np.array([x["pnl"] for x in rows]);risk=np.array([x["risk"] for x in rows])
    groups={}
    for r in rows:groups.setdefault(r["event"],[]).append(r["pnl"])
    sums=np.array([sum(x) for x in groups.values()]);counts=np.array([len(x) for x in groups.values()])
    ix=np.random.default_rng(160).integers(len(sums),size=(10000,len(sums)));boot=sums[ix].sum(1)/counts[ix].sum(1)
    ci=list(map(float,np.quantile(boot,[.025,.975])))
    return {"trades":len(rows),"clusters":len(groups),"pnl":float(p.sum()),"risk_sum":float(risk.sum()),"risk_weighted_return":float(p.sum()/risk.sum()),"win_rate":float(np.mean(p>0)),"mean_pnl_ci95":ci,"qualifies":bool(len(groups)>=20 and ci[0]>0)}
def pre_replay(files,spot,cal,rs,feat,ticker):
    ret=np.log(spot).diff().dropna();families=cal.groupby("date").family.agg(lambda x:tuple(sorted(set(x))))
    rows=[];audit=[];features=[];greek=[]
    for year,ff in feat.groupby(feat.signal.dt.year):
        days=set(ff.signal)|set(ff.entry)|set(ff.event);groups=load(files,days,ticker)
        for f in ff.itertuples():
            rec={"ticker":ticker,"event":str(f.event.date()),"family":f.family,"signal":str(f.signal.date()),"entry":str(f.entry.date()),"exit":str(f.event.date()),"expiry":str(f.expiry.date())}
            def reject(reason,**kw):audit.append({**rec,"status":reason,**kw})
            g=groups.get(f.signal);aa=groups.get(f.entry);bb=groups.get(f.event)
            if g is None or aa is None:reject("MISSING_CHAIN");continue
            r=prior_rate(rs,f.signal)
            if r is None:reject("RATE");continue
            slices=[x for exp,h in g.groupby("expiry") if exp>f.signal and (x:=pair_quotes(h,float(spot.loc[f.signal]),r,f.signal)) is not None]
            fit=fit_surface(slices)
            ix=[i for i,s in enumerate(slices) if s["expiry"]==f.expiry]
            if fit is None or fit["iv_rmse"]>MAX_IV_RMSE or len(ix)!=1:reject("SURFACE");continue
            idx=ix[0];s=slices[idx];theta=fit["theta"][idx];eta=fit["eta"];rho=fit["rho"]
            q,q1=qlog(theta,eta,rho)
            train=ret.loc[:f.signal].tail(WINDOW);future=spot.index[(spot.index>f.signal)&(spot.index<=f.expiry)]
            if f.event not in future or f.expiry not in spot.index:reject("HORIZON");continue
            try:p=physical_var(train.to_numpy(),[i for i,d in enumerate(train.index) if families.get(d,())==(f.family,)],len(future),list(future).index(f.event))
            except ValueError:reject("PHYSICAL_GATE");continue
            # Q integral and P daily squared returns use matched signal->expiry horizon.
            # Entry/exit strategy is signal+1 through event close, not variance swap return.
            long_gate=min(p)>VRP_RATIO*q;short_gate=q>VRP_RATIO*max(p)
            obs=float(np.sum(ret.loc[future]**2))
            features.append({**rec,"q_log_contract":q,"q_inner":q1,"p_min":min(p),"p_max":max(p),"vrp_q_minus_p":q-p[-1],"realized_daily_sum":obs,"long_gate":bool(long_gate),"short_gate":bool(short_gate)})
            exp=g[g.expiry.eq(f.expiry)];put=float(f.put_strike);call=float(f.call_strike)
            putid=contract(exp,"put",put);callid=contract(exp,"call",call)
            if putid is None or callid is None:reject("NO_STRANGLE");continue
            plans=[("LONG_STRANGLE",[(putid,1),(callid,1)],0.,long_gate)]
            k=s["k"];prob=cdf(np.log(k/s["F"]),theta,eta,rho)
            if prob[0]<=.10 and prob[-1]>=.90:
                lp=float(k[np.searchsorted(prob,.10)]);hc=float(k[np.searchsorted(prob,.90)])
                if lp<put<call<hc:
                    lpid=contract(exp,"put",lp);hcid=contract(exp,"call",hc)
                    if lpid and hcid:plans.append(("IRON_CONDOR",[(lpid,1),(putid,-1),(callid,-1),(hcid,1)],100*max(put-lp,hc-call),short_gate))
            if short_gate and len(plans)==1:reject("SHORT_GATE_WINGS_MISSING")
            for name,legs,width,selected in plans:
                base={**rec,"structure":name,"selected":bool(selected)}
                a=cashflow(legs,aa,True)
                if a is None or (name=="LONG_STRANGLE" and a>=0) or (name=="IRON_CONDOR" and not 0<a<width):reject("INVALID_ENTRY",structure=name,selected=bool(selected));continue
                risk=-a if name=="LONG_STRANGLE" else width-a
                b=cashflow(legs,bb,False)
                if b is None:reject("UNRESOLVED_EXIT",structure=name,selected=bool(selected),risk=risk);continue
                rows.append({**base,"risk":risk,"pnl":a+b,"q":q,"p":p[-1]})
                e0={r.contract_id:r for r in aa.itertuples()};e1={r.contract_id:r for r in bb.itertuples()}
                r0=prior_rate(rs,f.entry);r1=prior_rate(rs,f.event)
                if r0 is not None and r1 is not None:
                    at=attribution([(e0[c],e1[c],sign) for c,sign in legs],a,b,float(spot.loc[f.entry]),float(spot.loc[f.event]),(f.expiry-f.entry).days/365,(f.expiry-f.event).days/365,r0,r1)
                    if at:greek.append({**base,**at})
                reject("COMPLETED",structure=name,selected=bool(selected))
        print(ticker,year,"VRP",len(features),"trades",len(rows),flush=True)
    return rows,features,greek,audit

def macro_replay(files,spot,cal,macro,ticker):
    rows=[];audit=[]
    unique=cal.groupby("date").family.nunique()
    # all standardized macro rows; official policy window or BLS actual match
    for year,ff in macro.groupby(macro.date.dt.year):
        if year<2020:continue
        todo=[]
        for f in ff.itertuples():
            if f.date not in spot.index or unique.get(f.date,0)!=1 or not np.isfinite(f.z) or abs(f.z)<SURPRISE_Z:continue
            if f.actual_check not in ("BLS_ACTUAL_MATCH","OFFICIAL_HIGH_FREQUENCY"):continue
            after=spot.index[spot.index>f.date]
            if len(after)<2:continue
            todo.append((f,after[0],after[1]))
        days={d for f,e,x in todo for d in (f.date,e,x)};groups=load(files,days,ticker)
        for f,entry,exit in todo:
            base={"ticker":ticker,"event":str(f.date.date()),"signal":str(f.date.date()),"family":f.family,"entry":str(entry.date()),"exit":str(exit.date()),"z":float(f.z),"source":f.source}
            def reject(s,**kw):audit.append({**base,"status":s,**kw})
            # Positive inflation/jobs/rate surprise => fixed bearish USD-equity hypothesis.
            # Direction for ECB also a hypothesis, not structural identification.
            side="put" if f.z>0 else "call";g=groups.get(f.date)
            if g is None:reject("NO_CHAIN");continue
            valid=g[(g.expiry>exit)&(g.expiry<=f.date+pd.Timedelta(days=14))&g.type.eq(side)]
            if valid.empty:reject("NO_EXPIRY");continue
            # Nearest listed expiry and fixed ATM + 1% OTM wing, no optimization.
            v=valid[valid.expiry.eq(valid.expiry.min())];ks=np.sort(v.strike.unique());s=float(spot.loc[f.date])
            a=float(ks[np.argmin(abs(ks-s))]);target=s*(.99 if side=="put" else 1.01)
            k=ks[ks<a] if side=="put" else ks[ks>a]
            if not len(k):reject("NO_WING");continue
            b=float(k[np.argmin(abs(k-target))]);c1=contract(v,side,a);c2=contract(v,side,b)
            if not c1 or not c2:reject("SIGNAL_QUOTE");continue
            legs=[(c1,1),(c2,-1)]
            e=cashflow(legs,groups.get(entry),True)
            if e is None or not 0<-e<100*abs(a-b):reject("INVALID_ENTRY");continue
            x=cashflow(legs,groups.get(exit),False)
            if x is None:reject("UNRESOLVED_EXIT",risk=-e);continue
            rows.append({**base,"structure":"SURPRISE_DEBIT","risk":-e,"pnl":e+x});reject("COMPLETED")
        print(ticker,year,"macro",len(rows),flush=True)
    return rows,audit

def run(root,ext,raw):
    out=root/"backtest_v16";out.mkdir(parents=True,exist_ok=True)
    cal,_=calendar(ext,root/"raw");rs=rates(ext/"rates.csv");macro,ma=build(root,ext,raw);macro.to_csv(out/"macro_surprise.csv",index=False);save_rows(out/"macro_reject.csv",ma)
    result={"version":"1.6","utc":datetime.now(timezone.utc).isoformat(),"holdout":HOLDOUT,"rules":{"vrp_ratio":VRP_RATIO,"surprise_z":SURPRISE_Z},"assets":{},
            "macro_coverage":[{"family":a,"check":b,"rows":int(n)} for (a,b),n in macro.groupby(["family","actual_check"]).size().items()],
            "limitations":["retrospective calendar and consensus snapshot not point-in-time certified; BLS actual check not forecast vintage","Q is SSVI model log contract truncated +/-2 log-moneyness, not observed variance swap; P is daily sampled RV expectation; American ETF exercise and dividends not modeled","quote snapshot execution proxy; condor assignment/legging/fees beyond stated commissions not modeled","same dates correlated; prior versions saw 2023-25, not prospectively untouched"]}
    rr=[];ff=[];gg=[];aa=[];mm=[];maud=[]
    for t in ("SPY","QQQ","IWM"):
        files,spot,meta=inputs(root,t,False);feat=pd.read_csv(root/"backtest_v14"/(t+"_features.csv"),parse_dates=["event","signal","entry","expiry"])
        r,f,g,a=pre_replay(files,spot,cal,rs,feat,t);m,au=macro_replay(files,spot,cal,macro,t)
        for n,x in [("vrp_trades",r),("vrp_features",f),("greeks",g),("vrp_audit",a),("surprise_trades",m),("surprise_audit",au)]:save_rows(out/(t+"_"+n+".csv"),x)
        rr+=r;ff+=f;gg+=g;aa+=a;mm+=m;maud+=au
        result["assets"][t]={"archive_rows":sum(x["rows"] for x in meta if "options_" in x["name"])}
    def sub(r,f,g,a,m,au):
        selected=[x for x in r if x["selected"]];miss=[x for x in a if x["status"]=="UNRESOLVED_EXIT" and x.get("selected")]
        gl=[x for x in g if x["structure"]=="LONG_STRANGLE"]
        nums=["delta","gamma","vega","theta","rho","nonlinear_model_residual","market_model_residual","execution_drag","net_pnl","exact_spot","exact_iv","exact_time","exact_rate"]
        return {"vrp_features":len(f),"long_gates":sum(x["long_gate"] for x in f),"short_gates":sum(x["short_gate"] for x in f),
                "vrp_mean":float(np.mean([x["vrp_q_minus_p"] for x in f])) if f else None,
                "vrp_long_baseline":summary([x for x in r if x["structure"]=="LONG_STRANGLE"]),"vrp_condor_baseline":summary([x for x in r if x["structure"]=="IRON_CONDOR"]),
                "vrp_selected":summary(selected),"vrp_selected_missing":len(miss),"vrp_selected_stress":summary(selected+[{**x,"pnl":-x["risk"]} for x in miss]),
                "iv_crush":{"n":len(gl),"iv_change_mean":float(np.mean([x["iv_change"] for x in gl])) if gl else None,"fraction_iv_down":float(np.mean([x["iv_change"]<0 for x in gl])) if gl else None,
                 "pnl_attribution":{k:float(sum(x[k] for x in gl)) for k in nums}},
                "surprise":summary(m),"surprise_missing":sum(x["status"]=="UNRESOLVED_EXIT" for x in au),"surprise_stress":summary(m+[{**x,"pnl":-x["risk"]} for x in au if x["status"]=="UNRESOLVED_EXIT"]),
                "surprise_by_family":{k:summary([x for x in m if x["family"]==k]) for k in sorted(set(x["family"] for x in m))},
                "vrp_audit":dict(Counter(x["status"] for x in a)),"surprise_audit":dict(Counter(x["status"] for x in au))}
    for n,flag in [("development",False),("holdout",True)]:
        def filt(xs,t=None):return [x for x in xs if (x["signal"]>=HOLDOUT)==flag and (t is None or x["ticker"]==t)]
        result[n]=sub(*(filt(x) for x in [rr,ff,gg,aa,mm,maud]))
        for t in result["assets"]:result["assets"][t][n]=sub(*(filt(x,t) for x in [rr,ff,gg,aa,mm,maud]))
    atomic_json(out/"report.json",result);return result

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");p.add_argument("--extended",type=Path);p.add_argument("--macro",type=Path);a=p.parse_args()
    with (a.state/"v12.lock").open("a") as l:
        fcntl.flock(l,fcntl.LOCK_EX|fcntl.LOCK_NB)
        print(json.dumps(run(a.state,a.extended or a.state/"raw/v13",a.macro or a.state/"raw/v16_staged"),indent=2,allow_nan=False))
