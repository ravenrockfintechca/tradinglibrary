"""Supplementary 2026 temporal holdout for FOMC rates/USD only; not an options replay."""
import argparse
from pathlib import Path
import numpy as np
import pandas as pd
from backtest_v18 import IDS,series,classify,response
from backtest_v11 import fetch,digest
from backtest_v12 import atomic_json,save_rows
def run(root,raw,prepare=False):
    raw.mkdir(parents=True,exist_ok=True)
    if prepare:
        for i in IDS:fetch("https://fred.stlouisfed.org/graph/fredgraph.csv?id="+i+"&cosd=2026-01-01&coed=2026-12-24",raw/(i+"-2026.csv"))
    a={i:series(raw/(i+"-2026.csv"),"observation_date",i).loc["2026-01-01":"2026-12-24"] for i in IDS}
    ix=a[IDS[0]].index
    for s in a.values():ix=ix.intersection(s.index)
    f=pd.read_excel(root/"raw/USMPD.xlsx",sheet_name="Monetary Events")
    results=[]
    for r in f[f.Unscheduled.eq(0)].itertuples():
        d=pd.Timestamp(r.Date).normalize();bp=float(r.UST2Y)*100;eq=float(r.SP500);cl=classify(bp,eq)
        if cl is None or d.year!=2026 or d not in ix:continue
        after=ix[ix>d]
        if len(after)<6:continue
        for i,s in a.items():
            for n in (1,3,5):
                z=response(s,d,after[0],after[n],i)
                if z is not None:results.append(dict(event=str(d.date()),shock=cl,rate_bp=bp,asset=i,horizon=n,entry=str(after[0].date()),exit=str(after[n].date()),value=z,signed=float(np.sign(bp)*z)))
    out=root/"backtest_v18";out.mkdir(parents=True,exist_ok=True);save_rows(out/"supplemental_2026.csv",results)
    summary={}
    for i in IDS:
        summary[i]={}
        for shock in ("ALL","POLICY_PROXY","INFORMATION_PROXY"):
            for n in (1,3,5):
                g=[r for r in results if r["asset"]==i and r["horizon"]==n and (shock=="ALL" or r["shock"]==shock)]
                if g:summary[i][f"{shock}_H{n}"]=dict(n=len(g),mean_signed=float(np.mean([r["signed"] for r in g])),mean_raw=float(np.mean([r["value"] for r in g])))
    evidence={"cutoff":"2026-12-24","scope":"FOMC rates and broad USD only; common FRED observation dates, no cross-family collision filter (2026 calendar incomplete); no options or gold, descriptive no inference","dates":sorted(set(r["event"] for r in results)),"rows":len(results),"hashes":{i:digest(raw/(i+"-2026.csv")) for i in IDS},"event_hash":digest(root/"raw/USMPD.xlsx"),"summary":summary}
    atomic_json(out/"supplemental_2026.json",evidence);return evidence
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");p.add_argument("--macro",type=Path);p.add_argument("--prepare",action="store_true");a=p.parse_args()
    print(run(a.state,a.macro or a.state/"raw/v18_staged",a.prepare))
