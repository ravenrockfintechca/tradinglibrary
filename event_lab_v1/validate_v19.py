"""Compare V19 realised quote PnL with V18 and physical variance forecast calibration."""
import argparse,json
from pathlib import Path
import numpy as np
import pandas as pd
from backtest_v12 import atomic_json,save_rows
from backtest_v17 import extend_inputs
def run(root,archive):
    v19=root/"backtest_v19";v18=root/"backtest_v18";rows=[];check={}
    for t in ("SPY","QQQ","IWM"):
        _,spot,_=extend_inputs(root,t,archive,False);ret=np.log(spot).diff()
        a=pd.read_csv(v19/(t+"_trades.csv"));b=pd.read_csv(v18/(t+"_trades.csv"));b=b[b.variant.eq("CALENDAR")]
        m=a.merge(b,on=["ticker","event","contracts"],suffixes=("_19","_18"),validate="one_to_one")
        check[t]={"v19":len(a),"v18":len(b),"matched":len(m),"max_abs_pnl_diff":float(np.max(abs(m.pnl_19-m.pnl_18))) if len(m) else None}
        for r in a.itertuples():
            day=pd.Timestamp(r.event);sd=pd.Timestamp(r.state_date)
            base=ret.loc[:sd].tail(252).dropna()
            if len(base)<200:continue
            for term in ("near","far"):
                exp=pd.Timestamp(getattr(r,term+"_expiry"))
                if exp>spot.index[-1] or day not in spot.index:continue
                x=ret[(ret.index>day)&(ret.index<=exp)].dropna()
                if x.empty or (exp-x.index[-1]).days>4:continue
                n=max(1,int(np.busday_count(day.date(),exp.date())))
                actual=float((x*x).sum());pred=float(getattr(r,"p_"+term));naive=float((base*base).mean()*n);q=float(getattr(r,"q_"+term))
                rows.append({"ticker":t,"event":r.event,"expiry":str(exp.date()),"term":term,"realized":actual,"physical":pred,"naive":naive,"q":q})
    res={"reconciliation":check,"calibration":{}}
    for name,lo,hi in [("development","2020-01-01","2022-12-31"),("holdout","2023-01-01","2025-12-31")]:
        for term in ("near","far"):
            x=[r for r in rows if lo<=r["event"]<=hi and r["expiry"]<=hi and r["term"]==term]
            if x:res["calibration"][name+"_"+term]={"n":len(x),"physical_mae":float(np.mean([abs(a["physical"]-a["realized"]) for a in x])),"naive_mae":float(np.mean([abs(a["naive"]-a["realized"]) for a in x])),"q_mae":float(np.mean([abs(a["q"]-a["realized"]) for a in x])),"mean_realized":float(np.mean([a["realized"] for a in x]))}
    save_rows(v19/"variance_calibration.csv",rows);atomic_json(v19/"validation.json",res);return res
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");p.add_argument("--archive",type=Path);a=p.parse_args()
    print(json.dumps(run(a.state,a.archive or a.state/"raw/v17_staged/archive"),indent=2))
