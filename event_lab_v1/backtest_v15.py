"""Fixed-rule physical distribution + SSVI option research; no orders."""
import argparse, json, fcntl, hashlib
from pathlib import Path
from datetime import timezone,datetime
from collections import Counter
import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.signal import lfilter
from scipy.stats import genpareto
from backtest_v12 import atomic_json,save_rows,quote_valid
from backtest_v13 import calendar,FEE
from backtest_v14 import inputs,load
# Locked before first V15 replay; no optimization on outcome.
HOLDOUT="2023-01-01";WINDOW=1250;N=16384;TAIL=.10;MIN_TAIL=40;MIN_EVENT=20
EDGE=.10;MODELS=("GARCH_NORMAL","GARCH_EMPIRICAL","GARCH_EVT","GARCH_EVT_EVENT")
STRUCTURES=("STRANGLE","STRADDLE","CALL_DEBIT","PUT_DEBIT")

def garch_fit(x):
    # Input decimal log returns, optimization in percentage units.
    x=np.asarray(x,float)*100
    if len(x)<750 or not np.isfinite(x).all():raise ValueError("training history")
    v=max(float(np.var(x)),1e-6)
    def params(p):
        omega=np.exp(p[0]);a=p[1];b=(.995-a)*p[2];return omega,a,b
    def state(p):
        o,a,b=params(p)
        h=lfilter([1.],[1.,-b],np.r_[o,o+a*x[:-1]**2],zi=[v-o])[0]
        return np.maximum(h,1e-10)
    def loss(p):
        h=state(p);return .5*np.mean(np.log(h)+x*x/h)
    opt=minimize(loss,[np.log(v*.03),.07,.90],method="L-BFGS-B",
                 bounds=[(-10,5),(.001,.40),(.01,.999)],options={"maxiter":150})
    if not opt.success:raise ValueError("garch optimizer")
    o,a,b=params(opt.x);h=state(opt.x);z=x/np.sqrt(h)
    return {"omega":o,"alpha":a,"beta":b,"next":o+a*x[-1]**2+b*h[-1],"residuals":z}

def tail_fit(z):
    z=np.asarray(z,float);lo,hi=np.quantile(z,[TAIL,1-TAIL])
    left=lo-z[z<lo];right=z[z>hi]-hi
    if min(len(left),len(right))<MIN_TAIL:raise ValueError("insufficient EVT tails")
    # Bounded shape (<.5 finite variance); cap simulated innovations at 10 sigma
    # for finite exponential moments; this is a tempered tail stress distribution.
    def fit(x):
        def nll(p):
            a=genpareto.logpdf(x,p[0],loc=0,scale=np.exp(p[1]))
            return -np.sum(a) if np.isfinite(a).all() else 1e30
        res=minimize(nll,[.05,np.log(max(x.mean(),.01))],method="L-BFGS-B",bounds=[(-.0,.45),(-6,3)])
        if not res.success:raise ValueError("EVT optimizer")
        return float(res.x[0]),float(np.exp(res.x[1]))
    return lo,hi,z[(z>=lo)&(z<=hi)],fit(left),fit(right)

def evt_sample(t,rng,n):
    lo,hi,mid,l,r=t;u=rng.random(n);out=rng.choice(mid,n)
    m=u<TAIL;out[m]=lo-genpareto.ppf(np.clip(u[m]/TAIL,0,1-1e-9),l[0],scale=l[1])
    m=u>1-TAIL;out[m]=hi+genpareto.ppf(np.clip((u[m]-1+TAIL)/TAIL,0,1-1e-9),r[0],scale=r[1])
    return np.clip(out,-10,10)

