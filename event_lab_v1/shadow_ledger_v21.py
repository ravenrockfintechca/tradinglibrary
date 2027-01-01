"""Separate replay and prospective ledgers; hash chain is tamper-evident, not immutable storage."""
import argparse,datetime as dt,fcntl,hashlib,json,os
from pathlib import Path
ZERO="0"*64
def canonical(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def make(previous,payload):
    r={"previous":previous,"payload":payload}
    return {**r,"hash":hashlib.sha256(canonical(r)).hexdigest()}
def verify(lines,mode):
    prev=ZERO;signals={};settled=set()
    for line in lines:
        r=json.loads(line);p=r["payload"];kind=p["type"];i=p["id"]
        if r!=make(prev,p) or not kind.startswith(mode+"_"):raise ValueError("hash/mode")
        if kind==mode+"_SIGNAL":
            if i in signals or any(k in p for k in ("pnl","y","outcome")):raise ValueError("duplicate/outcome signal")
            signals[i]=p
        elif kind==mode+"_SETTLEMENT":
            if i not in signals or i in settled:raise ValueError("invalid settlement")
            if mode=="FORWARD" and dt.datetime.fromisoformat(p["recorded_utc"])<dt.datetime.fromisoformat(signals[i]["planned_exit_utc"]):raise ValueError("early settlement")
            settled.add(i)
        else:raise ValueError("type")
        prev=r["hash"]
    return prev,signals,settled
def append_forward(path,p):
    p=dict(p);now=dt.datetime.now(dt.timezone.utc);p["recorded_utc"]=now.isoformat()
    if p["type"]=="FORWARD_SIGNAL":
        for k in ("model_sha256","source_sha256"):
            if len(p[k])!=64 or any(c not in "0123456789abcdef" for c in p[k]):raise ValueError("bad digest")
        if not now<dt.datetime.fromisoformat(p["planned_entry_utc"])<dt.datetime.fromisoformat(p["planned_exit_utc"]):raise ValueError("not prospective")
        if not p["contracts"]:raise ValueError("contracts required")
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("a+") as f:
        fcntl.flock(f,fcntl.LOCK_EX);f.seek(0);lines=f.readlines();prev,_,_=verify(lines,"FORWARD")
        line=canonical(make(prev,p)).decode()+"\n";verify(lines+[line],"FORWARD")
        f.seek(0,2);f.write(line);f.flush();os.fsync(f.fileno())
def replay(path,payloads):
    prev=ZERO
    with path.open("w") as f:
        for p in payloads:
            r=make(prev,p);f.write(canonical(r).decode()+"\n");prev=r["hash"]
    with path.open() as f:_,s,t=verify(f,"HISTORY")
    return {"signals":len(s),"settled":len(t),"head":prev}
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("path",type=Path);a.add_argument("--append",type=Path);a.add_argument("--mode",choices=["FORWARD","HISTORY"],default="FORWARD");b=a.parse_args()
    if b.append:
        if b.mode!="FORWARD":raise ValueError("forward only")
        append_forward(b.path,json.loads(b.append.read_text()))
    with b.path.open() as f:h,s,t=verify(f,b.mode)
    print(json.dumps({"head":h,"signals":len(s),"settled":len(t)}))
