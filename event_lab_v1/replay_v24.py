"""Verified historical EOD path replay, no download or live orders."""
import argparse, math, fcntl
from pathlib import Path
import pandas as pd
from scipy.special import ndtr
from backtest_v17 import extend_inputs
from backtest_v14 import load
from backtest_v13 import rates, prior_rate
from backtest_v12 import atomic_json,save_rows
from backtest_v11 import digest
from execution_v23 import alternatives,quote_pair

def greeks(a,b,s,d,r):
    if a is None or b is None or r is None:return {}
    def one(z):
        t=(z.expiry-d).days/365;v=float(z.implied_volatility)
        if t<=0 or not 0<v<5:return None
        x=(math.log(s/z.strike)+(r+v*v/2)*t)/(v*math.sqrt(t))
        pdf=math.exp(-x*x/2)/math.sqrt(2*math.pi)
        return (ndtr(x)-(z.type=="put"),pdf/(s*v*math.sqrt(t)),s*pdf*math.sqrt(t))
    u,w=one(a),one(b)
    if u is None or w is None:return {}
    delta,gamma,vega=(x-y for x,y in zip(u,w))
    return dict(delta_1pct=abs(delta)*s, gamma_1pct=abs(gamma)*.5*(s*.01)**2*100, vega_1pp=abs(vega))

def run(root,archive,ratefile):
    out=root/"backtest_v24";out.mkdir(parents=True,exist_ok=True)
    source=root/"backtest_v22/candidates.csv";data=pd.read_csv(source)
    base=data[data.variant.eq("BASE")&data.gate.eq(True)].copy()
    rs=rates(ratefile); rows=[];opp=[];meta={}
    for ticker in ("SPY","QQQ","IWM"):
        files,spot,m=extend_inputs(root,ticker,archive,False);meta[ticker]=m
        for yr in range(2016,2026):
            batch=base[base.ticker.eq(ticker)&base.event.str.startswith(str(yr))]
            if batch.empty:continue
            seq={r.event:spot.index[spot.index>=pd.Timestamp(r.event)][:8] for r in batch.itertuples()}
            days={d for ds in seq.values() for d in ds}
            chains=load(files,days,ticker)
            maps={d:{z.contract_id:z for z in g.itertuples()} for d,g in chains.items()}
            for r in batch.itertuples():
                ds=seq[r.event];d=pd.Timestamp(r.event)
                key="/".join((ticker,r.structure,r.event,r.family))
                rec=dict(key=key,ticker=ticker,structure=r.structure,event=r.event,family=r.family,baseline_exit=r.exit)
                opp.append(rec)
                if d not in chains:rec["status"]="NO_SIGNAL";continue
                pairs,_=alternatives(chains[d],r.contracts.split("|"),float(spot.loc[d]),r.structure)
                if "DEPTH" not in pairs:rec["status"]="NO_PAIR";continue
                ids=pairs["DEPTH"];a,b=[maps[d][i] for i in ids];exp=min(a.expiry,b.expiry)
                rec.update(status="PATH",contracts="|".join(ids),expiry=str(exp.date()))
                for i,t in enumerate(ds):
                    if t>=exp:break
                    a,b=[maps.get(t,{}).get(j) for j in ids]
                    op=quote_pair(a,b,True,1,True);cl=quote_pair(a,b,False,1,True)
                    q=dict(key=key,step=i,day=str(t.date()),spot=float(spot.loc[t]))
                    if op and op["cash"]<0 and (r.structure!="DEBIT" or -op["cash"]<100*abs(a.strike-b.strike)):
                        q.update(debit=-op["cash"],entry_depth=op["depth"],entry_extra=op["extra"])
                    if cl:q.update(credit=cl["cash"],exit_depth=cl["depth"],exit_extra=cl["extra"])
                    if a is not None and b is not None:
                        q.update(greeks(a,b,float(spot.loc[t]),t,prior_rate(rs,t)))
                        q["spread_dollars"]=100*((a.ask-a.bid)+(b.ask-b.bid))
                    rows.append(q)
            print(ticker,yr,len(rows),flush=True)
    save_rows(out/"paths.csv",rows);save_rows(out/"opportunities.csv",opp)
    atomic_json(out/"replay.json",dict(source=digest(source),rates=digest(ratefile),archive=meta,opportunities=len(opp),path_rows=len(rows),greeks="European BS, vendor IV, prior DGS3MO, no dividend; sensitivity approximation only"))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");p.add_argument("--archive",type=Path);p.add_argument("--rates",type=Path);a=p.parse_args()
    with (a.state/"v12.lock").open("a") as f:
        fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        run(a.state,a.archive or a.state/"raw/v17_staged/archive",a.rates or a.state/"raw/rates.csv")
