"""Independent SSVI model and cross-asset historical replay. Research only."""
import argparse, json, fcntl
from pathlib import Path
from datetime import datetime, timezone
from collections import Counter
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from scipy.optimize import least_squares
from scipy.special import ndtr
from backtest_v11 import fetch,digest
from backtest_v12 import BASE,MANIFEST,blob_check,quote_valid,option_summary,atomic_json,save_rows,COLS
from backtest_v13 import calendar,rates,prior_rate,pair_quotes,EDGE_RATIO,MIN_HISTORY,FEE
CROSS=json.loads(Path(__file__).with_name("archive_cross_v14.json").read_text())
# Fixed before replay. Restricted power law phi=eta/sqrt(theta*(1+theta)).
# eta<=1.3 and |rho|<=.95 imply theta*phi*(1+|rho|)<4 and theta*phi^2*(1+|rho|)<4 globally.
ETA_MAX=1.3;RHO_MAX=.95;MAX_IV_RMSE=.05
START="2020-01-01";END="2025-12-31"

def ssvi(k,theta,eta,rho):
    k=np.asarray(k);theta=np.asarray(theta)
    phi=eta/np.sqrt(theta*(1+theta)); x=phi*k
    return theta/2*(1+rho*x+np.sqrt((x+rho)**2+1-rho*rho))

def cdf(k,theta,eta,rho):
    phi=eta/np.sqrt(theta*(1+theta));x=phi*np.asarray(k)
    w=ssvi(k,theta,eta,rho)
    wk=theta*phi/2*(rho+(x+rho)/np.sqrt((x+rho)**2+1-rho*rho))
    d2=-np.asarray(k)/np.sqrt(w)-np.sqrt(w)/2
    return ndtr(-d2)+np.exp(-d2*d2/2)/np.sqrt(2*np.pi)*wk/(2*np.sqrt(w))

def theta_at(T,ts,theta):
    return np.interp(T,np.r_[0.,ts],np.r_[0.,theta])

def fit_surface(slices):
    ts=np.array([s["T"] for s in slices]);atm=np.array([s["w"][1] for s in slices])
    if len(ts)<3 or np.any(np.diff(ts)<=0) or np.any(atm<=0):return None
    theta=np.maximum.accumulate(atm)
    k=[]; iv=[]; idx=[]; weight=[]
    for i,s in enumerate(slices):
        x=np.log(s["k"]/s["F"]); mask=abs(x)<=.10
        v=(s["c"].implied_volatility.to_numpy()+s["p"].implied_volatility.to_numpy())/2
        k.extend(x[mask]);iv.extend(v[mask]);idx.extend([i]*sum(mask));weight.extend([1/np.sqrt(sum(mask))]*sum(mask))
    k,iv,idx,weight=np.array(k),np.array(iv),np.array(idx,dtype=int),np.array(weight)
    if len(k)<21:return None
    def residual(z):
        return (np.sqrt(ssvi(k,theta[idx],z[0],z[1])/ts[idx])-iv)*weight
    res=least_squares(residual,[.35,-.4],bounds=([.001,-RHO_MAX],[ETA_MAX,RHO_MAX]),max_nfev=100)
    if not res.success:return None
    eta,rho=map(float,res.x)
    rmse=float(np.sqrt(np.mean((res.fun/weight)**2)))
    # theorem, not merely finite-grid tests. theta monotone on interpolated maturities;
    # theta constant after final maturity, positive for all T>0. derivative theta*phi >0 and <=phi.
    cert=eta*(1+abs(rho))<4 and eta**2*(1+abs(rho))<4 and np.all(np.diff(theta)>=0)
    if not cert:return None
    return {"theta":theta,"ts":ts,"eta":eta,"rho":rho,"iv_rmse":rmse,"observations":len(k),
            "atm_repair_max":float(np.max(theta-atm)),"certified_model":True}

def normalized(d,ticker):
    d=d.copy();d["date"]=pd.to_datetime(d.date);d["expiry"]=pd.to_datetime(d.expiration);d["type"]=d.type.str.lower()
    ids=ticker+d.expiry.dt.strftime("%y%m%d")+d.type.map({"call":"C","put":"P"}).fillna("?")+(1000*d.strike).round().astype(int).astype(str).str.zfill(8)
    d=d[d.symbol.eq(ticker)&d.contract_id.eq(ids)&d.type.isin(["call","put"])&(d.expiry>=d.date)]
    if d.duplicated(["date","contract_id"]).any():raise ValueError("duplicate contract")
    return d

