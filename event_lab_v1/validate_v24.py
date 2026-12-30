"""Reconcile baseline and test prefix training invariance on the real replay."""
import argparse
from pathlib import Path
import pandas as pd
from qualify_v24 import fit,eligible_history
def run(root):
    p=root/"backtest_v24";a=pd.read_csv(p/"selections.csv")
    b=pd.read_csv(root/"backtest_v23/selections.csv").query('mode=="DEPTH"')
    k=["ticker","structure","event","family"]
    aa=a.query('mode=="E1_H3"')
    z=aa.merge(b,on=k,validate="one_to_one")
    assert len(z)==len(aa)==len(b)
    assert (z.entry_x==z.entry_y).all() and (z.exit_x==z.exit_y).all()
    assert (z.pnl_x-z.pnl_y).abs().max()<1e-6
    assert (a.entry_decision<a.entry).all() and (a.exit_decision<a.exit).all()
    paths={k:{int(r["step"]):r for r in g.to_dict("records")} for k,g in pd.read_csv(p/"paths.csv").groupby("key")}
    allrows=[(r,paths.get(r["key"],{})) for r in pd.read_csv(p/"opportunities.csv").to_dict("records")]
    for yr in range(2019,2026):
        future=[(o,{i:{**r,"credit":999999.} for i,r in p.items()}) if o["event"][:4]>=str(yr) else (o,p) for o,p in allrows]
        for kind in ("DEBIT","CALENDAR"):
            assert fit(eligible_history(allrows,yr,kind))==fit(eligible_history(future,yr,kind))
    print("V24_BASELINE_AND_PREFIX_PASS",len(z),len(a),len(allrows))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");run(p.parse_args().state)
