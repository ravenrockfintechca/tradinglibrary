"""Fail-closed scheduled intake for the frozen V26 ledger. No broker or live trades.
A trusted local collector must supply calendar, frozen-selector decisions and quote captures.
This runner verifies integrity and timing, not provider authenticity or selector execution.
"""
import argparse, json, os, fcntl, hashlib, tempfile
from pathlib import Path
from types import SimpleNamespace
from prospective_v26 import APP, protocol, digest, now, time, append, replay, status
from execution_v23 import quote_pair
def read(p):
    if p.is_symlink() or not p.is_file() or p.stat().st_size>2_000_000:raise ValueError("invalid inbox file")
    return json.loads(p.read_text())
def hashfile(p):
    if p.is_symlink() or not p.is_file() or p.stat().st_size>50_000_000:raise ValueError("invalid source file")
    return hashlib.sha256(p.read_bytes()).hexdigest()
def quote_pair_at(obj,contracts,expected,opening):
    if time(obj["asof_utc"])!=time(expected):raise ValueError("quote timestamp must match registered close")
    if time(obj["captured_utc"])<time(expected) or time(obj["captured_utc"])>now():raise ValueError("bad capture time")
    if (time(obj["captured_utc"])-time(expected)).total_seconds()>900:raise ValueError("late quote capture")
    legs=obj["legs"]
    if [l["contract_id"] for l in legs]!=contracts:raise ValueError("contract mismatch")
    if len(legs)!=2:raise ValueError("two legs required")
    result=quote_pair(*(SimpleNamespace(**l) for l in legs),opening,1)
    if result is None:raise ValueError("unfillable quote")
    return result["cash"]
def atomic(p,x):
    with tempfile.NamedTemporaryFile(mode="w",dir=p.parent,delete=False) as f:
        json.dump(x,f,indent=2);f.flush();os.fsync(f.fileno());name=f.name
    os.replace(name,p)
def run(state):
    root=state/"shadow_v27";root.mkdir(parents=True,exist_ok=True)
    inbox=root/"inbox";inbox.mkdir(exist_ok=True)
    ledger=state/"prospective_v26/ledger.jsonl"
    if protocol()!=json.loads((APP/"V26_PROTOCOL.json").read_text()):raise ValueError("frozen protocol changed")
    with (root/"runner.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        errors=[];applied=0;skipped=0
        # chronological filenames not relied upon for ordering of stages
        files=sorted(inbox.glob("*.json"))
        for typ in ("REGISTER","DECISION","ENTRY","SETTLEMENT"):
            for p in files:
                try:
                    r=read(p)
                    if r["type"]!=typ:continue
                    if r["protocol_sha256"]!=digest(protocol()):raise ValueError("wrong protocol")
                    eid=r["event_id"];ticker=r.get("ticker")
                    if ticker is not None and ticker not in protocol()["tickers"]:raise ValueError("invalid ticker")
                    _,events=replay(ledger.read_text().splitlines() if ledger.is_file() else [])
                    e=events.get(eid)
                    fields={"type":typ,"event_id":eid}
                    # Source is retained in inbox; archived hash is bound to actual bytes.
                    if typ=="REGISTER":
                        fields.update({k:r[k] for k in ("family","event_utc","entry_utc","exit_utc")})
                        fields["calendar_sha256"]=digest(r)
                        if e:
                            if any(e["register"].get(k)!=v for k,v in fields.items()):raise ValueError("conflicting duplicate register")
                            skipped+=1;continue
                        if r["source_status"]!="OWNER_VALIDATED_CALENDAR":raise ValueError("calendar not validated")
                    elif typ=="DECISION":
                        if not e:raise ValueError("unregistered event")
                        fields.update(ticker=ticker,decision=r["decision"],contracts=r["contracts"],source_sha256=digest(r))
                        if ticker in e["decision"]:
                            if any(e["decision"][ticker].get(k)!=v for k,v in fields.items()):raise ValueError("conflicting duplicate decision")
                            skipped+=1;continue
                        if r["source_status"]!="OWNER_VALIDATED_FROZEN_SELECTOR":raise ValueError("selector not validated")
                        if not time(e["register"]["event_utc"])<=time(r["asof_utc"])<=now():raise ValueError("bad signal time")
                    elif typ=="ENTRY":
                        if not e or ticker not in e["decision"]:raise ValueError("missing decision")
                        dec=e["decision"][ticker]
                        if dec["decision"]!="SHADOW":raise ValueError("not a shadow entry")
                        receipts=root/"entry_receipts";receipts.mkdir(exist_ok=True)
                        target=receipts/f"{eid}-{ticker}.json"
                        receipt=dict(decision_sha256=dec["source_sha256"],sha256=digest(r["quote"]))
                        if target.exists():
                            prior=read(target)
                            if any(prior.get(k)!=v for k,v in receipt.items()):raise ValueError("conflicting entry")
                            skipped+=1;continue
                        if r["source_status"]!="OWNER_VALIDATED_QUOTE_CAPTURE":raise ValueError("quotes not validated")
                        close=time(e["register"]["entry_utc"])
                        if not 0<=(now()-close).total_seconds()<=900:raise ValueError("entry not sealed in live window")
                        if -quote_pair_at(r["quote"],dec["contracts"],e["register"]["entry_utc"],True)<=0:raise ValueError("invalid debit")
                        atomic(target,{**receipt,"sealed_utc":now().isoformat()});applied+=1;continue
                    else:
                        if not e or ticker not in e["decision"]:raise ValueError("missing decision")
                        dec=e["decision"][ticker]
                        if dec["decision"]!="SHADOW":raise ValueError("not a shadow entry")
                        fields.update(ticker=ticker,source_sha256=digest(r))
                        if ticker in e["outcome"]:
                            if e["outcome"][ticker]["source_sha256"]!=fields["source_sha256"]:raise ValueError("conflicting duplicate settlement")
                            skipped+=1;continue
                        if r["source_status"]!="OWNER_VALIDATED_QUOTE_CAPTURE":raise ValueError("quotes not validated")
                        # Entry quote must be independently captured and sealed at entry, not supplied retrospectively.
                        entryfile=root/"entry_receipts"/f"{eid}-{ticker}.json"
                        entry=read(entryfile)
                        if not 0<=(time(entry["sealed_utc"])-time(e["register"]["entry_utc"])).total_seconds()<=900:raise ValueError("entry receipt not sealed in live window")
                        if entry["decision_sha256"]!=dec["source_sha256"]:raise ValueError("entry receipt mismatch")
                        if entry["sha256"]!=digest(r["entry"]):raise ValueError("entry capture mismatch")
                        debit=-quote_pair_at(r["entry"],dec["contracts"],e["register"]["entry_utc"],True)
                        if debit<=0:raise ValueError("invalid debit")
                        cash=quote_pair_at(r["exit"],dec["contracts"],e["register"]["exit_utc"],False)
                        fields.update(status="COMPLETED",risk=debit,pnl=cash-debit)
                    append(ledger,fields);applied+=1
                except Exception as exc:
                    # report only once for a malformed file per stage
                    errors.append(dict(file=p.name,stage=typ,error=str(exc)[:240]))
        result=dict(status="BLOCKED_INPUT" if errors else "WAITING_FOR_FEED" if not files else "INTAKE_PROCESSED",at=now().isoformat(),applied=applied,already_applied=skipped,errors=errors,forward=status(ledger),certified=0,provider_authenticity="NOT_CERTIFIED")
        atomic(root/"status.json",result);return result
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");x=a.parse_args();print(json.dumps(run(x.state),indent=2))