def forecast(train,event_indices,horizon,event_step,seed):
    fit=garch_fit(train);z=fit["residuals"];z=(z-z.mean())/z.std()
    t=tail_fit(z);events=z[np.asarray(event_indices,dtype=int)]
    if len(events)<MIN_EVENT:raise ValueError("event sample too small")
    # Event-specific empirical residual mixture; 20 pseudo observations shrink to unconditional.
    weight=len(events)/(len(events)+20);paths={}
    for name in MODELS:
        rng=np.random.default_rng(seed);h=np.full(N,fit["next"]);total=np.zeros(N)
        for i in range(horizon):
            if name=="GARCH_NORMAL":e=rng.normal(size=N)
            elif name=="GARCH_EMPIRICAL":e=rng.choice(z,N)
            else:e=evt_sample(t,rng,N)
            if name=="GARCH_EVT_EVENT" and i==event_step:
                m=rng.random(N)<weight;e[m]=rng.choice(events,int(m.sum()))
            r=np.sqrt(h)*e;total+=r/100
            h=fit["omega"]+fit["alpha"]*r*r+fit["beta"]*h
        paths[name]=total
    return paths,{"alpha":fit["alpha"],"beta":fit["beta"],"evt_left_shape":t[3][0],"evt_right_shape":t[4][0],"event_n":len(events),"event_weight":weight}

def score(x,y):
    x=np.sort(x);n=len(x);crps=np.mean(abs(x-y))-np.dot(2*np.arange(n)-n+1,x)/n**2
    lo,hi=np.quantile(x,[.05,.95])
    return {"crps":float(crps),"pit":float(np.mean(x<=y)),"coverage90":bool(lo<=y<=hi),"brier_up":float((np.mean(x>0)-(y>0))**2)}

def payoff(legs,terminal):
    a=np.zeros_like(np.asarray(terminal),dtype=float)
    for _,side,k,qty in legs:
        a+=qty*np.maximum((terminal-k) if side=="call" else (k-terminal),0)
    return 100*a

def candidates(chain,feat,spot):
    c=chain[chain.expiry==pd.Timestamp(feat.expiry)]
    if c.empty:return {}
    lookup={(r.type,float(r.strike)):r for r in c.itertuples() if quote_valid(r)}
    def leg(s,k,q):
        r=lookup.get((s,float(k)));return (r.contract_id,s,float(k),q) if r else None
    p,ca=float(feat.put_strike),float(feat.call_strike)
    common=sorted(set(k for s,k in lookup if s=="call")&set(k for s,k in lookup if s=="put"))
    atm=min(common,key=lambda k:abs(k-spot)) if common else None
    out={"STRANGLE":[leg("put",p,1),leg("call",ca,1)]}
    if atm is not None:
        out["STRADDLE"]=[leg("put",atm,1),leg("call",atm,1)]
        if atm<ca:out["CALL_DEBIT"]=[leg("call",atm,1),leg("call",ca,-1)]
        if atm>p:out["PUT_DEBIT"]=[leg("put",atm,1),leg("put",p,-1)]
    return {k:v for k,v in out.items() if all(v)}

def price(legs,chain,entry):
    if chain is None:return None
    by={r.contract_id:r for r in chain.itertuples()}
    q=0.
    for cid,_,_,sign in legs:
        r=by.get(cid)
        if r is None or not quote_valid(r,"entry" if entry else "exit"):return None
        # buying to open ask, selling to open bid; reversed at close.
        if not entry and sign<0 and r.ask_size<=0:return None
        q+=sign*(r.ask if (entry and sign>0) or (not entry and sign<0) else r.bid)
    return float(q*100+(1 if entry else -1)*len(legs)*FEE)

def metrics(rows):
    if not rows:return {"trades":0}
    pnl=np.array([r["pnl"] for r in rows]);debit=np.array([r["debit"] for r in rows])
    # Cluster bootstrap by event date (cross-asset observations not independent).
    groups={}
    for r in rows:groups.setdefault(r["event"],[]).append(r["pnl"])
    g=np.array([sum(v) for v in groups.values()]);counts=np.array([len(v) for v in groups.values()])
    rng=np.random.default_rng(155);ix=rng.integers(len(g),size=(10000,len(g)))
    boot=g[ix].sum(1)/counts[ix].sum(1)
    return {"trades":len(rows),"event_clusters":len(g),"pnl_usd":float(pnl.sum()),"debit_usd":float(debit.sum()),
            "debit_weighted_return":float(pnl.sum()/debit.sum()),"mean_trade_return":float(np.mean(pnl/debit)),
            "win_rate":float(np.mean(pnl>0)),"mean_pnl_ci95":[float(x) for x in np.quantile(boot,[.025,.975])],
            "qualifies":bool(len(g)>=20 and np.quantile(boot,.025)>0)}

