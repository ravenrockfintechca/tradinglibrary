"""Live V31 acceptance; strict 64 row gate separated from model availability."""
import argparse,json,re,urllib.request,subprocess,sys
from pathlib import Path
def main():
    p=argparse.ArgumentParser();p.add_argument("--dashboard-url");p.add_argument("--model-url",default="http://127.0.0.1:11434/v1");p.add_argument("--model");p.add_argument("--confirm-local-model",action="store_true");p.add_argument("--require-rows",action="store_true");a=p.parse_args()
    ep=Path.home()/".ztrader-eventlab/notebook-sync/dashboard_endpoint.json";u=a.dashboard_url or json.loads(ep.read_text())["url"]
    if not re.fullmatch(r"http://127\.0\.0\.1:[0-9]{1,5}/",u):raise ValueError("literal loopback URL required")
    op=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with op.open(u,timeout=10) as r:t=re.search(r'name="zel-token" content="([^"]+)"',r.read().decode())[1]
    def api(name,obj):
        req=urllib.request.Request(u+"api/"+name,data=json.dumps(obj).encode(),headers={"Content-Type":"application/json","X-ZEL-Token":t})
        with op.open(req,timeout=120) as r:return json.load(r)
    x=api("v31",{});pit=api("pit-lookup",{"ticker":"AAPL","asof":"2025-01-01"});f=x["fundamentals"];c=x["chains"].get("chains",{})
    print(json.dumps({"v31_api":"PASS","fundamental_covered":f.get("covered_issuers",0),"rankable":f.get("rankable",0),"chain_status":{k:v["status"] for k,v in c.items()},"pit_aapl_2025":pit["status"]}),flush=True)
    cmd=[sys.executable,str(Path(__file__).with_name("accept_v30.py")),"--dashboard-url",u,"--model-url",a.model_url]
    if a.confirm_local_model and a.model:cmd+=["--confirm-local-model","--model",a.model]
    r=subprocess.run(cmd,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    print(r.stdout,end="",flush=True)
    parsed=[]
    for line in r.stdout.splitlines():
        try:parsed.append(json.loads(line))
        except (ValueError,TypeError):pass
    check=next((v for v in parsed if isinstance(v,dict) and "dashboard" in v),{})
    if a.require_rows and check.get("checked_rows")!=64:
        print(json.dumps({"row_gate":"FAIL","checked_rows":check.get("checked_rows"),"required":64}),flush=True);raise SystemExit(3)
    if a.require_rows:print(json.dumps({"row_gate":"PASS","checked_rows":64}),flush=True)
    raise SystemExit(r.returncode)
if __name__=="__main__":main()
