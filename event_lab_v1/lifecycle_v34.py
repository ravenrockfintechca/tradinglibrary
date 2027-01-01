"""Bounded reproducible walk-forward research; paper rehearsal, never live submission."""
import itertools,math,json,datetime as dt,fcntl
from pathlib import Path
import numpy as np
from strategy_ide_v33 import spec,prices,canonical,digest,number,record,HEX
from data_gate_v331 import accepted,current_data
from shadow_v27 import atomic
PROTOCOL="V34-wf-v1"
DEFAULT_GRID={"fast":[10,20,40],"slow":[80,100,160]}
YEARS=(2019,2020,2021,2022)
GAP=5
LIMIT=24
def candidates(s,grid):
    s,p=spec(s)
    if not isinstance(grid,dict) or not grid or not set(grid)<=p.params or len(grid)>5:raise ValueError("grid must use declared strategy parameter names")
    keys=sorted(grid);values=[]
    for k in keys:
        a=grid[k]
        if not isinstance(a,list) or not 1<=len(a)<=8:raise ValueError("1..8 values per parameter")
        values.append(sorted(set(number(v) for v in a)))
    if math.prod(map(len,values))>LIMIT:raise ValueError("maximum 24 unique grid combinations")
    return [{**s,"params":{**s["params"],**dict(zip(keys,v))}} for v in itertools.product(*values)]
def metrics(r,b,turns):
    eq=np.cumprod(1+r);path=np.r_[1.,eq];std=r.std(ddof=1)
    return {"total_return":float(eq[-1]-1),"benchmark_return":float(np.prod(1+b)-1),"sharpe":float(r.mean()/std*np.sqrt(252)) if std>1e-12 else None,"max_drawdown":float((path/np.maximum.accumulate(path)-1).min()),"position_changes":int(turns),"bars":len(r)}
def interval(v,signals,ix,cost):
    if len(ix)<2 or ix[0]<253 or np.any(np.diff(ix)!=1):raise ValueError("inadequate contiguous price coverage")
    # Signals refer to prior close and are filled at current close; flat at start and end.
    pos=signals[ix].copy();pos[-1]=0
    prev=np.r_[0,pos[:-1]]
    b=v[ix]/v[ix-1]-1;b[0]=0.
    switches=pos!=prev
    r=(1+prev*b)*(1-cost*switches)-1
    return r,b,metrics(r,b,switches.sum())
def bounds(dates,lo,hi):
    return np.flatnonzero((dates>=lo)&(dates<=hi))
def lcb(x,seed=3401):
    # Fixed circular block bootstrap; descriptive only, not independent certification.
    n=len(x);rng=np.random.default_rng(seed);block=20
    starts=rng.integers(0,n,size=(2000,math.ceil(n/block)))
    indices=(starts[:,:,None]+np.arange(block))%n
    return float(np.quantile(x[indices.reshape(2000,-1)[:,:n]].mean(axis=1),.05))
