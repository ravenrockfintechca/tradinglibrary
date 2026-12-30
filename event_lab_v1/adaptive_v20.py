"""Finite-expert prediction and empirical conditional return distribution, research only."""
import numpy as np
from scipy.stats import norm,skew,kurtosis
EXPERTS=("MEAN","CONDITIONAL","RIDGE_SIMPLE","RIDGE_REGIME")
def ridge(x,y,penalty=10.):
    x=np.asarray(x,float);y=np.asarray(y,float)
    m=x.mean(0);s=np.maximum(x.std(0),1e-8);z=(x-m)/s;ym=y.mean()
    return m,s,np.linalg.solve(z.T@z+penalty*np.eye(z.shape[1]),z.T@(y-ym)),ym
def predict_ridge(f,x):
    m,s,b,ym=f;return float((np.asarray(x)-m)/s@b+ym)
def weights(loss):
    x=-.5*np.asarray(loss,float);a=np.exp(x-x.max());return a/a.sum()
def loss_update(pred,y):
    # Bound feedback sensitivity only, not realised cashflow or tail estimates.
    return np.minimum((np.clip(np.asarray(pred),-2,2)-np.clip(y,-2,2))**2,4.)
def weighted_quantile(x,w,q):
    idx=np.argsort(x);v=np.asarray(x)[idx];a=np.asarray(w)[idx];a=a/a.sum()
    return float(v[min(np.searchsorted(np.cumsum(a),q,side="left"),len(v)-1)])
def expected_shortfall(x,w,alpha=.1):
    idx=np.argsort(x);v=np.asarray(x)[idx];a=np.asarray(w)[idx];a=a/a.sum()
    prev=np.r_[0.,np.cumsum(a)[:-1]]
    mass=np.maximum(0,np.minimum(a,alpha-prev))
    return float(v@mass/alpha)
def distribution(history,row,pred):
    # residual outcomes available before this event; weight each event equally before conditioning.
    days=sorted(set(h["event"] for h in history))[-60:]
    h=[x for x in history if x["event"] in days]
    if len(days)<20 or len(h)<30:return None
    counts={d:sum(x["event"]==d for x in h) for d in days}
    w=np.array([np.exp(-2*abs(x["high_vol"]-row["high_vol"]))*(1. if x["gate"]==row["gate"] else .5)/counts[x["event"]] for x in h])
    w/=w.sum();x=np.array([pred+y["residual"] for y in h]);mean=float(w@x)
    # Event-cluster weighted standard error, descriptive one-sided normal lower bound.
    mass=np.array([sum(w[j] for j,y in enumerate(h) if y["event"]==d) for d in days])
    means=np.array([sum(w[j]*x[j] for j,y in enumerate(h) if y["event"]==d)/mass[i] for i,d in enumerate(days)])
    neff=1/float(mass@mass);var=float(mass@((means-mean)**2))/max(1e-12,1-float(mass@mass))
    lcb=mean-1.645*np.sqrt(var/neff)
    return {"n":len(h),"dates":len(days),"effective_dates":neff,"mean":mean,"lcb":float(lcb),"pwin":float(w@(x>0)),"q10":weighted_quantile(x,w,.1),"q50":weighted_quantile(x,w,.5),"q90":weighted_quantile(x,w,.9),"es10":expected_shortfall(x,w)}
def reject(gate,d):
    if not gate:return "STRUCTURE_GATE"
    if d is None:return "DISTRIBUTION_WARMUP"
    if d["effective_dates"]<15:return "EFFECTIVE_SAMPLE"
    if d["lcb"]<=0:return "NONPOSITIVE_LOWER_MEAN"
    if d["pwin"]<.55:return "LOW_WIN_PROBABILITY"
    if d["es10"]<-.75:return "TAIL_RISK"
    return "PASS"
def sharpe(x):
    x=np.asarray(x,float)
    if len(x)<3 or np.std(x,ddof=1)<1e-12:return None
    return float(x.mean()/x.std(ddof=1))
def dsr(x,trial_std,n_trials):
    # Bailey/Lopez de Prado per-period DSR, non-excess kurtosis.
    x=np.asarray(x,float);sr=sharpe(x)
    if sr is None or len(x)<4 or n_trials<2 or not np.isfinite(trial_std):return None
    b=trial_std*((1-np.euler_gamma)*norm.ppf(1-1/n_trials)+np.euler_gamma*norm.ppf(1-1/(n_trials*np.e)))
    sk=float(skew(x,bias=False));ku=float(kurtosis(x,fisher=False,bias=False));den=1-sk*sr+(ku-1)*sr*sr/4
    if den<=0 or not np.isfinite(den):return None
    return {"probability":float(norm.cdf((sr-b)*np.sqrt(len(x)-1)/np.sqrt(den))),"benchmark":float(b),"monthly_score_sharpe":sr,"skew":sk,"kurtosis":ku,"months":len(x),"assumed_trials":n_trials}
