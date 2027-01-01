"""Unified qualification view, never converts source coverage or historical PnL into certification."""
import json
from pathlib import Path
from alpha_v29 import audit as option_audit
def load(p):
    if p.is_file():
        if p.stat().st_size>40_000_000:raise ValueError("metadata too large")
        return json.loads(p.read_text())
    return {}
def status(state):
    root=state/"multiasset_v30";snapshot=load(root/"latest.json");carry=load(root/"carry.json");options=option_audit(state)
    entries=[]
    for name,feed in (("SEC_FILING_REPRICING","equities"),("ETH_LARGE_TRANSFER","ethereum"),("STABLECOIN_FLOW","stablecoin_flows"),("BTC_BLOCK_ACTIVITY","bitcoin"),("LIQUIDATION_REPRICING","liquidations"),("FUNDING_CARRY","funding")):
        x=snapshot.get(feed,{})
        entries.append(dict(candidate=name,data_status=x.get("status","NOT_SCANNED"),historical_status=carry.get("status","NOT_RUN") if feed=="funding" else "NOT_BACKTESTED",prospective_events=0,certification="NOT_CERTIFIED",gates={"point_in_time_coverage":"NOT_VERIFIED","execution_costs":"NOT_VERIFIED","independent_holdout":"NOT_VERIFIED","prospective_ledger":"NOT_AVAILABLE","multiple_testing":"NOT_QUALIFIED"}))
    return dict(options=options,multiasset=entries,certified_count=0,scope="V26 option ledger intact; new candidates are discovery-only, no automatic promotion")
