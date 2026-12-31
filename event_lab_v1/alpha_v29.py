"""Audit frozen prospective evidence; screening never automatically promotes alpha."""
import argparse,json,math
from pathlib import Path
from prospective_v26 import replay,status,protocol
def audit(state):
    p=state/"prospective_v26/ledger.jsonl";lines=p.read_text().splitlines() if p.is_file() else []
    head,events=replay(lines);base=status(p);out={}
    for kind in protocol()["candidates"]:
        selected=[e for e in events.values() if e["kind"]==kind];real=[];no=0;unresolved=0;missing=0
        for e in selected:
            for ticker in protocol()["tickers"]:
                d=e["decision"].get(ticker);o=e["outcome"].get(ticker)
                if not d:missing+=1
                elif d["decision"]=="NO_ENTRY":no+=1
                elif not o:missing+=1
                elif o["status"]=="UNRESOLVED_EXIT":unresolved+=1
                else:real.append(o)
        s=base["results"][kind]
        out[kind]={"event_dates":len(selected),"closed_prefix":s["closed_prefix"],"completed_shadow_positions":len(real),"no_entry":no,"missing":missing,"unresolved":unresolved,"net_shadow_pnl_usd":sum(x["pnl"] for x in real) if real else None,"cumulative_debit_usd":sum(x["risk"] for x in real) if real else None,"screening_looks":s["looks"],"certification":"NOT_CERTIFIED","gates":{"ledger_integrity":"PASS","minimum_20_dates":s["closed_prefix"]>=20,"complete_prefix":not s["blocked_by_incomplete"],"independent_quote_attestation":"NOT_VERIFIED","calendar_and_selector_attestation":"NOT_VERIFIED","dependence_review":"NOT_VERIFIED","raw_expected_pnl":"NOT_CERTIFIED"}}
    return {"status":"NO_PROSPECTIVE_DATA" if not events else "RESEARCH_ONLY","protocol_sha256":base["protocol_sha256"],"ledger_head":head,"registered":len(events),"candidates":out,"certified_count":0,"historical_is_not_forward":True}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");a=p.parse_args();print(json.dumps(audit(a.state),indent=2))
