"""Reread verified real option archive. All V22 BASE filled candidates are a restricted cohort."""
import argparse,fcntl
from pathlib import Path
from collections import Counter
import pandas as pd
from backtest_v17 import extend_inputs
from backtest_v14 import load
from backtest_v12 import atomic_json,save_rows
from backtest_v11 import digest
from execution_v23 import alternatives,quote_pair,liquidity,SIZES,VARIANTS

def run(root,archive):
    out=root/"backtest_v23";out.mkdir(parents=True,exist_ok=True)
    source=root/"backtest_v22/candidates.csv";data=pd.read_csv(source)
    base=data[data.variant.eq("BASE")].copy();rows=[];surfaces=[];audit=[];meta={}
    for ticker in ("SPY","QQQ","IWM"):
        files,spot,m=extend_inputs(root,ticker,archive,False);meta[ticker]=m
        for yr in range(2016,2026):
            batch=base[base.ticker.eq(ticker)&base.event.str.startswith(str(yr))]
            days={pd.Timestamp(z) for c in ("event","entry","exit") for z in batch[c]}
            chains=load(files,days,ticker)
            for r in batch.to_dict("records"):
                d,e,x=map(pd.Timestamp,[r["event"],r["entry"],r["exit"]]);g=chains.get(d);a=chains.get(e);b=chains.get(x)
                if g is None or a is None:raise ValueError("baseline missing chain")
                orig=r["contracts"].split("|");p,n=alternatives(g,orig,float(spot.loc[d]),r["structure"])
                liq=liquidity(g,d,float(spot.loc[d]));surfaces.extend({"ticker":ticker,"event":r["event"],**v} for v in liq)
                maps=[{z.contract_id:z for z in q.itertuples()} if q is not None else {} for q in (g,a,b)]
                for var in VARIANTS:
                    b0={k:r[k] for k in ("ticker","structure","event","family","entry","exit","gate")}
                    b0.update(variant=var,alternatives=n)
                    if var not in p:
                        audit.append({**b0,"status":"NO_SIGNAL_PAIR"});continue
                    ids=p[var];b0["contracts"]="|".join(ids);signal=quote_pair(*(maps[0].get(i) for i in ids),True,1,False)
                    if not signal or signal["cash"]>=0:
                        audit.append({**b0,"status":"INVALID_SIGNAL"});continue
                    b0["signal_depth"]=signal["depth"]
                    for q in SIZES:
                        raw=quote_pair(*(maps[1].get(i) for i in ids),True,q,False)
                        op=quote_pair(*(maps[1].get(i) for i in ids),True,q,True)
                        ent={**b0,"size":q}
                        if raw is None or op is None or raw["cash"]>=0 or op["cash"]>=0:
                            audit.append({**ent,"status":"ENTRY_REJECT"});continue
                        if r["structure"]=="DEBIT":
                            width=100*q*abs(maps[1][ids[0]].strike-maps[1][ids[1]].strike)
                            if -op["cash"]>=width:
                                audit.append({**ent,"status":"DEBIT_EXCEEDS_WIDTH"});continue
                        cl=quote_pair(*(maps[2].get(i) for i in ids),False,q,True)
                        rawcl=quote_pair(*(maps[2].get(i) for i in ids),False,q,False)
                        risk=-op["cash"];pnl=op["cash"]+cl["cash"] if cl else -risk
                        ent.update(status="COMPLETED" if cl else "UNRESOLVED_EXIT",risk=risk,pnl=pnl,y=pnl/risk,quote_risk=-raw["cash"],quote_pnl=raw["cash"]+rawcl["cash"] if rawcl else -(-raw["cash"]),extra_slippage=op["extra"]+(cl["extra"] if cl else 0),entry_depth=op["depth"],exit_depth=cl["depth"] if cl else None)
                        # For baseline q=1, raw same as V22 on completed common fills (new strict top-of-book size constraints).
                        if var=="BASE" and q==1 and rawcl and r["status"]=="COMPLETED":
                            if abs(ent["quote_pnl"]-r["pnl"])>1e-6 or abs(ent["quote_risk"]-r["risk"])>1e-6:raise ValueError("baseline cashflow mismatch")
                        rows.append(ent);audit.append(ent)
            print(ticker,yr,len(rows),flush=True)
    save_rows(out/"candidates.csv",rows);save_rows(out/"audit.csv",audit);save_rows(out/"liquidity.csv",surfaces)
    r={"source":digest(source),"source_archive":meta,"baseline_opportunities":len(base),"records":len(rows),"liquidity_cells":len(surfaces),"audit":dict(Counter(f'{x["variant"]}/{x.get("size",0)}/{x["status"]}' for x in audit))}
    atomic_json(out/"replay.json",r);return r
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");p.add_argument("--archive",type=Path);a=p.parse_args()
    with (a.state/"v12.lock").open("a") as f:
        fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB);r=run(a.state,a.archive or a.state/"raw/v17_staged/archive");print("V23_REPLAY",r["records"],r["liquidity_cells"])
