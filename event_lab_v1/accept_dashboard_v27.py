"""Owner-side live Dashboard and real model acceptance, independent of notebook cells."""
import argparse,json,re,urllib.request,subprocess,sys,platform
from pathlib import Path
from cockpit_core import APP
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--dashboard-url",default="http://127.0.0.1:8893/")
    p.add_argument("--model-url",default="http://127.0.0.1:11434/v1")
    p.add_argument("--model");p.add_argument("--confirm-local-model",action="store_true")
    a=p.parse_args()
    if not re.fullmatch(r"http://127\.0\.0\.1:[0-9]{1,5}/",a.dashboard_url):raise ValueError("literal loopback URL required")
    op=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with op.open(a.dashboard_url,timeout=10) as r:html=r.read().decode()
    token=re.search(r'name="zel-token" content="([^"]+)"',html)[1]
    def api(name,body):
        req=urllib.request.Request(a.dashboard_url+"api/"+name,data=json.dumps(body).encode(),headers={"Content-Type":"application/json","X-ZEL-Token":token})
        with op.open(req,timeout=120) as r:return json.load(r)
    o=api("overview",{});assert len(o["strategies"])==64
    checked=0;summary=0;unverified=0
    for s in o["strategies"]:
        r=api("evaluate",{"strategy":s["id"]})
        v=r["verification"]["status"]
        checked+=v=="CHECKED";summary+=v=="ARCHIVED_REPORT_MATCH";unverified+=v not in ("CHECKED","ARCHIVED_REPORT_MATCH")
    print(json.dumps(dict(os=platform.system(),dashboard="LIVE_HTTP_PASS",registered=64,checked_rows=checked,summary=summary,unverified=unverified,release=o["release"],sync=o["sync"],restart_required=o["restart_required"],safari_visual="OWNER_CONFIRMATION_REQUIRED")),flush=True)
    try:ids=api("models",{"url":a.model_url})["models"]
    except Exception as e:
        print(json.dumps({"status":"MODEL_BLOCKED","error":str(e),"model_url":a.model_url}));raise SystemExit(2)
    print(json.dumps({"models":ids,"status":"DISCOVERY_ONLY"}),flush=True)
    if a.confirm_local_model and a.model:
        if a.model not in ids:raise ValueError("model absent")
        subprocess.run([sys.executable,str(APP/"accept_copilot_v25.py"),"--model-url",a.model_url,"--model",a.model,"--confirm-local-model"],check=True)
        answer=api("copilot",{"strategy":"25/DEBIT/BASE_H3","question":"Summarize the verified historical result; do not claim certified alpha.","use_model":True,"confirmed":True,"url":a.model_url,"model":a.model})
        assert answer["answer"].strip()
        print(json.dumps({"dashboard_model":"RESPONSE_RECEIVED","model":a.model,"route":"OWNER_VERIFICATION_REQUIRED"}))
if __name__=="__main__":main()
