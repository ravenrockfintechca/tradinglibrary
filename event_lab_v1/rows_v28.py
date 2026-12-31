"""Verified row routing, original evidence and explicit archive fallback."""
import pandas as pd
from cockpit_core import APP,REGISTRY,Params,evaluate,verify,sha
from historical_v27 import PINS,summary
from integrity_v28 import output_pins, evidence
from pathlib import Path
T=("SPY","QQQ","IWM")
def originals(state,s):
    v=s.version;root=Path(state)/f"backtest_v{v}";pins=output_pins(v)
    names=[f"{t}_{k}.csv" for t in T for k in ("trades","audit")] if s.legacy else ["selections.csv"]
    fs=[root/n for n in names]
    if not all(n in pins and p.is_file() and not p.is_symlink() and sha(p)==pins[n] for n,p in zip(names,fs)):raise ValueError("original row hash missing or mismatch")
    if not s.legacy:
        d=pd.read_csv(fs[0]);d=d[d["mode"].eq(s.mode)]
        if s.structure:d=d[d["structure"].eq(s.structure)]
    else:
        trs=pd.concat([pd.read_csv(root/f"{t}_trades.csv") for t in T],ignore_index=True)
        aud=pd.concat([pd.read_csv(root/f"{t}_audit.csv") for t in T],ignore_index=True)
        if v==19:
            from backtest_v19 import annual_decisions
            d=pd.DataFrame(annual_decisions(trs.to_dict("records"),aud.to_dict("records"))[0])
            d=d[d["SSVI" if s.gate else "BASE"].eq(True)].copy()
            d.loc[d.status.eq("UNRESOLVED_EXIT"),"pnl"]=-d.loc[d.status.eq("UNRESOLVED_EXIT"),"risk"]
        else:
            q=trs.assign(status="COMPLETED")
            u=aud[aud.status.eq("UNRESOLVED_EXIT")].copy();u["pnl"]=-u["risk"]
            d=pd.concat([q,u],ignore_index=True);d=d[d.variant.eq(s.mode)]
            if s.gate:d=d[d.gate.eq(True)]
    if len(d):
        import numpy as np
        if not d["ticker"].isin(T).all() or not d["status"].isin(["COMPLETED","UNRESOLVED_EXIT"]).all():raise ValueError("invalid row classification")
        if not ((d.event<d.entry)&(d.entry<d.exit)).all() or not np.isfinite(d[["risk","pnl"]].to_numpy(float)).all() or not (d.risk>0).all():raise ValueError("invalid cashflows or timeline")
    return d,fs
def checked_legacy(state,s,p=Params()):
    d,fs=originals(state,s)
    base,_=evaluate(state,s.id,Params(),row_source=(d,fs));a=summary(s.id)["result"]["metrics"];m=base["metrics"]
    if m["n"]!=a["n"] or m["unresolved"]!=a["unresolved"] or abs(m["net_pnl"]-a["net_pnl"])>.01:raise ValueError("historical metric reconciliation failed")
    if a["loss_of_debit_stress_pnl"] is not None and abs(m["loss_of_debit_stress_pnl"]-a["loss_of_debit_stress_pnl"])>.01:raise ValueError("stress reconciliation failed")
    r,q=evaluate(state,s.id,p,row_source=(d,fs))
    r["note"]="Original hash-pinned historical rows reconciled to archived holdout; retrospective, not new prospective evidence."
    v={"status":"CHECKED","files":[{"path":str(f.relative_to(state)),"status":"MATCH","actual":sha(f)} for f in fs],"qualification":"RESEARCH_ONLY","row_level":"ORIGINAL_RECONCILED"}
    return r,q,v
def route(state,sid,p):
    s=REGISTRY[sid]
    if s.version in PINS:return checked_legacy(state,s,p)
    # Bundled immutable evidence wins over incomplete/unpinned owner tables.
    snap=APP/f"snapshots/v{s.version}"
    if verify(snap,sid)["status"]!="CHECKED":raise ValueError("bundled snapshot integrity failure")
    r,q=evaluate(snap,sid,p);return r,q,verify(snap,sid)
