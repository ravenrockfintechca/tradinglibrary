import argparse
from pathlib import Path
import pandas as pd
from qualify_v22 import walk
def run(root):
    rows=pd.read_csv(root/"backtest_v22/candidates.csv").to_dict("records")
    a,b,_=walk(rows)
    shifted=[{**r,"pnl":r["pnl"]+100*r["risk"],"y":r["y"]+100} if r["exit"]>="2025-01-01" else r for r in rows]
    c,d,_=walk(shifted)
    keys=("event","ticker","structure","variant","alpha_mean","alpha_lcb","alpha_p_positive","alpha_cell_dates","strict_pass","structural_pass")
    assert [[r.get(k) for k in keys] for r in b]==[[r.get(k) for k in keys] for r in d]
    assert [(r["event"],r["ticker"],r["structure"],r["mode"]) for r in a]==[(r["event"],r["ticker"],r["structure"],r["mode"]) for r in c]
    print("V22_PREFIX_INVARIANCE_PASS",len(b),len(a))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,required=True);run(p.parse_args().state)
