"""Validate baseline cashflows and future-mutation invariance on the archived path panel."""
import argparse
from pathlib import Path
import pandas as pd
from qualify_v24 import eligible_history
from qualify_v25 import fit_surface,transition
def run(root):
    src=root/"backtest_v24";dst=root/"backtest_v25"
    a=pd.read_csv(dst/"selections.csv").query('mode=="BASE_H3"');b=pd.read_csv(src/"selections.csv").query('mode=="E1_H3"')
    z=a.merge(b,on="key",validate="one_to_one")
    assert len(z)==len(a)==len(b)==150
    assert (z.entry_x==z.entry_y).all() and (z.exit_x==z.exit_y).all() and (z.pnl_x-z.pnl_y).abs().max()<1e-6
    q=pd.read_csv(dst/"selections.csv");assert (q.entry_decision<q.entry).all() and (q.exit_decision<q.exit).all()
    paths={k:{int(r["step"]):r for r in g.to_dict("records")} for k,g in pd.read_csv(src/"paths.csv").groupby("key")}
    rows=[(o,paths.get(o["key"],{})) for o in pd.read_csv(src/"opportunities.csv").to_dict("records")]
    for yr in range(2019,2026):
        mutated=[(o,{i:{**v,"credit":99999.} for i,v in p.items()}) if o["event"][:4]>=str(yr) else (o,p) for o,p in rows]
        for kind in ("CALENDAR","DEBIT"):
            a=eligible_history(rows,yr,kind);b=eligible_history(mutated,yr,kind)
            for fam in {o["family"] for o,p in rows if o["structure"]==kind}:
                assert fit_surface(a,fam)==fit_surface(b,fam) and transition(a,fam)==transition(b,fam)
    print("V25_BASELINE_AND_PREFIX_PASS",len(z),len(q),len(rows))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");run(p.parse_args().state)