def research(state,raw,grid):
    s,_=spec(raw);cs=candidates(s,grid)
    x,pin,basis=prices(state,s["ticker"]);v=x.adjusted_close.to_numpy(float);dates=x.date.dt.strftime("%Y-%m-%d").to_numpy()
    start=bounds(dates,"2016-01-01","2025-12-31")
    if len(start)<1800 or start[0]<253:raise ValueError("archive coverage insufficient")
    # Build causal positions once per candidate. No selection by later observations.
    signals=[]
    for c in cs:
        _,p=spec(c);a=np.zeros(len(v),dtype=np.int8)
        for i in start:a[i]=p.run(v[:i],c["params"])
        signals.append(a)
    cost=s["cost_bps"]/10000
    def fold(lo,hi):
        test=bounds(dates,lo,hi)
        train=bounds(dates,"2016-01-01",dates[test[0]-GAP-1])
        if len(train)<500 or len(test)<100:raise ValueError("fold coverage")
        scored=[]
        for j,a in enumerate(signals):
            _,_,m=interval(v,a,train,cost);score=m["sharpe"]
            # require activity, deterministic tie by canonical candidate order
            if score is not None and m["position_changes"]>=4:scored.append((score,-j,j,m))
        if not scored:raise ValueError("no active candidate on training window")
        _,_,j,m=max(scored,key=lambda z:(z[0],z[1]))
        r,b,t=interval(v,signals[j],test,cost)
        detail={"train_start":dates[train[0]],"train_end":dates[train[-1]],"test_start":dates[test[0]],"test_end":dates[test[-1]],"gap_bars":GAP,"params":cs[j]["params"],"candidate_count":len(cs),"eligible_count":len(scored),"training":m,"test":t}
        return detail,r,b
    folds=[];rs=[];bs=[]
    for y in YEARS:
        f,r,b=fold(f"{y}-01-01",f"{y}-12-31");folds.append(f);rs.append(r);bs.append(b)
    hist,r,b=fold("2023-01-01","2025-12-31")
    # Test-selected return cannot choose model; final parameters come solely from pre-2023 training.
    stresses=[]
    # Model selected from same pre-test data, vary costs on fixed path without retuning.
    j=next(i for i,c in enumerate(cs) if c["params"]==hist["params"])
    ix=bounds(dates,"2023-01-01","2025-12-31")
    for extra in (5,15):
        _,_,m=interval(v,signals[j],ix,cost+extra/10000);stresses.append({"extra_bps":extra,"metrics":m})
    walk=metrics(np.concatenate(rs),np.concatenate(bs),sum(f["test"]["position_changes"] for f in folds))
    cash=lcb(r);excess=lcb(r-b)
    checks={"positive_cash_lcb":cash>0,"positive_benchmark_excess_lcb":excess>0,"minimum_20_position_changes":hist["test"]["position_changes"]>=20,"positive_stress_return":all(z["metrics"]["total_return"]>0 for z in stresses),"walk_forward_positive":walk["total_return"]>0}
    return {"protocol":PROTOCOL,"status":"HISTORICAL_RESEARCH_ONLY","strategy":s,"strategy_id":digest(canonical(s)),"ticker":s["ticker"],"data":pin,"price_basis":basis,"grid":grid,"candidate_count":len(cs),"walk_forward":walk,"folds":folds,"historical_test":hist,"stress":stresses,"qualification":{"status":"NOT_CERTIFIED","historical_screen":"PASS" if all(checks.values()) else "FAIL","gates":checks,"cash_mean_daily_lcb":cash,"benchmark_excess_mean_daily_lcb":excess,"bootstrap":"2000 circular 20-session blocks, 5th percentile, descriptive unadjusted","prospective":"NOT_AVAILABLE","multiple_testing":"UNKNOWN_PRIOR_RESEARCH_TRIALS; NO_DSR_OR_PBO_CLAIM"},"scope":"Historical close simulation only; known test period; no independent prospective alpha or execution evidence. IWM raw price basis excludes dividends."}
def run(state,s,grid):
    return record(state,research(state,s,grid))
def load_run(state,rid):
    if not isinstance(rid,str) or not HEX.fullmatch(rid):raise ValueError("invalid run id")
    p=state/"strategy-ide-v33/runs"/(rid+".json")
    if p.is_symlink() or p.stat().st_size>1_000_000:raise ValueError("invalid run evidence")
    b=p.read_bytes()
    if digest(b)!=rid:raise ValueError("run hash mismatch")
    r=json.loads(b)
    if r.get("protocol")!=PROTOCOL:raise ValueError("lifecycle evidence required")
    return r
def paper_rehearsal(state,rid,profile,account,confirmed,code):
    """Owner-authorized read-only fresh IBKR probe + immutable research rehearsal receipt."""
    r=load_run(state,rid)
    def read(p):return json.loads(p.read_text())
    ds=current_data(state,read(state/"data-sync-v311.json"),code)
    if not accepted(ds,read(state/"accept-data-v311.json"),code):raise ValueError("current 64-strategy data acceptance required")
    from broker_v32 import paper_probe
    p=paper_probe(profile,account,confirmed)
    receipt={"protocol":PROTOCOL,"run_id":rid,"code_release":code,"data_fingerprint":ds["fingerprint"],"probe":p,"strategy_id":r["strategy_id"],"qualification":r["qualification"]["status"],"status":"PAPER_READ_ONLY_REHEARSAL" if p["status"]=="PAPER_ACCOUNT_MATCH_READ_ONLY" and p.get("positions_read") is True else "PAPER_BLOCKED","orders_sent":0,"execution":"OWNER_MANUAL_PAPER_ONLY; NO_ORDER_API","at":dt.datetime.now(dt.timezone.utc).isoformat()}
    root=state/"strategy-ide-v33/paper-rehearsals";root.mkdir(parents=True,exist_ok=True)
    receipt_id=digest(canonical(receipt));atomic(root/(receipt_id+".json"),receipt)
    return {**receipt,"receipt_id":receipt_id}
