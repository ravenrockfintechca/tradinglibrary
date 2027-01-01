"""Local-only, no-install dashboard. Reuses cockpit core; no live orders or writes."""
import argparse,errno,json,os,secrets,threading,webbrowser
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit
from dataclasses import asdict
from cockpit_core import APP,REGISTRY,Params,available,data_state,evaluate,verify,catalog_search
from cockpit_copilot import evidence,explain,models,ask_local
from prospective_v26 import status as prospective_status,protocol
from historical_v27 import summary, PINS
from rows_v28 import route
from integrity_v28 import output_pins
from cockpit_core import sha
from shadow_v27 import atomic
from alpha_v30 import status as alpha_audit
ASSETS=APP/"dashboard"
LIFECYCLE_LOCK=threading.Lock()
def safe_read(p):
    if not p.is_file():return {}
    if p.stat().st_size>30_000_000:raise ValueError("metadata too large")
    return json.loads(p.read_text())
def strategy_state(state,s):
    if s.version not in PINS:
        checked=verify(APP/f"snapshots/v{s.version}",s.id)["status"]=="CHECKED"
        return {**asdict(s),"available":checked,"summary_available":False,"source":"snapshot" if checked else "missing"}
    pins=output_pins(s.version);base=state/f"backtest_v{s.version}"
    names=[f"{t}_{k}.csv" for t in ("SPY","QQQ","IWM") for k in ("trades","audit")] if s.legacy else ["selections.csv"]
    checked=all(n in pins and (base/n).is_file() and not (base/n).is_symlink() and sha(base/n)==pins[n] for n in names)
    return {**asdict(s),"available":checked,"summary_available":True,"source":"local" if checked else "archived_report"}
def overview(state,sync_base):
    sync=safe_read(sync_base/"status.json");catalog=safe_read(state/"catalog.json")
    release=os.environ.get("EVENTLAB_RELEASE_SHA","manual checkout")
    from data_gate_v331 import current_data,effective_gate
    ds=current_data(state,safe_read(state/"data-sync-v311.json"),release)
    accepted=effective_gate(ds,{k:v for k,v in safe_read(state/"accept-data-v311.json").items() if k!="results"},release)
    return {"release":release,"sync":{k:sync.get(k) for k in ("status","commit","at","notebooks")},"restart_required":bool(sync.get("commit") and release!=sync["commit"]),"data_sync":ds,"remote_auth":{k:v for k,v in safe_read(state/"data-remote-v312.json").items() if k in ("status","transport","checked_at","commit")},"data_acceptance":accepted,"catalog":{k:catalog.get(k) for k in ("status","asof_jst","count","main_sha","qsi_sha")},"strategies":[strategy_state(state,s) for s in REGISTRY.values()],"forward":prospective_status(state/"prospective_v26/ledger.jsonl"),"shadow_v27":safe_read(state/"shadow_v27/status.json"),"collector_v28":safe_read(state/"collector_v28/status.json")}
def parse_params(body):
    p=dict(body.get("params",{}))
    if "tickers" in p:p["tickers"]=tuple(p["tickers"])
    if "families" in p:p["families"]=tuple(p["families"])
    return Params(**p)