def replay(files,spot,cal,features,ticker):
    rows=[];scores=[];audit=[];terminal_rows=[];ret=np.log(spot).diff().dropna()
    families=cal.groupby("date").family.agg(lambda x:tuple(sorted(set(x))))
    for year,ff in features.groupby(features.signal.dt.year):
        days=set(ff.signal)|set(ff.entry)|set(ff.expiry)
        groups=load(files,days,ticker)
        for feat in ff.itertuples():
            rec={"ticker":ticker,"event":str(feat.event.date()),"signal":str(feat.signal.date()),"entry":str(feat.entry.date()),"expiry":str(feat.expiry.date()),"family":feat.family}
            def reject(reason,**kw):audit.append({**rec,"status":reason,**kw})
            if feat.expiry not in spot.index or feat.signal not in spot.index:reject("MISSING_SPOT");continue
            train=ret.loc[:feat.signal].tail(WINDOW)
            future=spot.index[(spot.index>feat.signal)&(spot.index<=feat.expiry)]
            if feat.event not in future or not len(future) or len(future)>12:reject("HORIZON");continue
            prior_event=[i for i,d in enumerate(train.index) if families.get(d,())==(feat.family,)]
            try:paths,par=forecast(train.to_numpy(),prior_event,len(future),list(future).index(feat.event),
                         int(hashlib.sha256((ticker+rec["signal"]).encode()).hexdigest()[:8],16))
            except ValueError as e:reject("FORECAST_GATE",reason=str(e));continue
            realized=float(np.log(spot.loc[feat.expiry]/spot.loc[feat.signal]))
            for model,x in paths.items():scores.append({**rec,"model":model,"realized_log_return":realized,**par,**score(x,realized)})
            gg=groups.get(feat.signal)
            if gg is None:reject("NO_SIGNAL");continue
            pp={k:float(spot.loc[feat.signal])*np.exp(x) for k,x in paths.items()}
            planned=[]
            for structure,legs in candidates(gg,feat,float(spot.loc[feat.signal])).items():
                signal_debit=price(legs,gg,True)
                if signal_debit is None or signal_debit<=0:continue
                width=100*abs(legs[0][2]-legs[1][2])
                if "DEBIT" in structure and signal_debit>=width:continue
                # Terminal intrinsic EV proxy; include exit commissions. No repricing at entry.
                ev={m:float(np.mean(payoff(legs,x))-signal_debit-len(legs)*FEE) for m,x in pp.items()}
                edge=min(ev.values())/signal_debit
                planned.append((structure,legs,signal_debit,ev,edge))
            if not planned:reject("NO_STRUCTURE");continue
            # Single fixed ensemble maximin policy; no result-aware reselection after failed fill.
            chosen=max(planned,key=lambda x:x[4]);selected=chosen[0] if chosen[4]>=EDGE else None
            for structure,legs,lim,ev,edge in planned:
                base={**rec,"structure":structure,"selected":structure==selected,"limit_debit":lim,"edge":edge,
                      **{m+"_ev":v for m,v in ev.items()},"contracts":"|".join(x[0] for x in legs)}
                debit=price(legs,groups.get(feat.entry),True)
                if debit is None or not 0<debit<=lim:
                    reject("ENTRY_LIMIT_UNFILLED",**base);continue
                terminal_value=float(payoff(legs,np.array([float(spot.loc[feat.expiry])]))[0])-len(legs)*FEE
                terminal_rows.append({**base,"debit":debit,"exit_value":terminal_value,"pnl":terminal_value-debit,"mode":"INTRINSIC_AT_OBSERVED_CLOSE_NOT_FILL"})
                exit_value=price(legs,groups.get(feat.expiry),False)
                if exit_value is None:
                    # Report conservative full debit loss separately for missing exit, not synthetic fill.
                    reject("UNRESOLVED_EXIT",**base,debit=debit);continue
                # A spread long/short close can require extra debit due to bid/ask. Preserve actual quote PnL.
                rows.append({**base,"debit":debit,"exit_value":exit_value,"pnl":exit_value-debit})
                reject("COMPLETED",structure=structure,selected=structure==selected)
        print(ticker,year,"forecast_scores",len(scores),"fills",len(rows),flush=True)
    return rows,scores,audit,terminal_rows

