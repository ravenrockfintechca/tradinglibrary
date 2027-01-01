"""Freeze a prospective shadow protocol, never treat historical replay as new evidence."""
import argparse, datetime as dt, hashlib, json, math, os, fcntl
from pathlib import Path
from shadow_ledger_v21 import canonical,make,ZERO
from cockpit_core import APP,Params,evaluate,verify
TICKERS=("SPY","QQQ","IWM")
CANDIDATES={"CALENDAR":{"families":["CPI","NFP"],"sid":"25/CALENDAR/BASE_H3"},"DEBIT":{"families":["FOMC","ECB"],"sid":"25/DEBIT/BASE_H3"}}
LOOKS=(20,40,60); ALPHA=.05
def digest(x):return hashlib.sha256(canonical(x)).hexdigest()
def now():return dt.datetime.now(dt.timezone.utc)
def time(s):
    t=dt.datetime.fromisoformat(s)
    if t.tzinfo is None:raise ValueError("timezone required")
    return t.astimezone(dt.timezone.utc)
def protocol():
    e=json.loads((APP/"V25_EVIDENCE.json").read_text())
    return dict(version="2.6",freeze_date="2026-12-31",not_before="2027-01-01T00:00:00+09:00",historical_release="c3bd99e74dd3a39e7bf984fbd774092a14a35c3a",historical_hashes=e["snapshot_sha256"],policy_code_sha256={n:hashlib.sha256((APP/n).read_bytes()).hexdigest() for n in ("execution_v23.py","replay_v24.py","qualify_v24.py","qualify_v25.py","prospective_v26.py")},candidates=CANDIDATES,tickers=list(TICKERS),looks=list(LOOKS),alpha=ALPHA,rule="V24/V25 DEPTH E1_H3; next-session EOD entry, third session after entry EOD exit, quote cross + frozen V23 fee/slippage; no trade on unavailable or invalid input; pre-register all 3 assets per event date; no live orders",score="per-date mean of clipped [-1,1] net PnL/debit; no entry=0, unresolved=-1 stress, not realized or risk bound; screening only, not expected raw PnL certification",assumptions="Hoeffding bound conditional on independent bounded date scores or martingale conditional null; dependence/coverage, trusted timestamps and provider evidence require review; no automatic certification")
def historical():
    out={}
    for kind,c in CANDIDATES.items():
        sid=c["sid"];s=APP/"snapshots/v25"
        if verify(s,sid)["status"]!="CHECKED":raise ValueError("historical evidence mismatch")
        r,_=evaluate(s,sid,Params(start="2019-01-01"));recent,_=evaluate(s,sid,Params())
        out[kind]={"full":r["metrics"],"recent":recent["metrics"],"label":"HISTORICAL_REPLAY_NOT_PROSPECTIVE"}
    return out
def check_digest(x):
    if not isinstance(x,str) or len(x)!=64 or any(c not in "0123456789abcdef" for c in x):raise ValueError("bad sha256")
