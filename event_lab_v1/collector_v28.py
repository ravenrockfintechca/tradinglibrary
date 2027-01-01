"""Owner-approved file bridge for contemporaneous quote capture, not a market data vendor.
No records synthesized, no network or order execution. V27 remains the ledger authority.
"""
import argparse,json,os,fcntl,tempfile
from pathlib import Path
from prospective_v26 import replay,protocol,digest,time,now
from shadow_v27 import read,atomic,quote_pair_at,run as intake
def publish(path,record):
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():
        if read(path)!=record:raise ValueError("conflicting existing inbox message")
        return False
    with tempfile.TemporaryDirectory(dir=path.parent) as td:
        p=Path(td)/"message";p.write_text(json.dumps(record,allow_nan=False))
        try:os.link(p,path)
        except FileExistsError:
            if read(path)!=record:raise ValueError("conflicting concurrent message")
            return False
    return True
def collect(state):
    root=state/"collector_v28";root.mkdir(parents=True,exist_ok=True)
    with (root/"collector.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        cfg=root/"provider.json";out={"at":now().isoformat(),"status":"NO_APPROVED_PROVIDER","emitted":0,"errors":[],"provider_authenticity":"OWNER_ATTESTED_NOT_INDEPENDENTLY_CERTIFIED"}
        if not cfg.is_file():atomic(root/"status.json",out);return out
        c=read(cfg)
        if set(c)!={"provider","owner_confirmed","protocol_sha256"} or c["owner_confirmed"] is not True or not isinstance(c["provider"],str) or not c["provider"].strip() or c["protocol_sha256"]!=digest(protocol()):
            out["status"]="INVALID_PROVIDER_CONFIG";atomic(root/"status.json",out);return out
        ledger=state/"prospective_v26/ledger.jsonl";_,events=replay(ledger.read_text().splitlines() if ledger.is_file() else [])
        inbox=state/"shadow_v27/inbox";feed=root/"feed";feed.mkdir(exist_ok=True)
        out["status"]="WAITING_FOR_REGISTERED_DECISION_OR_CAPTURE"
        for eid,e in events.items():
            for ticker,d in e["decision"].items():
                if d["decision"]!="SHADOW" or ticker in e["outcome"]:continue
                reg=e["register"]
                for kind,key in (("ENTRY","entry_utc"),("SETTLEMENT","exit_utc")):
                    dt=time(reg[key]);delta=(now()-dt).total_seconds()
                    if not 0<=delta<=900:continue
                    f=feed/f"{eid}-{ticker}-{kind}.json"
                    if not f.is_file():continue
                    try:
                        src=read(f)
                        if set(src)!={"provider","event_id","ticker","stage","quote"} or (src["provider"],src["event_id"],src["ticker"],src["stage"])!=(c["provider"],eid,ticker,kind):raise ValueError("provider capture identity mismatch")
                        quote=src["quote"];quote_pair_at(quote,d["contracts"],reg[key],kind=="ENTRY")
                        msg=dict(type=kind,event_id=eid,ticker=ticker,protocol_sha256=digest(protocol()),source_status="OWNER_VALIDATED_QUOTE_CAPTURE",provider=c["provider"],raw_sha256=digest(src))
                        if kind=="ENTRY":msg["quote"]=quote
                        else:
                            entry=read(inbox/f"v28-{eid}-{ticker}-ENTRY.json")
                            receipt=read(state/"shadow_v27/entry_receipts"/f"{eid}-{ticker}.json")
                            if receipt["sha256"]!=digest(entry["quote"]):raise ValueError("sealed entry mismatch")
                            msg.update(entry=entry["quote"],exit=quote)
                        if publish(inbox/f"v28-{eid}-{ticker}-{kind}.json",msg):out["emitted"]+=1
                    except Exception as ex:out["errors"].append({"event":eid,"ticker":ticker,"stage":kind,"error":str(ex)[:180]})
        if out["errors"]:out["status"]="INPUT_BLOCKED"
        elif out["emitted"]:out["status"]="CAPTURE_FORWARDED"
        atomic(root/"status.json",out)
    # Invokes the same locked intake; no second ledger or policy.
    if out["emitted"]:out["intake"]=intake(state)
    return out
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");a=p.parse_args();print(json.dumps(collect(a.state),indent=2))
