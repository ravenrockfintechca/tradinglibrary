"""Read archived temporal holdout metrics without inventing individual fills."""
from dataclasses import asdict
from cockpit_core import APP, REGISTRY, Params, sha
import json
PINS = {17: '223b7d93017aa1277ad5800f33c636e46017038e92cd260f6990af7aac55fc4a', 18: '584c68643e7bec75c35eb7a0c9bc5ed7e6af57eee165f70d9d1f66b0f9661cc4', 19: '7d867caa4fe06e397036c65c6f0d18827ad545668c124b9627d6166a6a9d3e32', 20: '5422cafad8b3caf841ef682a65ce48647498deece4e3b7a23f526916cb786b14', 21: '9b7bcea537a4a56e6ac5262c013ecaa918ba2ecab682da306cd9d23f067f92b3', 22: 'd3e6459fbf78c99d2f056fda166e03f966aa06e2afe992bcd32dba2f72310891'}
def summary(sid, params=Params()):
    s=REGISTRY[sid]
    if s.version not in PINS: raise ValueError("No archived summary")
    if params!=Params(): raise ValueError("Archived report only: restore row-level files to change filters; reset to default 2023–2025 parameters.")
    path=APP/f"V{s.version}_EVIDENCE.json"
    if sha(path)!=PINS[s.version]: raise ValueError("Archived report checksum mismatch")
    h=json.loads(path.read_text())["holdout"]
    if s.version==17: a=h["variants"][s.mode]
    elif s.version==18: a=h["options"][s.mode+("_SSVI_GATE" if s.gate else "_BASE")]
    elif s.version==19: a=h["SSVI" if s.gate else "BASE"]
    else: a=h["modes"][(s.structure+"/" if s.structure else "")+s.mode]
    q=a["quote"]; stress=a.get("stress",a.get("debit_loss_scenario",{}))
    n=q["n"]
    metrics=dict(n=n,event_dates=q.get("event_dates",0),net_pnl=q.get("sum",0 if n==0 else None),cum_debit=q.get("risk_sum"),return_on_debit=q.get("risk_weighted_return"),win_rate=q.get("win_rate"),unresolved=a.get("unresolved",a.get("missing_exit",a.get("audit",{}).get("UNRESOLVED_EXIT",0))),loss_of_debit_stress_pnl=stress.get("sum"),mean_unit_return=None)
    return dict(result=dict(strategy=asdict(s),params=asdict(params),metrics=metrics,data_root=path.name,qualification="RESEARCH_ONLY",note="Archived 2023–2025 retrospective holdout summary; previously examined, not new prospective OOS. No row-level replay, filters or equity curve. Archive ends early in 2025."),verification=dict(status="ARCHIVED_REPORT_MATCH",sha256=PINS[s.version],row_level="NOT_REPLAYED"),trades=[],curve=[],archive_detail=dict(quote=q,stress=stress))