def dispatch(state,sync_base,path,body):
    if path=="/api/overview":return overview(state,sync_base)
    if path=="/api/lifecycle-run":
        from lifecycle_v34 import run
        if not LIFECYCLE_LOCK.acquire(blocking=False):raise ValueError("lifecycle job already running")
        try:return run(state,body["strategy"],body["grid"])
        finally:LIFECYCLE_LOCK.release()
    if path=="/api/lifecycle-paper":
        from lifecycle_v34 import paper_rehearsal
        return paper_rehearsal(state,body["run_id"],body["profile"],body["account"],body.get("confirmed"),os.environ.get("EVENTLAB_RELEASE_SHA","manual checkout"))
    if path=="/api/ide-list":
        from strategy_ide_v33 import list_revisions,TEMPLATE,PHASES
        return {"revisions":list_revisions(state),"template":TEMPLATE,"phases":PHASES,"sync":safe_read(state/"strategy-ide-v33/sync.json"),"broker":safe_read(state/"strategy-ide-v33/paper.json"),"coding":safe_read(state/"strategy-ide-v33/coding.json")}
    if path=="/api/ide-run":
        from strategy_ide_v33 import simulate,record
        return record(state,simulate(state,body["strategy"],body["phase"]))
    if path=="/api/ide-save":
        from strategy_ide_v33 import store,simulate
        r=simulate(state,body["strategy"],"development")
        sid,_=store(state,body["strategy"])
        if body.get("publish") is True:
            from strategy_git_v33 import queue,sync
            queue(state,body["strategy"]);status=sync(state)
        else:status={"status":"LOCAL_ONLY"}
        return {"id":sid,"git":status,"development":r["metrics"]}
    if path=="/api/ide-sync":
        from strategy_git_v33 import sync
        return sync(state)
    if path=="/api/ide-coding":
        from coding_copilot_v33 import propose,challenge
        if body.get("challenge") is True:
            r=challenge(body["url"],body["model"],body.get("confirmed"))
            (state/"strategy-ide-v33").mkdir(parents=True,exist_ok=True)
            atomic(state/"strategy-ide-v33/coding.json",{k:v for k,v in r.items() if k!="source"})
            return r
        return propose(body["url"],body["model"],body["question"],body["source"],body.get("confirmed"))
    if path=="/api/paper-accept":
        from broker_v32 import paper_probe
        r=paper_probe(body["profile"],body["account"],body.get("confirmed"))
        (state/"strategy-ide-v33").mkdir(parents=True,exist_ok=True)
        atomic(state/"strategy-ide-v33/paper.json",r)
        return r

    if path=="/api/runtime-audit":return safe_read(state/"runtime-audit-v313.json") or {"status":"NOT_RUN"}
    if path=="/api/broker-probe":
        from broker_v32 import probe
        return probe(body.get("profile"))
    if path=="/api/strategy-draft":
        from cockpit_core import save_preset
        if set(body)!={"strategy","params"} or not isinstance(body["params"],dict):raise ValueError("invalid draft")
        sid=body["strategy"];p=parse_params(body);p.validate()
        # Reuse the verified route; never execute browser-supplied code.
        r,q,v=route(state,sid,p)
        if v.get("status")!="CHECKED":raise ValueError("row evidence required")
        dest=save_preset(state,{"strategy":r["strategy"],"params":asdict(p),"result":r,"verification":v,"qualification":"RESEARCH_ONLY"})
        return {"status":"SAVED_RESEARCH_DRAFT","id":Path(dest).name,"metrics":r["metrics"],"verification":v["status"]}
    if path=="/api/pit-lookup":
        import sqlite3,datetime
        from fundamentals_v31 import pit
        ticker=str(body.get("ticker","")).upper();asof=str(body.get("asof",""))
        if not ticker or len(ticker)>15 or datetime.date.fromisoformat(asof)>datetime.datetime.now(datetime.timezone.utc).date():raise ValueError("invalid PIT request")
        u=safe_read(state/"multiasset_v30/universe.json");match=next((r for r in u.get("rows",[]) if r["ticker"]==ticker),None)
        dbpath=state/"fundamentals_v31/facts.sqlite"
        if not match or not dbpath.is_file():return {"status":"UNAVAILABLE"}
        db=sqlite3.connect(dbpath.resolve().as_uri()+"?mode=ro",uri=True)
        try:r=pit(db,int(match["cik"]),asof)
        finally:db.close()
        return {"status":"AVAILABLE" if r else "UNAVAILABLE","ticker":ticker,"fact":r}
    if path=="/api/v31":
        f=safe_read(state/"fundamentals_v31/latest.json");q=str(body.get("query",""))[:100].casefold();rows=f.get("rows",[])
        chosen=[r for r in rows if q in (str(r.get("ticker",""))+" "+str(r.get("name",""))).casefold()]
        f={**f,"rows":chosen[:100],"matched":len(chosen)}
        return {"fundamentals":f,"chains":safe_read(state/"chains_v31/latest.json"),"pilot":safe_read(state/"fundamentals_v31/pilot.json"),"integrity":safe_read(state/"integrity-v30.json")}
    if path=="/api/multiasset":
        root=state/"multiasset_v30";x=safe_read(root/"latest.json")
        return {"scan":x,"carry":safe_read(root/"carry.json")}
    if path=="/api/equity-search":
        root=state/"multiasset_v30";u=safe_read(root/"universe.json");query=str(body.get("query",""))[:100].casefold()
        rows=[r for r in u.get("rows",[]) if query in (str(r.get("ticker",""))+" "+str(r.get("name",""))).casefold()]
        offset=int(body.get("offset",0))
        if not 0<=offset<=100000:raise ValueError("invalid offset")
        events=safe_read(root/"equity_events.json") or []
        event_rows=[r for r in events if not query or query in (str(r.get("company",""))+" "+" ".join(r.get("tickers",[]))).casefold()]
        return {"total":len(rows),"offset":offset,"rows":rows[offset:offset+100],"event_total":len(event_rows),"events":event_rows[:100],"source":u.get("source")}
    if path=="/api/radar":return safe_read(state/"radar_v29/latest.json") or {"status":"NOT_SCANNED"}
    if path=="/api/alpha":return alpha_audit(state)
    if path=="/api/quotes":return safe_read(state/"quotes_v29/status.json") or {"status":"NOT_CONFIGURED"}
    if path=="/api/catalog":return catalog_search(state,str(body.get("query",""))[:200],limit=30)
    if path=="/api/models":return {"models":[m for m in models(body["url"]) if "cloud" not in m.lower()],"routing":"OWNER_VERIFICATION_REQUIRED"}
    if path=="/api/prospective":return {"protocol":protocol(),"forward":prospective_status(state/"prospective_v26/ledger.jsonl"),"shadow_v27":safe_read(state/"shadow_v27/status.json")}
    if path not in ("/api/evaluate","/api/copilot"):raise KeyError("unknown endpoint")
    sid=body["strategy"];p=parse_params(body)
    if path=="/api/evaluate":
        try:r,q,v=route(state,sid,p)
        except (ValueError,KeyError,TypeError,FileNotFoundError) as exc:
            if REGISTRY[sid].version not in PINS:raise
            a=summary(sid,p);a["verification"]["local_row_status"]="UNAVAILABLE_OR_UNVERIFIED";a["verification"]["local_row_reason"]=str(exc)[:180];return a
        cols=[k for k in ("event","ticker","family","entry","exit","risk","adjusted_pnl","unit_return") if k in q]
        rows=json.loads(q[cols].tail(100).to_json(orient="records"))
        curve=[{"date":str(d),"value":float(y)} for d,y in q.groupby("exit").adjusted_pnl.sum().sort_index().cumsum().items()]
        return {"result":r,"verification":v,"trades":rows,"curve":curve}
    try:
        r,q,v=route(state,sid,p)
        b={"question":str(body.get("question",""))[:1000],"result":r,"verification":v,"boundary":"Research only; no orders, no certified alpha."}
        answer="历史核验 / RESEARCH_ONLY / SHA256\n"+json.dumps(b,ensure_ascii=False)
    except (ValueError,KeyError,TypeError,FileNotFoundError) as exc:
        if REGISTRY[sid].version not in PINS:raise
        a=summary(sid,p);b={"question":str(body.get("question",""))[:1000],**a,"boundary":"Archived aggregate only; no row-level evidence or prospective certification."}
        answer="固定历史报告 / RESEARCH_ONLY\n"+json.dumps({"metrics":a["result"]["metrics"],"verification":a["verification"],"note":a["result"]["note"]},ensure_ascii=False)
    if body.get("use_model") is True:
        if body.get("confirmed") is not True or "cloud" in str(body.get("model","")).lower():raise ValueError("Confirm existing self-hosted model route first")
        return {"evidence":answer,"answer":ask_local(body["url"],body["model"],b),"mode":"LOCAL_RESPONSE_UNVERIFIED_ROUTE"}
    return {"evidence":answer,"answer":"","mode":"DETERMINISTIC_EVIDENCE"}
