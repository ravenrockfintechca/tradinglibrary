"""V2.2 fixed structural diagnostics and quote-only contract selection."""
import numpy as np
import pandas as pd
from backtest_v14 import cdf,ssvi
from backtest_v16 import attribution,cashflow,bs,qlog
from backtest_v12 import quote_valid

def event_variance(slices,fit,day,cal):
    # One event in [pre-bracket expiry, first post expiry], zero known events in slope interval.
    if fit is None:return None
    ends=[s["expiry"] for s in slices]
    a=[i for i,e in enumerate(ends) if e<day]
    b=[i for i,e in enumerate(ends) if day<e<=day+pd.Timedelta(days=14)]
    if not a or not b or b[0]+1>=len(ends):return None
    i,j=a[-1],b[0];k=j+1
    if set(cal[(cal>ends[i])&(cal<=ends[j])])!={day} or any((cal>ends[j])&(cal<=ends[k])):return None
    t,w=fit["ts"],fit["theta"]
    return float(w[j]-w[i]-(w[k]-w[j])/(t[k]-t[j])*(t[j]-t[i]))

def empirical(spot,events,day,horizon,sign=None):
    # Historical analog endpoints strictly before decision; same calendar-day horizon.
    a=[];base=np.log(spot)
    for d in events:
        if d>=day or d not in base.index:continue
        end=d+pd.Timedelta(days=horizon)
        if end>=day:continue
        j=base.index.searchsorted(d);k=base.index.searchsorted(end,side="right")-1
        if j<1 or k<=j:continue
        if sign is not None and np.sign(base.iloc[j]-base.iloc[j-1])!=sign:continue
        a.append((d,float(base.iloc[k]-base.iloc[j]),float(np.sum(np.diff(base.iloc[j:k+1])**2))))
    return a[-60:]

def robust(g,legs,spot,kind):
    # Same fixed expiry/side; minimum crossing friction subject to strike vicinity.
    by={r.contract_id:r for r in g.itertuples()}
    if any(c not in by for c,_ in legs):return None
    a,b=[by[c] for c,_ in legs]
    x=g[(g.expiry==a.expiry)&(g.type==a.type)]
    y=g[(g.expiry==b.expiry)&(g.type==b.type)]
    xx=[r for r in x.itertuples() if abs(r.strike/spot-1)<=.0075 and quote_valid(r)]
    yy=[r for r in y.itertuples() if quote_valid(r)]
    if kind=="CALENDAR":
        # common ATM strike
        cand=[(u,v) for u in xx for v in yy if u.strike==v.strike]
    else:
        direction=1 if a.type=="call" else -1
        cand=[(u,v) for u in xx for v in yy if .0075<=direction*(v.strike-u.strike)/spot<=.015]
    choices=[]
    for u,v in cand:
        debit=(u.ask-v.bid)*100+1.30
        width=abs(v.strike-u.strike)*100
        if debit<=0 or (kind=="DEBIT" and debit>=width):continue
        # relative round-trip spread drag at signal, independent of later exit
        friction=100*((u.ask-u.bid)+(v.ask-v.bid))/debit
        choices.append((friction,abs(u.strike/spot-1),u.contract_id,v.contract_id))
    if not choices:return None
    _,_,a,b=min(choices)
    return [(a,1),(b,-1)]

def attributions(legs,g0,g1,s0,s1,entry,exit,r0,r1):
    a={r.contract_id:r for r in g0.itertuples()};b={r.contract_id:r for r in g1.itertuples()};out={}
    for c,sign in legs:
        if c not in a or c not in b:return None
        t0=(a[c].expiry-entry).days/365;t1=(a[c].expiry-exit).days/365
        z=attribution([(a[c],b[c],sign)],None,None,s0,s1,t0,t1,r0,r1)
        if z is None:return None
        for k,v in z.items():
            if k not in ("iv_entry","iv_exit","iv_change"):out[k]=out.get(k,0.)+v
    return out

def density_features(slices,fit,leg,spot,p,r):
    if fit is None or len(p)<20:return None
    i=next((i for i,s in enumerate(slices) if s["expiry"]==leg.expiry),None)
    if i is None:return None
    s=slices[i];k=float(leg.strike);th=fit["theta"][i];eta,rho=fit["eta"],fit["rho"]
    if not s["k"][0]<=k<=s["k"][-1]:return None
    x=np.array([x[1] for x in p]);rv=np.array([x[2] for x in p])
    # Common terminal strike threshold, using observed spot to scale historical log returns.
    q=float(cdf(np.log(k/s["F"]),th,eta,rho));pp=float(np.mean(spot*np.exp(x)<=k))
    qvar,inner=qlog(th,eta,rho)
    if not 0<=q<=1:return None
    grid={}
    for pct in (-3,-1,0,1,3):
        kk=spot*(1+pct/100)
        if s["k"][0]<=kk<=s["k"][-1]:
            tag=str(pct).replace("-","m");grid["q_cdf_"+tag]=float(cdf(np.log(kk/s["F"]),th,eta,rho));grid["p_cdf_"+tag]=float(np.mean(spot*np.exp(x)<=kk))
    return {**grid,"q_cdf":q,"p_cdf":pp,"directional_p_minus_q":(q-pp if leg.type=="call" else pp-q),"q_logvar":qvar,
            "p_realized_var":float(rv.mean()),"q_minus_p_var":qvar-float(rv.mean()),"p_n":len(p),"p_last":str(p[-1][0].date()),"p_maturity_days":int(round(s["T"]*365))}
