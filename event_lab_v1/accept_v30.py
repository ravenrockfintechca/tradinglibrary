"""Owner acceptance on live dashboard; reuse V29 64-strategy and model checks."""
import argparse,json,re,urllib.request,subprocess,sys
from pathlib import Path
def main():
    p=argparse.ArgumentParser();p.add_argument("--dashboard-url");p.add_argument("--model-url",default="http://127.0.0.1:11434/v1");p.add_argument("--model");p.add_argument("--confirm-local-model",action="store_true");a=p.parse_args()
    endpoint=Path.home()/".ztrader-eventlab/notebook-sync/dashboard_endpoint.json"
    u=a.dashboard_url or json.loads(endpoint.read_text())["url"]
    if not re.fullmatch(r"http://127\.0\.0\.1:[0-9]{1,5}/",u):raise ValueError("literal loopback URL required")
    op=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with op.open(u,timeout=10) as r:t=re.search(r'name="zel-token" content="([^"]+)"',r.read().decode())[1]
    def api(name,obj):
        req=urllib.request.Request(u+"api/"+name,data=json.dumps(obj).encode(),headers={"Content-Type":"application/json","X-ZEL-Token":t})
        with op.open(req,timeout=90) as r:return json.load(r)
    x=api("multiasset",{});e=api("equity-search",{"query":"AAPL"});q=api("alpha",{})
    print(json.dumps({"v30_api":"PASS","scan":{k:v.get("status") for k,v in x["scan"].items() if isinstance(v,dict)},"AAPL_matches":e["total"],"certified":q["certified_count"],"carry":x["carry"].get("status","NOT_RUN")}),flush=True)
    cmd=[sys.executable,str(Path(__file__).resolve().parent/"accept_dashboard_v29.py"),"--dashboard-url",u,"--model-url",a.model_url]
    if a.confirm_local_model and a.model:cmd+=["--confirm-local-model","--model",a.model]
    raise SystemExit(subprocess.run(cmd).returncode)
if __name__=="__main__":main()
