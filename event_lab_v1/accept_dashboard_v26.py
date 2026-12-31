"""Actual local HTTP verification, no browser automation and no external model."""
import argparse,json,re,subprocess,sys,tempfile,urllib.request
from pathlib import Path
def main():
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");a=p.parse_args()
    with tempfile.TemporaryDirectory() as d:
        # Pinned snapshot test, independent of owner's mutable data.
        proc=subprocess.Popen([sys.executable,str(Path(__file__).with_name("dashboard_server.py")),"--state",d,"--sync-base",str(a.state/"notebook-sync"),"--port","0","--no-browser"],stdout=subprocess.PIPE,text=True)
        try:
            line=proc.stdout.readline();url=line.split()[-1];op=urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with op.open(url,timeout=10) as r:html=r.read().decode()
            token=re.search(r'name="zel-token" content="([^"]+)"',html)[1]
            def post(name,body,auth=True):
                req=urllib.request.Request(url+"api/"+name,data=json.dumps(body).encode(),headers={"Content-Type":"application/json",**({"X-ZEL-Token":token} if auth else {})})
                with op.open(req,timeout=15) as r:return json.load(r)
            o=post("overview",{});assert len(o["strategies"])==64
            r=post("evaluate",{"strategy":"25/DEBIT/BASE_H3"});assert round(r["result"]["metrics"]["net_pnl"],2)==1858.23 and r["verification"]["status"]=="CHECKED"
            q=post("evaluate",{"strategy":"24/CALENDAR/RISK_EXIT","params":{"extra_cost_per_leg_side":1}});assert round(q["result"]["metrics"]["net_pnl"],2)==901.12
            z=post("evaluate",{"strategy":"25/DEBIT/STRICT_GATE"});assert z["result"]["metrics"]["n"]==0
            assert "SHA256" in post("copilot",{"strategy":"25/DEBIT/BASE_H3"})["evidence"]
            try:post("overview",{},False);raise AssertionError("missing token accepted")
            except urllib.error.HTTPError as e:assert e.code==403
            for file in ("app.js","style.css"):
                with op.open(url+file,timeout=5) as response:assert response.status==200
            print(json.dumps(dict(status="HTTP_PASS",registered=64,available=sum(s["available"] for s in o["strategies"]),pnl=r["result"]["metrics"]["net_pnl"],cost_test_pnl=q["result"]["metrics"]["net_pnl"],zero_trade=True,deterministic_copilot=True,unauthorized_rejected=True,browser="NOT_TESTED",real_model="NOT_TESTED")))
        finally:proc.terminate();proc.wait(timeout=10)
if __name__=="__main__":main()
