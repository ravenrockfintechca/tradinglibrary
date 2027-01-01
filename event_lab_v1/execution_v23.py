"""Fixed execution scenarios on EOD quotes. No realized fill/impact calibration."""
import math
import numpy as np
from backtest_v12 import quote_valid
from backtest_v13 import FEE
from scipy.special import logsumexp
SIZES=(1,5,10,25)
VARIANTS=("BASE","FRICTION","DEPTH","ATM")
def quote_pair(a,b,opening,q,slip=True):
    """One spread (long a, short b), crossed displayed price plus fee and adverse stress.
    Size is a top-of-book snapshot constraint, not guaranteed attainable capacity."""
    if a is None or b is None:return None
    vals=[]
    for r,buy in ((a,opening),(b,not opening)):
        if not quote_valid(r,"entry" if opening else "exit"):return None
        depth=float(r.ask_size if buy else r.bid_size)
        if depth<q:return None
        spread=float(r.ask-r.bid)
        impact=100*spread*(.10+.25*math.sqrt(q/depth)) if slip else 0.
        vals.append(((-100*r.ask if buy else 100*r.bid)-FEE-impact,impact,depth))
    return {"cash":float(q*sum(z[0] for z in vals)),"extra":float(q*sum(z[1] for z in vals)),"depth":min(z[2] for z in vals)}

def alternatives(g,original,spot,kind):
    by={r.contract_id:r for r in g.itertuples()}
    a,b=[by[c] for c in original]
    x=g[(g.expiry==a.expiry)&(g.type==a.type)];y=g[(g.expiry==b.expiry)&(g.type==b.type)]
    xx=[r for r in x.itertuples() if abs(r.strike/spot-1)<=.0075 and quote_valid(r)]
    yy=[r for r in y.itertuples() if quote_valid(r)]
    direction=1 if a.type=="call" else -1
    choices=[]
    for u in xx:
        for v in yy:
            w=direction*(v.strike-u.strike)/spot
            if kind=="CALENDAR" and u.strike!=v.strike:continue
            if kind=="DEBIT" and not .0075<=w<=.015:continue
            d=100*(u.ask-v.bid)+2*FEE
            if d<=0 or (kind=="DEBIT" and d>=100*abs(u.strike-v.strike)):continue
            drag=100*((u.ask-u.bid)+(v.ask-v.bid))/d
            depth=min(u.ask_size,u.bid_size,v.ask_size,v.bid_size)
            atm=abs(u.strike/spot-1)
            ids=(u.contract_id,v.contract_id)
            choices.append((drag,depth,atm,ids))
    out={"BASE":tuple(original)}
    if choices:
        # same feasible set; fixed quote-only objective, no entry/exit labels.
        out["FRICTION"]=min(choices,key=lambda t:(t[0],t[2],t[3]))[3]
        out["DEPTH"]=min(choices,key=lambda t:(t[0]*(1+1/math.sqrt(t[1])), -t[1],t[2],t[3]))[3]
        out["ATM"]=min(choices,key=lambda t:(t[2],t[0],t[3]))[3]
    return out,len(choices)
def certainty_equivalent(values,gamma=1.):
    x=np.asarray(values,float)
    if not len(x) or not np.isfinite(x).all() or gamma<=0:raise ValueError("invalid utility inputs")
    return float(-(logsumexp(-gamma*x)-np.log(len(x)))/gamma)
def liquidity(g,day,spot):
    # observed spread and minimum displayed size in fixed DTE/moneyness buckets, no interpolation.
    q=g[(g.ask>0)&(g.bid>0)&(g.ask>=g.bid)&(g.ask_size>0)&(g.bid_size>0)].copy()
    q["moneyness"]=np.log(q.strike/spot);q["dte"]=(q.expiry-day).dt.days
    q["m_bin"]=np.floor(q.moneyness/.02).astype(int);q["d_bin"]=np.floor(q.dte/7).astype(int)
    q["rel_spread"]=(q.ask-q.bid)/((q.ask+q.bid)/2);q["depth"]=q[["bid_size","ask_size"]].min(axis=1)
    out=q.groupby(["type","m_bin","d_bin"],as_index=False).agg(n=("depth","size"),median_spread=("rel_spread","median"),median_depth=("depth","median"))
    return out.to_dict("records")
