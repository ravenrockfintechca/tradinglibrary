"""One-day probability calibration independent of option eligibility."""
import argparse, hashlib
from pathlib import Path
import numpy as np
import pandas as pd
from backtest_v14 import inputs
from backtest_v13 import calendar
from backtest_v12 import atomic_json,save_rows
from backtest_v15 import forecast,score,report_scores,WINDOW,HOLDOUT

def run(root,extended):
    cal,_=calendar(extended,root/"raw");fam=cal.groupby("date").family.agg(lambda x:tuple(sorted(set(x))))
    out=root/"backtest_v15";out.mkdir(parents=True,exist_ok=True)
    allscore=[];report={}
    for ticker in ("SPY","QQQ","IWM"):
        _,spot,_=inputs(root,ticker,False);ret=np.log(spot).diff().dropna();rows=[];reject=[]
        for day,fs in fam.items():
            if day<pd.Timestamp(HOLDOUT) or day>pd.Timestamp("2025-12-31") or len(fs)!=1 or day not in ret.index:continue
            train=ret.loc[ret.index<day].tail(WINDOW)
            prior=[i for i,d in enumerate(train.index) if fam.get(d,())==fs]
            try:x,par=forecast(train.to_numpy(),prior,1,0,int(hashlib.sha256((ticker+str(day)).encode()).hexdigest()[:8],16))
            except ValueError as e:reject.append({"day":str(day.date()),"reason":str(e)});continue
            for m,v in x.items():rows.append({"ticker":ticker,"day":str(day.date()),"family":fs[0],"model":m,**par,**score(v,float(ret.loc[day]))})
        save_rows(out/(ticker+"_broad_scores.csv"),rows);save_rows(out/(ticker+"_broad_reject.csv"),reject)
        report[ticker]={"forecast":report_scores(rows),"excluded_model_errors":len(reject)}
        allscore+=rows;print(ticker,len(rows)//4,"events",len(reject),"rejects",flush=True)
    result={"holdout":"2023-2025","scope":"all single-family event sessions, before option filters; ex-post calendar","assets":report,"pooled":report_scores(allscore)}
    atomic_json(out/"broad_forecast.json",result);return result
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");p.add_argument("--extended",type=Path);a=p.parse_args()
    run(a.state,a.extended or a.state/"raw/v13")
