"""Frozen research qualification rules; no brokerage or live promotion."""
from itertools import combinations
from collections import defaultdict
import math
import numpy as np
from scipy.stats import norm,skew,kurtosis,rankdata
from adaptive_v20 import sharpe

def date_means(rows):
    g=defaultdict(list)
    for r in rows:g[r["event"]].append(float(r["y"]))
    return np.array([np.mean(g[k]) for k in sorted(g)])

def regime(r):return int(r["high_vol"]>=.5)

def posterior(train,target,partial=True):
    # Disjoint sibling pools, date-cluster means; fixed skeptical prior and
    # between-child variance. Empirical-Bayes approximation, not full MCMC.
    if len(train)<30 or len(date_means(train))<15:return None
    y=date_means(train);noise=max(.25**2,float(y.var(ddof=1)))
    m,v=0.,.25**2
    def update(a,b,z):
        if not len(z):return a,b
        w=1/(1/b+len(z)/noise)
        return w*(a/b+z.sum()/noise),w
    pool=train
    if partial:
        for fn in (lambda r:r["cohort"],lambda r:r["family"],lambda r:r["ticker"],regime):
            same=[r for r in pool if fn(r)==fn(target)]
            other=[r for r in pool if fn(r)!=fn(target)]
            m,v=update(m,v,date_means(other))
            v+=.15**2;pool=same
    m,v=update(m,v,date_means(pool))
    family=[r for r in train if r["cohort"]==target["cohort"] and r["family"]==target["family"]]
    z=np.sort(date_means(family))
    k=max(1,math.ceil(.1*len(z)))
    return {"mean":float(m),"sd":float(np.sqrt(v)),"p_positive":float(norm.cdf(m/np.sqrt(v))),
            "lcb":float(m-norm.ppf(.95)*np.sqrt(v)),"local_dates":len(date_means(pool)),
            "family_dates":len(z),"family_es10":float(z[:k].mean()) if len(z) else None}

def gate(d):
    return d is not None and d["family_dates"]>=20 and d["local_dates"]>=10 and d["lcb"]>0 and d["family_es10"]>=-.75

def pbo(scores,blocks=6):
    # CSCV on chronological common-month blocks. Performance measure is
    # mean monthly opportunity score to handle abstention without 0/0 Sharpe.
    cols=[];names=[];duplicates=[]
    for name,s in scores.items():
        a=np.asarray(s,float)
        if np.std(a)<1e-12:continue
        if any(np.array_equal(a,b) for b in cols):duplicates.append(name);continue
        names.append(name);cols.append(a)
    if len(cols)<2:return {"pbo":None,"reason":"LESS_THAN_TWO_DISTINCT_ACTIVE_PATHS"}
    a=np.array(cols).T
    if len(a)%blocks or blocks%2:raise ValueError("equal even blocks required")
    parts=np.array_split(np.arange(len(a)),blocks)
    losses=ties=0;logits=[];wins=defaultdict(int)
    for ids in combinations(range(blocks),blocks//2):
        ix=np.concatenate([parts[i] for i in ids]);ox=np.concatenate([parts[i] for i in range(blocks) if i not in ids])
        winner=int(np.argmax(a[ix].mean(0)));wins[names[winner]]+=1
        r=rankdata(a[ox].mean(0),method="average")[winner]/(len(cols)+1)
        l=float(np.log(r/(1-r)));logits.append(l)
        losses+=l<0;ties+=l==0
    return {"pbo":losses/len(logits),"pbo_including_median_ties":(losses+ties)/len(logits),
            "splits":len(logits),"median_ties":ties,"active_distinct_modes":names,"duplicate_modes":duplicates,
            "selection_counts":dict(wins),"score":"mean monthly unit-debit opportunity score"}

def mintrl(x,benchmark=0.):
    x=np.asarray(x,float);sr=sharpe(x)
    if sr is None or sr<=benchmark:return None
    den=1-skew(x,bias=False)*sr+(kurtosis(x,bias=False,fisher=False)-1)*sr*sr/4
    if not np.isfinite(den) or den<=0:return None
    return int(math.ceil(1+den*(norm.ppf(.95)/(sr-benchmark))**2))

def sequential(xs,threshold):
    # Testing conditional mean <=0 of clipped score, NOT raw P&L.
    capital=np.ones(3);bets=np.array([.1,.25,.5]);peak=1.;cross=None
    for i,x in enumerate(xs):
        capital*=1+bets*np.clip(x,-1,1);e=float(capital.mean());peak=max(peak,e)
        if cross is None and e>=threshold:cross=i+1
    return {"final_e":float(capital.mean()),"peak_e":peak,"threshold":threshold,"first_cross":cross,"observations":len(xs)}