def replay(lines):
    p=protocol();ph=digest(p);head=ZERO;events={};last=None
    for line in lines:
        r=json.loads(line);v=r["payload"]
        if r!=make(head,v) or v["protocol_sha256"]!=ph:raise ValueError("chain or protocol mismatch")
        t=time(v["recorded_utc"])
        if last and t<last:raise ValueError("nonmonotonic record time")
        last=t;typ=v["type"];eid=v["event_id"]
        if typ=="REGISTER":
            if set(v)!={"type","event_id","family","event_utc","entry_utc","exit_utc","calendar_sha256","recorded_utc","protocol_sha256"}:raise ValueError("register schema")
            event,entry,exit=map(time,(v["event_utc"],v["entry_utc"],v["exit_utc"]))
            if eid!=event.date().isoformat() or eid in events or not time(p["not_before"])<=t<event<entry<exit:raise ValueError("not prospective or duplicate event date")
            check_digest(v["calendar_sha256"])
            kinds=[k for k,c in CANDIDATES.items() if v["family"] in c["families"]]
            if len(kinds)!=1:raise ValueError("unsupported family")
            events[eid]={"register":v,"kind":kinds[0],"decision":{},"outcome":{}}
        elif typ=="DECISION":
            if set(v)!={"type","event_id","ticker","decision","contracts","source_sha256","recorded_utc","protocol_sha256"}:raise ValueError("decision schema")
            e=events[eid];ticker=v["ticker"];a=e["register"]
            if ticker not in TICKERS or ticker in e["decision"] or not time(a["event_utc"])<=t<time(a["entry_utc"]):raise ValueError("late or duplicate decision")
            if v["decision"] not in ("SHADOW","NO_ENTRY") or not isinstance(v["contracts"],list) or (v["decision"]=="SHADOW" and (len(v["contracts"])!=2 or not all(isinstance(c,str) and c for c in v["contracts"]))) or (v["decision"]=="NO_ENTRY" and v["contracts"]):raise ValueError("bad decision")
            check_digest(v["source_sha256"]);e["decision"][ticker]=v
        elif typ=="SETTLEMENT":
            if set(v)!={"type","event_id","ticker","status","risk","pnl","source_sha256","recorded_utc","protocol_sha256"}:raise ValueError("settlement schema")
            e=events[eid];ticker=v["ticker"];d=e["decision"][ticker]
            if ticker in e["outcome"] or t<time(e["register"]["exit_utc"]) or d["decision"]!="SHADOW":raise ValueError("early/duplicate settlement")
            if v["status"] not in ("COMPLETED","UNRESOLVED_EXIT") or not isinstance(v["risk"],(int,float)) or not math.isfinite(v["risk"]) or v["risk"]<=0:raise ValueError("bad settlement")
            if v["status"]=="COMPLETED" and (not isinstance(v["pnl"],(int,float)) or not math.isfinite(v["pnl"])):raise ValueError("bad pnl")
            if v["status"]=="UNRESOLVED_EXIT" and v["pnl"] is not None:raise ValueError("unresolved pnl must be null")
            check_digest(v["source_sha256"]);e["outcome"][ticker]=v
        else:raise ValueError("unknown record")
        head=r["hash"]
    return head,events
def append(path,payload):
    payload=dict(payload)
    if "recorded_utc" in payload or "protocol_sha256" in payload:raise ValueError("cannot supply own timestamp or protocol")
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("a+") as f:
        fcntl.flock(f,fcntl.LOCK_EX);f.seek(0);lines=f.readlines();head,_=replay(lines)
        payload.update(recorded_utc=now().isoformat(),protocol_sha256=digest(protocol()))
        line=canonical(make(head,payload)).decode()+"\n";replay(lines+[line]);f.seek(0,2);f.write(line);f.flush();os.fsync(f.fileno())
def status(path):
    head,events=replay(path.read_text().splitlines() if path.is_file() else [])
    groups={k:[] for k in CANDIDATES};blocked=set()
    for eid,e in sorted(events.items()):
        k=e["kind"];d=e["decision"];o=e["outcome"]
        if k in blocked:continue
        if any(t not in d or (d[t]["decision"]=="SHADOW" and t not in o) for t in TICKERS):blocked.add(k);continue
        vals=[0. if d[t]["decision"]=="NO_ENTRY" else -1. if o[t]["status"]=="UNRESOLVED_EXIT" else max(-1.,min(1.,o[t]["pnl"]/o[t]["risk"])) for t in TICKERS]
        groups[k].append(sum(vals)/3)
    results={}
    for k,vals in groups.items():
        looks=[]
        for n in LOOKS:
            if len(vals)>=n:
                m=sum(vals[:n])/n;radius=math.sqrt(2*math.log(len(CANDIDATES)*len(LOOKS)/ALPHA)/n)
                looks.append(dict(n=n,mean=m,lower=m-radius,screen_pass=m-radius>0))
        results[k]=dict(closed_prefix=len(vals),blocked_by_incomplete=k in blocked,looks=looks,certification="NOT_CERTIFIED")
    return dict(protocol_sha256=digest(protocol()),ledger_head=head,registered=len(events),results=results,status="NO_PROSPECTIVE_DATA" if not events else "RESEARCH_ONLY",historical_data_is_not_forward=True)
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");a.add_argument("--append",type=Path);a.add_argument("--historical",action="store_true");x=a.parse_args()
    path=x.state/"prospective_v26"/"ledger.jsonl"
    if x.append:append(path,json.loads(x.append.read_text()))
    print(json.dumps({"protocol":protocol(),"forward":status(path),**({"historical":historical()} if x.historical else {})},ensure_ascii=False,indent=2))
