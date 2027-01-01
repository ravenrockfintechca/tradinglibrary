"""Actual-data temporal prefix-invariance acceptance check."""
import argparse,json
from pathlib import Path
from backtest_v20 import load_candidates,compete
from adaptive_v20 import EXPERTS
def validate(root):
    rows,*_=load_candidates(root)
    changed=[{**x,"y":99.,"pnl":99*x["risk"]} if x["event"]>="2025-01-01" else x for x in rows]
    a,_,o,_=compete(rows);b,_,p,_=compete(changed)
    u=[x for x in a if x["event"]<"2025-01-01"];v=[x for x in b if x["event"]<"2025-01-01"]
    keys=["online","equal","reason",*["weight_"+k for k in EXPERTS],*["dist_"+k for k in ("mean","lcb","pwin","q10","es10")]]
    assert len(u)==len(v) and all(all(x.get(k)==y.get(k) for k in keys) for x,y in zip(u,v))
    oo=[x for x in o if x["event"]<"2025-01-01"];pp=[x for x in p if x["event"]<"2025-01-01"];assert oo==pp
    return {"future_mutation":"all 2025 labels replaced with +99x debit","prior_predictions_unchanged":len(u),"prior_opportunities_unchanged":len(oo),"status":"PASS"}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");print(json.dumps(validate(p.parse_args().state)))