def inputs(root,ticker,download):
    raw=root/"raw"; folder=raw/"archive" if ticker=="SPY" else raw/"cross_v14"/ticker.lower()
    entries=({n:s for n,s in MANIFEST["files"].items() if n=="underlying_prices.parquet" or n.startswith("options_") and 2019<=int(n[-12:-8])<=2025} if ticker=="SPY" else {n.split("/")[1]:s for n,s in CROSS["files"].items() if n.startswith(ticker.lower()+"/")})
    folder.mkdir(parents=True,exist_ok=True); files=[]; meta=[]
    for n,s in sorted(entries.items()):
        p=folder/n
        if not blob_check(p,s):
            if not download:raise ValueError("missing archive "+str(p))
            stage=p.with_suffix(".candidate")
            try:
                fetch(BASE+CROSS["commit"]+"/"+ticker.lower()+"/"+n,stage)
                if not blob_check(stage,s):raise ValueError("hash mismatch")
                stage.replace(p)
            finally:stage.unlink(missing_ok=True)
        rows=pq.ParquetFile(p).metadata.num_rows
        meta.append({"name":ticker+"/"+n,"rows":rows,"bytes":s["bytes"],"sha256":digest(p)})
        if n.startswith("options_"):files.append(p)
    u=pd.read_parquet(folder/"underlying_prices.parquet")
    if not u.symbol.eq(ticker).all():raise ValueError("wrong symbol")
    u.date=pd.to_datetime(u.date);u=u.set_index("date").sort_index()
    if u.index.has_duplicates or (u.close<=0).any():raise ValueError("bad underlying")
    return files,u.close,meta

def load(files,days,ticker):
    chunks=[]
    for f in files:
        dates=[str(d.date()) for d in days if str(d.year)==f.stem[-4:]]
        if not dates:continue
        d=pd.read_parquet(f,columns=COLS+["implied_volatility"],filters=[("date","in",dates)])
        d=d[(pd.to_datetime(d.expiration)-pd.to_datetime(d.date)).dt.days.between(0,45)]
        chunks.append(normalized(d,ticker))
    return {d:g for d,g in pd.concat(chunks,ignore_index=True).groupby("date")} if chunks else {}

def replay(files,spot,cal,rs,ticker):
    unique=cal.groupby("date").family.agg(lambda x:tuple(sorted(set(x))))
    history=[]; rows=[]; features=[]; audit=[]; examples=[]
    for year in range(2011,2026):
        days=[d for d in unique.index if d.year==year and d in spot.index]
        needed=set(days)
        for d in days:needed.update(spot.index[spot.index<d][-2:])
        groups=load(files,needed,ticker) if year>=2020 else {}
        for day in days:
            prior=spot.index[spot.index<day]
            if len(prior)<2:continue
            signal,entry=prior[-2:]; fs=unique.loc[day]
            family="+".join(fs)
            hist=[v for d,f,v in history if d<signal and f==family][-40:]
            if len(fs)==1:history.append((day,family,float(np.log(spot.loc[day]/spot.loc[entry])**2)))
            if year<2020 or entry<pd.Timestamp(START):continue
            rec={"ticker":ticker,"event":str(day.date()),"family":family,"signal":str(signal.date()),"entry":str(entry.date())}
            def reject(s):audit.append({**rec,"status":s})
            if len(fs)>1:reject("COLLISION");continue
            if signal not in groups or entry not in groups:reject("MISSING_CHAIN");continue
            r=prior_rate(rs,signal)
            if r is None:reject("MISSING_RATE");continue
            gg=groups[signal]
            # all eligible paired expiries within 45 days, no outcome-driven expiry choice
            slices=[]
            for exp,g in gg.groupby("expiry"):
                if exp<=signal:continue
                s=pair_quotes(g,float(spot.loc[signal]),r,signal)
                if s is not None:slices.append(s)
            before=[i for i,s in enumerate(slices) if s["expiry"]<day]
            after=[i for i,s in enumerate(slices) if day<s["expiry"]<=day+pd.Timedelta(days=14)]
            if not before or not after or after[0]+1>=len(slices):reject("NO_BRACKET");continue
            a,b,c=before[-1],after[0],after[0]+1
            fit=fit_surface(slices)
            if fit is None:reject("FIT_FAILED");continue
            if fit["iv_rmse"]>MAX_IV_RMSE:reject("IV_RMSE_GATE");continue
            th=fit["theta"];ts=fit["ts"];eta=fit["eta"];rho=fit["rho"];s=slices[b]
            ev=float(th[b]-th[a]-(th[c]-th[b])/(ts[c]-ts[b])*(ts[b]-ts[a]))
            ks=s["k"];q=cdf(np.log(ks/s["F"]),th[b],eta,rho)
            if q[0]>.25 or q[-1]<.75 or np.min(np.diff(q))<-1e-8:reject("QUANTILES_UNOBSERVED");continue
            put=float(ks[np.searchsorted(q,.25)]);call=float(ks[np.searchsorted(q,.75)])
            if not put<s["F"]<call:reject("QUANTILES_NOT_OTM");continue
            real=float(np.mean(hist)) if len(hist)>=MIN_HISTORY else None
            gate=real is not None and ev>0 and real>EDGE_RATIO*ev
            feat={**rec,"eta":eta,"rho":rho,"iv_rmse":fit["iv_rmse"],"observations":fit["observations"],"terms":len(ts),
                  "atm_repair_max":fit["atm_repair_max"],"event_variance":ev,"prior_variance":real,"gate":bool(gate),
                  "put_strike":put,"call_strike":call,"expiry":str(s["expiry"].date()),"model_certified":True}
            features.append(feat)
            examples=[{"ticker":ticker,"signal":rec["signal"],"maturity_days":float(t*365),"log_moneyness":float(k),
                        "iv":float(np.sqrt(ssvi(k,v,eta,rho)/t)),"cdf":float(cdf(k,v,eta,rho))}
                       for t,v in zip(ts,th) for k in np.linspace(-.15,.15,31)]
            ids=[s["p"].loc[put,"contract_id"],s["c"].loc[call,"contract_id"]]
            def exact(d):
                x=groups.get(d)
                if x is None:return None
                x=x[x.contract_id.isin(ids)]
                return x if len(x)==2 else None
            aa=exact(entry);bb=exact(day)
            if aa is None or not all(quote_valid(x) for x in aa.itertuples()):reject("INVALID_ENTRY");continue
            if bb is None or not all(quote_valid(x,"exit") for x in bb.itertuples()):reject("UNRESOLVED_EXIT");continue
            debit=float(100*aa.ask.sum()+2*FEE);pnl=float(100*bb.bid.sum()-2*FEE-debit)
            rows.append({**feat,"exit":str(day.date()),"contracts":"|".join(ids),"debit_usd":debit,"pnl_usd":pnl,"return_net":pnl/debit})
            reject("COMPLETED_SELECTED" if gate else "COMPLETED_BASELINE")
        if year>=2020:print(ticker,year,"features",len(features),"trades",len(rows),flush=True)
    return rows,features,audit,examples

