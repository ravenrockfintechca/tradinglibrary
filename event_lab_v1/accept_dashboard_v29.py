"""Owner-side live checks: record each failure and separate real model verification."""
import argparse,json,os,platform,re,urllib.request,urllib.error,subprocess,sys
from pathlib import Path
from cockpit_core import APP
def main():
    p=argparse.ArgumentParser();p.add_argument("--dashboard-url",default=None);p.add_argument("--model-url",default="http://127.0.0.1:11434/v1");p.add_argument("--model");p.add_argument("--confirm-local-model",action="store_true");p.add_argument("--expected-release");a=p.parse_args()
    if not a.dashboard_url:
        ep=Path.home()/".ztrader-eventlab/notebook-sync/dashboard_endpoint.json"
        if not ep.is_file():raise SystemExit("DASHBOARD_ENDPOINT_MISSING: start current release first")
        a.dashboard_url=json.loads(ep.read_text())["url"]
    if not re.fullmatch(r"http://127\.0\.0\.1:[0-9]{1,5}/",a.dashboard_url):raise ValueError("literal loopback URL required")
    op=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with op.open(a.dashboard_url,timeout=10) as r:html=r.read().decode()
    token=re.search(r'name="zel-token" content="([^"]+)"',html)[1]
    def api(name,body):
        req=urllib.request.Request(a.dashboard_url+"api/"+name,data=json.dumps(body).encode(),headers={"Content-Type":"application/json","X-ZEL-Token":token})
        try:
            with op.open(req,timeout=120) as r:return json.load(r)
        except urllib.error.HTTPError as e:
            raise ValueError(f"HTTP {e.code}: {e.read(1024).decode(errors='replace')}") from None
    o=api("overview",{});expected=a.expected_release
    if not expected and (APP.parent/"release.json").is_file():expected=json.loads((APP.parent/"release.json").read_text())["commit"]
    if expected and o["release"]!=expected:raise SystemExit(f"RESTART_REQUIRED running={o['release']} expected={expected}")
    checks=[];results=[]
    for s in o["strategies"]:
        try:
            r=api("evaluate",{"strategy":s["id"]});v=r["verification"]["status"];m=r["result"]["metrics"]
            if v not in ("CHECKED","ARCHIVED_REPORT_MATCH"):raise ValueError("unverified result "+v)
            checks.append(v);results.append(dict(strategy=s["id"],status=v,n=m["n"],net_pnl=m["net_pnl"]))
        except Exception as e:results.append(dict(strategy=s["id"],status="FAILED",error=str(e)[:500]))
    ok=len(o["strategies"])==64 and len(checks)==64
    print(json.dumps(dict(os=platform.system(),dashboard="LIVE_HTTP_PASS" if ok else "LIVE_HTTP_FAIL",release=o["release"],sync=o["sync"],restart_required=o["restart_required"],checked_rows=checks.count("CHECKED"),summary=checks.count("ARCHIVED_REPORT_MATCH"),failed=[r for r in results if r["status"]=="FAILED"],results=results),ensure_ascii=False),flush=True)
    if not ok:raise SystemExit(1)
    try:ids=api("models",{"url":a.model_url})["models"]
    except Exception as e:print(json.dumps(dict(model="BLOCKED",error=str(e),url=a.model_url)));raise SystemExit(2)
    print(json.dumps(dict(models=ids,status="DISCOVERY_ONLY")),flush=True)
    if not a.confirm_local_model or not a.model:return
    if a.model not in ids or "cloud" in a.model.lower():raise SystemExit("MODEL_NOT_CONFIRMED")
    subprocess.run([sys.executable,str(APP/"accept_copilot_v25.py"),"--model-url",a.model_url,"--model",a.model,"--confirm-local-model"],check=True)
    r=api("copilot",{"strategy":"25/DEBIT/BASE_H3","question":"Summarize verified results. Do not claim certified alpha.","use_model":True,"confirmed":True,"url":a.model_url,"model":a.model})
    if not r["answer"].strip():raise SystemExit("MODEL_EMPTY_RESPONSE")
    print(json.dumps(dict(dashboard_model="RESPONSE_RECEIVED",model=a.model,routing="OWNER_VERIFICATION_REQUIRED")),flush=True)
if __name__=="__main__":main()
