import argparse
from pathlib import Path
from backtest_v21 import inputs,walk
def run(root):
    rows,_=inputs(root);p,s,o,f=walk(rows)
    altered=[{**r,"y":r["y"]+99,"pnl":r["pnl"]+99*r["risk"]} if r["exit"]>="2025-01-01" else r for r in rows]
    q,t,b,g=walk(altered)
    # Model year 2025 frozen before 2025 outcomes; compare all model predictions and decisions.
    keys=("event","ticker","structure","pooled_mean","partial_mean","partial_sd","partial_p_positive","partial_lcb","bayes_pass")
    assert [[r[k] for k in keys] for r in p]==[[r[k] for k in keys] for r in q]
    assert o==b
    assert [(r["mode"],r["event"],r["ticker"],r["structure"]) for r in s]==[(r["mode"],r["event"],r["ticker"],r["structure"]) for r in t]
    print("PREFIX_INVARIANCE_PASS",len(p),len(o),len(s))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,required=True);run(p.parse_args().state)
