import argparse
from pathlib import Path
import pandas as pd
from qualify_v23 import walk,opportunities,key
def run(root):
    out=root/"backtest_v23";rows=pd.read_csv(out/"candidates.csv").to_dict("records");audit=pd.read_csv(out/"audit.csv").to_dict("records")
    opp=opportunities([r for r in audit if r["variant"]=="BASE" and (r.get("size")==1 or r["status"] in ("INVALID_SIGNAL","NO_SIGNAL_PAIR"))])
    lookup={(key(r),r["variant"]):r for r in rows if r["size"]==1 and key(r) in opp}
    a,f=walk(opp,lookup)
    changed={k:{**r,"y":r["y"]+100,"pnl":r["pnl"]+r["risk"]*100} if r["exit"]>="2025-01-01" else r for k,r in lookup.items()}
    b,g=walk(opp,changed)
    assert f==g
    assert [(key(r),r["mode"],r["chosen"]) for r in a]==[(key(r),r["mode"],r["chosen"]) for r in b]
    print("V23_PREFIX_INVARIANCE_PASS",len(a),len(opp))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,required=True);run(p.parse_args().state)