def serve(state,sync_base,port=8893,open_browser=True):
    token=secrets.token_urlsafe(32)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,fmt,*a):pass
        def send(self,status,data,mime="application/json"):
            if not isinstance(data,bytes):data=json.dumps(data,ensure_ascii=False,allow_nan=False).encode()
            self.send_response(status);self.send_header("Content-Type",mime);self.send_header("Content-Length",str(len(data)))
            self.send_header("Cache-Control","no-store");self.send_header("X-Content-Type-Options","nosniff");self.send_header("Referrer-Policy","no-referrer");self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'");self.end_headers();self.wfile.write(data)
        def host_ok(self):return self.headers.get("Host")==f"127.0.0.1:{self.server.server_port}"
        def do_GET(self):
            if not self.host_ok():return self.send(403,{"error":"invalid host"})
            path=urlsplit(self.path).path
            files={"/":("index.html","text/html; charset=utf-8"),"/app.js":("app.js","text/javascript; charset=utf-8"),"/style.css":("style.css","text/css; charset=utf-8")}
            if path not in files:return self.send(404,{"error":"not found"})
            n,m=files[path];data=(ASSETS/n).read_bytes()
            if path=="/":data=data.replace(b"__DASH_TOKEN__",token.encode())
            self.send(200,data,m)
        def do_POST(self):
            if not self.host_ok() or self.headers.get("X-ZEL-Token")!=token or self.headers.get("Origin",f"http://127.0.0.1:{self.server.server_port}")!=f"http://127.0.0.1:{self.server.server_port}":return self.send(403,{"error":"invalid local session"})
            try:
                n=int(self.headers.get("Content-Length","0"))
                if not 0<n<=65536 or self.headers.get("Content-Type","").split(";")[0]!="application/json":raise ValueError("invalid body")
                body=json.loads(self.rfile.read(n));self.send(200,dispatch(state,sync_base,urlsplit(self.path).path,body))
            except (ValueError,KeyError,TypeError,FileNotFoundError,SyntaxError,ArithmeticError) as e:self.send(400,{"error":str(e)[:350]})
            except Exception as e:self.send(503,{"error":type(e).__name__+": operation unavailable"})
    try:http=ThreadingHTTPServer(("127.0.0.1",port),Handler)
    except OSError as e:
        if e.errno!=errno.EADDRINUSE:raise
        http=ThreadingHTTPServer(("127.0.0.1",0),Handler)
    http.daemon_threads=True
    url=f"http://127.0.0.1:{http.server_port}/";sync_base.mkdir(parents=True,exist_ok=True);atomic(sync_base/"dashboard_endpoint.json",{"url":url,"release":os.environ.get("EVENTLAB_RELEASE_SHA","manual checkout"),"pid":os.getpid()});print("Z_EVENT_LAB_DASHBOARD",url,flush=True)
    if open_browser:threading.Timer(.3,lambda:webbrowser.open(url)).start()
    try:http.serve_forever()
    except KeyboardInterrupt:pass
    finally:http.server_close()
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");p.add_argument("--sync-base",type=Path,default=Path.home()/".ztrader-eventlab/notebook-sync");p.add_argument("--port",type=int,default=8893);p.add_argument("--no-browser",action="store_true");a=p.parse_args()
    serve(a.state.resolve(),a.sync_base.resolve(),a.port,not a.no_browser)