def report_scores(rows):
    z={}
    for m in MODELS:
        v=[x for x in rows if x["model"]==m]
        if v:z[m]={"n":len(v),"crps":float(np.mean([x["crps"] for x in v])),"coverage90":float(np.mean([x["coverage90"] for x in v])),"brier_up":float(np.mean([x["brier_up"] for x in v]))}
    return z

def run(root,extended):
    root=Path(root);out=root/"backtest_v15";out.mkdir(parents=True,exist_ok=True)
    cal,_=calendar(extended,root/"raw");allrows=[];allscores=[];allaudit=[];allterminal=[]
    result={"version":"1.5","utc":datetime.now(timezone.utc).isoformat(),"holdout":HOLDOUT,"rules":{"window":WINDOW,"paths":N,"tail_fraction":TAIL,"event_min":MIN_EVENT,"edge":EDGE},"assets":{},
            "limitations":["V14 frozen features; retrospective 2020-25; 2023-25 reused in earlier research, not prospective","event calendar ex-post dates, no archived scheduling timestamp","surface eligible sample only; quotes are snapshots, not actual fills; close at expiry, assignment and dividend risk not modeled","physical terminal intrinsic EV not exit value model; capped EVT tails, event residual mixture not identified causal jump","same dates across assets clustered; per-trade not portfolio returns","terminal proxy uses observed underlying close and intrinsic value, not actual option exit; ignores early assignment, settlement mechanics; selected missing-exit full debit stress not guaranteed bound"]}
    for ticker in ["SPY","QQQ","IWM"]:
        files,spot,meta=inputs(root,ticker,False)
        feat=pd.read_csv(root/"backtest_v14"/(ticker+"_features.csv"),parse_dates=["event","signal","entry","expiry"])
        rows,scores,audit,terminal=replay(files,spot,cal,feat,ticker)
        for n,x in [("trades",rows),("scores",scores),("audit",audit),("terminal_proxy",terminal)]:save_rows(out/(ticker+"_"+n+".csv"),x)
        allrows+=rows;allscores+=scores;allaudit+=audit;allterminal+=terminal
        result["assets"][ticker]={"archive_rows":sum(x["rows"] for x in meta if "options_" in x["name"]),"features":len(feat),
            "audit":dict(Counter(x["status"] for x in audit))}
    def split(rows,scores,audit,terminal):
        selected=[x for x in rows if x["selected"]]
        miss=[x for x in audit if x["status"]=="UNRESOLVED_EXIT" and x.get("selected")]
        pessimistic=selected+[{**x,"pnl":-x["debit"]} for x in miss]
        return {"forecast":report_scores(scores),"structures":{s:metrics([x for x in rows if x["structure"]==s]) for s in STRUCTURES},
                "selected":metrics(selected),"selected_missing_exit":len(miss),
                "all_missing_exit":sum(x["status"]=="UNRESOLVED_EXIT" for x in audit),
                "terminal_proxy":{s:metrics([x for x in terminal if x["structure"]==s]) for s in STRUCTURES},
                "terminal_selected_proxy":metrics([x for x in terminal if x["selected"]]),"selected_pessimistic":metrics(pessimistic),
                "selected_unfilled":sum(x["status"]=="ENTRY_LIMIT_UNFILLED" and bool(x.get("selected")) for x in audit)}
    for name,flag in [("development",False),("holdout",True)]:
        f=lambda x:(x["signal"]>=HOLDOUT)==flag
        result[name]=split(list(filter(f,allrows)),list(filter(f,allscores)),list(filter(f,allaudit)),list(filter(f,allterminal)))
        for ticker in result["assets"]:
            sub=lambda xs:[x for x in xs if f(x) and x["ticker"]==ticker]
            result["assets"][ticker][name]=split(sub(allrows),sub(allscores),sub(allaudit),sub(allterminal))
    atomic_json(out/"report.json",result);return result

def main():
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");p.add_argument("--extended",type=Path);a=p.parse_args()
    with (a.state/"v12.lock").open("a") as l:
        fcntl.flock(l,fcntl.LOCK_EX|fcntl.LOCK_NB)
        print(json.dumps(run(a.state,a.extended or a.state/"raw/v13"),indent=2,allow_nan=False))
if __name__=="__main__":main()
