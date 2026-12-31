"""Optional existing Tradier real-time entitlement. No broker order API, no indicative feed."""
import argparse,datetime as dt,json,os,urllib.request,urllib.parse,re,hashlib
from pathlib import Path
from prospective_v26 import replay,protocol,digest,time,now
from shadow_v27 import read,atomic,quote_pair_at
from collector_v28 import publish,collect
PROVIDER="TRADIER_REALTIME"
def request(token,contracts):
    if len(contracts)!=2 or any(not re.fullmatch(r"[A-Z]{1,6}\d{6}[CP]\d{8}",c) for c in contracts):raise ValueError("OCC contracts required")
    url="https://api.tradier.com/v1/markets/quotes?"+urllib.parse.urlencode({"symbols":",".join(contracts)})
    req=urllib.request.Request(url,headers={"Authorization":"Bearer "+token,"Accept":"application/json"})
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs):raise ValueError("redirect blocked")
    with urllib.request.build_opener(NoRedirect()).open(req,timeout=10) as r:
        b=r.read(1_000_001)
    if len(b)>1_000_000:raise ValueError("quote response too large")
    return json.loads(b)
def normalize(raw,contracts,close,captured):
    records=raw["quotes"]["quote"];records=[records] if isinstance(records,dict) else records
    if len(records)!=2 or {r["symbol"] for r in records}!=set(contracts):raise ValueError("unexpected symbols")
    by={r["symbol"]:r for r in records};legs=[]
    # Frozen replay demands as-of close, not a guessed reconstruction from delayed ticks.
    for c in contracts:
        r=by[c]
        for k in ("bid_date","ask_date"):
            stamp=dt.datetime.fromtimestamp(r[k]/1000,dt.timezone.utc)
            if stamp!=close:raise ValueError("provider bid/ask timestamp does not establish exact close")
        legs.append(dict(contract_id=c,bid=r["bid"],ask=r["ask"],bid_size=r["bidsize"],ask_size=r["asksize"]))
    return dict(asof_utc=close.isoformat(),captured_utc=captured.isoformat(),legs=legs)
def run(state):
    root=state/"quotes_v29";root.mkdir(parents=True,exist_ok=True)
    out={"at":now().isoformat(),"status":"NO_APPROVED_REALTIME_PROVIDER","captured":0,"errors":[]}
    cfg=root/"provider.json";secret=root/"tradier.token"
    if not cfg.is_file() or not secret.is_file():atomic(root/"status.json",out);return out
    c=read(cfg)
    if c!={"provider":PROVIDER,"owner_confirmed_realtime_entitlement":True,"protocol_sha256":digest(protocol())} or secret.is_symlink() or secret.stat().st_mode&0o077:
        out["status"]="INVALID_PROVIDER_CONFIG";atomic(root/"status.json",out);return out
    token=secret.read_text().strip()
    if not token:raise ValueError("empty credential")
    # V28 owner approval is separate; never create its attestation automatically.
    bridge=state/"collector_v28/provider.json"
    if not bridge.is_file() or read(bridge)!={"provider":PROVIDER,"owner_confirmed":True,"protocol_sha256":digest(protocol())}:
        out["status"]="COLLECTOR_APPROVAL_REQUIRED";atomic(root/"status.json",out);return out
    ledger=state/"prospective_v26/ledger.jsonl";_,events=replay(ledger.read_text().splitlines() if ledger.is_file() else [])
    out["status"]="WAITING_FOR_REGISTERED_DECISION_OR_CLOSE"
    for eid,e in events.items():
        for t,d in e["decision"].items():
            if d["decision"]!="SHADOW" or t in e["outcome"]:continue
            for kind,k in (("ENTRY","entry_utc"),("SETTLEMENT","exit_utc")):
                close=time(e["register"][k]);delta=(now()-close).total_seconds()
                if not 0<=delta<=60:continue
                dest=state/"collector_v28/feed"/f"{eid}-{t}-{kind}.json"
                if dest.exists():continue
                try:
                    raw=request(token,d["contracts"]);captured=now()
                    witness={"raw":raw,"provider":PROVIDER,"captured_utc":captured.isoformat(),"event_id":eid,"ticker":t,"stage":kind}
                    publish(root/"raw"/(digest(witness)+".json"),witness)
                    q=normalize(raw,d["contracts"],close,captured)
                    quote_pair_at(q,d["contracts"],e["register"][k],kind=="ENTRY")
                    publish(dest,dict(provider=PROVIDER,event_id=eid,ticker=t,stage=kind,quote=q));out["captured"]+=1
                except Exception as ex:out["errors"].append({"event":eid,"ticker":t,"stage":kind,"error":type(ex).__name__})
    if out["errors"]:out["status"]="CAPTURE_BLOCKED"
    elif out["captured"]:out["status"]="CAPTURED";collect(state)
    atomic(root/"status.json",out);return out
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");a=p.parse_args();print(json.dumps(run(a.state),indent=2))