def run(root,extended,download):
    root=Path(root);out=root/"backtest_v14";out.mkdir(parents=True,exist_ok=True)
    cal,_=calendar(extended,root/"raw");rs=rates(extended/"rates.csv")
    result={"version":"1.4","utc":datetime.now(timezone.utc).isoformat(),"window":[START,END],"live_orders":False,
            "rule":{"eta_max":ETA_MAX,"rho_max":RHO_MAX,"iv_rmse_max":MAX_IV_RMSE,"edge_ratio":EDGE_RATIO,"min_history":MIN_HISTORY},
            "symbols":{},"limitations":["SSVI theorem applies to European forward-normalized pricing model, not observed American quote arbitrage","ATM monotone repair and vendor IV fit not bid/ask certified; tails extrapolated by SSVI","same dates/assets correlated; historical 2020-25 not prospective; ex-post event dates","daily quote proxy, not actual executions; no portfolio PnL"]}
    for ticker in ["SPY","QQQ","IWM"]:
        try:files,spot,meta=inputs(root,ticker,download)
        except Exception as e:
            result["symbols"][ticker]={"status":"DATA_GATED","error":str(e)};atomic_json(out/"report.json",result);continue
        rows,feat,audit,example=replay(files,spot,cal,rs,ticker)
        for n,x in [("trades",rows),("features",feat),("audit",audit),("surface",example)]:save_rows(out/(ticker+"_"+n+".csv"),x)
        result["symbols"][ticker]={"status":"REPLAYED","archive":meta,"archive_option_rows":sum(m["rows"] for m in meta if "options_" in m["name"]),
            "features":len(feat),"iv_rmse_mean":float(np.mean([f["iv_rmse"] for f in feat])) if feat else None,
            "audit":dict(Counter(a["status"] for a in audit)),"baseline":option_summary(rows)["holdout"],
            "selected":option_summary([r for r in rows if r["gate"]])["holdout"]}
        atomic_json(out/"report.json",result)
    return result

def main():
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab")
    p.add_argument("--extended",type=Path);p.add_argument("--download-archive",action="store_true");a=p.parse_args()
    a.state.mkdir(parents=True,exist_ok=True)
    with (a.state/"v12.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        print(json.dumps(run(a.state,a.extended or a.state/"raw/v13",a.download_archive),indent=2,allow_nan=False))
if __name__=="__main__":main()
