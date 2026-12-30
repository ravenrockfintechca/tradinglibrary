"""Causal annual model fits + forward-only HMM, truncated Bayesian change and fixed DCC."""
import numpy as np
import pandas as pd
from scipy.special import gammaln
from backtest_v18 import load_macro
def daily_inputs(raw,spots):
    a,_=load_macro(raw);idx=spots["SPY"].index
    z=pd.DataFrame(index=idx)
    for t,s in spots.items():z[t]=np.log(s.reindex(idx)).diff()
    for t in ("DGS2","DGS10","SLOPE_2S10S"):z[t]=a[t].reindex(idx).diff()/100
    for t in ("DTWEXBGS","XAUUSD"):z[t]=np.log(a[t].reindex(idx)).diff()
    # Gold vendor switch must not generate a return, even with adjacent observations.
    boundary=idx[idx.year==2025][0];z.loc[boundary,"XAUUSD"]=np.nan
    return z.loc["2015-01-01":"2025-12-31"].dropna()
FEATURES=["SPY","DGS2","SLOPE_2S10S","DTWEXBGS","XAUUSD"]
DCC_KEYS=["SPY","DGS10","DTWEXBGS","XAUUSD"]
def normalize(a):
    t=a.sum()
    if t<=0 or not np.isfinite(t):raise ValueError("posterior underflow")
    return a/t,t
def emission(x,mu,var):
    logs=-.5*(np.log(2*np.pi*var)+(x[:,None,:]-mu[None,:,:])**2/var).sum(2)
    return np.exp(logs-logs.max(1,keepdims=True))
def forward(e,A,prior):
    f=np.empty_like(e);s=np.empty(len(e))
    for i,row in enumerate(e):f[i],s[i]=normalize((prior if i==0 else f[i-1]@A)*row)
    return f,s
def hmm_fit(x,iters=20):
    # deterministic two-state diagonal Gaussian, high equity-return variance = state 1.
    ix=np.abs(x[:,0])>np.median(np.abs(x[:,0]));mu=np.stack([x[~ix].mean(0),x[ix].mean(0)])
    var=np.stack([x[~ix].var(0),x[ix].var(0)])+.1;A=np.array([[.95,.05],[.05,.95]]);p=np.array([.5,.5])
    for _ in range(iters):
        e=emission(x,mu,var);f,s=forward(e,A,p);b=np.ones_like(f)
        for i in range(len(x)-2,-1,-1):b[i]=A@(e[i+1]*b[i+1])/s[i+1]
        g=f*b;g/=g.sum(1,keepdims=True)
        j=f[:-1,:,None]*A[None,:,:]*(e[1:]*b[1:])[:,None,:]
        j/=j.sum((1,2),keepdims=True);A=j.sum(0)+1.;A/=A.sum(1,keepdims=True)
        mu=g.T@x/g.sum(0)[:,None];var=np.maximum((g.T@(x*x))/g.sum(0)[:,None]-mu**2,.05)
        p=(g[0]+1)/3
    order=np.argsort(var[:,0]);A=A[np.ix_(order,order)];mu=mu[order];var=var[order];p=p[order]
    f,_=forward(emission(x,mu,var),A,p)
    return {"A":A,"mu":mu,"var":var,"posterior":f}
class BOCPD:
    """Normal-Gamma Student-t predictive, fixed hazard, truncate longest runs."""
    def __init__(self,limit=126,hazard=.01):
        self.limit=limit;self.hazard=hazard;self.p=np.array([1.]);self.mu=np.array([0.]);self.k=np.array([1.]);self.a=np.array([2.]);self.b=np.array([1.])
    def step(self,x):
        nu=2*self.a; scale2=self.b*(self.k+1)/(self.a*self.k)
        logp=gammaln((nu+1)/2)-gammaln(nu/2)-.5*np.log(nu*np.pi*scale2)-(nu+1)/2*np.log1p((x-self.mu)**2/(nu*scale2))
        w=self.p*np.exp(logp-logp.max());short=np.r_[w.sum()*self.hazard,w*(1-self.hazard)][:self.limit+1]
        self.p=normalize(short)[0]
        n=len(short)-1;k=self.k[:n];m=self.mu[:n]
        self.mu=np.r_[0.,(k*m+x)/(k+1)]
        self.b=np.r_[1.,self.b[:n]+k*(x-m)**2/(2*(k+1))]
        self.a=np.r_[2.,self.a[:n]+.5];self.k=np.r_[1.,k+1]
        return float(self.p[:6].sum())
def dcc_corr(q):
    d=np.sqrt(np.diag(q));return q/np.outer(d,d)
def annual_model(train,test):
    x=train[FEATURES].to_numpy();center=x.mean(0);scale=x.std(0);scale=np.maximum(scale,1e-8)
    x=(x-center)/scale;fit=hmm_fit(x);A=fit["A"];f=fit["posterior"]
    # P variance: state probabilities at t-1 weight squared returns at t; shrink 20 pseudo-days.
    daily={}
    for t in ("SPY","QQQ","IWM"):
        y=train[t].to_numpy()[1:]**2;w=f[:-1];daily[t]=(w.T@y+20*y.mean())/(w.sum(0)+20)
    # Fixed DCC(1,1) with EWMA pre-standardization, training-estimated correlation target.
    train_d=train[DCC_KEYS].to_numpy();m=train_d.mean(0);vv=np.maximum(train_d.var(0),1e-12);zz=[]
    for r in train_d:
        u=r-m;zz.append(u/np.sqrt(vv));vv=.94*vv+.06*u*u
    target=np.cov(np.array(zz).T)+np.eye(4)*1e-6;q=target.copy()
    for z in zz:q=.03*target+.03*np.outer(z,z)+.94*q
    cp=BOCPD()
    for v in x[:,0]:cp.step(v)
    post=f[-1];rows=[]
    for day,r in test.iterrows():
        v=(r[FEATURES].to_numpy(float)-center)/scale
        post=normalize((post@A)*emission(v[None,:],fit["mu"],fit["var"])[0])[0]
        change=cp.step(v[0]);u=r[DCC_KEYS].to_numpy(float)-m;z=u/np.sqrt(vv);q=.03*target+.03*np.outer(z,z)+.94*q;vv=.94*vv+.06*u*u
        cr=dcc_corr(q)
        rows.append({"date":day,"high_vol":float(post[1]),"change_recent":change,"dcc_yield":float(cr[0,1]),"dcc_usd":float(cr[0,2]),"dcc_gold":float(cr[0,3]),"p":post.copy(),"A":A.copy(),"daily":daily})
    return rows
def walk_states(z):
    rows=[]
    for year in range(2016,2026):
        train=z[z.index.year<year].tail(504);test=z[z.index.year==year]
        if len(train)<200 or test.empty:continue
        for r in annual_model(train,test):rows.append({**r,"train_n":len(train),"fit_end":str(train.index[-1].date())})
    return {r["date"]:r for r in rows}
def physical(state,ticker,n,gap=1):
    # Lagged state; advance through weekday gap before horizon forecast.
    p=state["p"]@np.linalg.matrix_power(state["A"],gap);v=0.
    for _ in range(n):
        v+=float(p@state["daily"][ticker]);p=p@state["A"]
    return v
