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
ASSETS=APP/"dashboard"
def safe_read(p):
    if not p.is_file():return {}
    if p.stat().st_size>30_000_000:raise ValueError("metadata too large")
    return json.loads(p.read_text())
def overview(state,sync_base):
    sync=safe_read(sync_base/"status.json");catalog=safe_read(state/"catalog.json")
    release=os.environ.get("EVENTLAB_RELEASE_SHA","manual checkout")
    return {"release":release,"sync":{k:sync.get(k) for k in ("status","commit","at","notebooks")},"restart_required":bool(sync.get("commit") and release!=sync["commit"]),"catalog":{k:catalog.get(k) for k in ("status","asof_jst","count","main_sha","qsi_sha")},"strategies":[{**asdict(s),"available":available(state,s),"summary_available":s.version in PINS,"source":"snapshot" if data_state(state,s).is_relative_to(APP/"snapshots") else "local" if available(state,s) else "missing"} for s in REGISTRY.values()],"forward":prospective_status(state/"prospective_v26/ledger.jsonl"),"shadow_v27":safe_read(state/"shadow_v27/status.json")}
def parse_params(body):
    p=dict(body.get("params",{}))
    if "tickers" in p:p["tickers"]=tuple(p["tickers"])
    if "families" in p:p["families"]=tuple(p["families"])
    return Params(**p)
def dispatch(state,sync_base,path,body):
    if path=="/api/overview":return overview(state,sync_base)
    if path=="/api/catalog":return catalog_search(state,str(body.get("query",""))[:200],limit=30)
    if path=="/api/models":return {"models":[m for m in models(body["url"]) if "cloud" not in m.lower()],"routing":"OWNER_VERIFICATION_REQUIRED"}
    if path=="/api/prospective":return {"protocol":protocol(),"forward":prospective_status(state/"prospective_v26/ledger.jsonl"),"shadow_v27":safe_read(state/"shadow_v27/status.json")}
    if path not in ("/api/evaluate","/api/copilot"):raise KeyError("unknown endpoint")
    sid=body["strategy"];p=parse_params(body)
    if path=="/api/evaluate":
        if not available(state,REGISTRY[sid]) and REGISTRY[sid].version in PINS:return summary(sid,p)
        r,q=evaluate(state,sid,p);v=verify(state,sid)
        cols=[k for k in ("event","ticker","family","entry","exit","risk","adjusted_pnl","unit_return") if k in q]
        rows=json.loads(q[cols].tail(100).to_json(orient="records"))
        curve=[{"date":str(d),"value":float(y)} for d,y in q.groupby("exit").adjusted_pnl.sum().sort_index().cumsum().items()]
        return {"result":r,"verification":v,"trades":rows,"curve":curve}
    if not available(state,REGISTRY[sid]) and REGISTRY[sid].version in PINS:
        a=summary(sid,p);b={"question":str(body.get("question",""))[:1000],**a,"boundary":"Archived aggregate only; no row-level evidence or prospective certification."}
        answer="固定历史报告 / RESEARCH_ONLY\n"+json.dumps({"metrics":a["result"]["metrics"],"verification":a["verification"],"note":a["result"]["note"]},ensure_ascii=False)
    else:
        b=evidence(state,sid,p,str(body.get("question",""))[:1000]);answer=explain(b)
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
            except (ValueError,KeyError,TypeError,FileNotFoundError) as e:self.send(400,{"error":str(e)[:350]})
            except Exception as e:self.send(503,{"error":type(e).__name__+": operation unavailable"})
    try:http=ThreadingHTTPServer(("127.0.0.1",port),Handler)
    except OSError as e:
        if e.errno!=errno.EADDRINUSE:raise
        http=ThreadingHTTPServer(("127.0.0.1",0),Handler)
    http.daemon_threads=True
    url=f"http://127.0.0.1:{http.server_port}/";print("Z_EVENT_LAB_DASHBOARD",url,flush=True)
    if open_browser:threading.Timer(.3,lambda:webbrowser.open(url)).start()
    try:http.serve_forever()
    except KeyboardInterrupt:pass
    finally:http.server_close()
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");p.add_argument("--sync-base",type=Path,default=Path.home()/".ztrader-eventlab/notebook-sync");p.add_argument("--port",type=int,default=8893);p.add_argument("--no-browser",action="store_true");a=p.parse_args()
    serve(a.state.resolve(),a.sync_base.resolve(),a.port,not a.no_browser)
