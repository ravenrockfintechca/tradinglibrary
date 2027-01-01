"""Independent 64 strategy HTTP gate, no model dependency or trade execution."""
import argparse,json,os,platform,re,time,urllib.request
from pathlib import Path
from shadow_v27 import atomic
from data_gate_v331 import complete
def check(url,code,data_commit):
    if not re.fullmatch(r"http://127\.0\.0\.1:[0-9]{1,5}/",url):raise ValueError("literal loopback required")
    op=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with op.open(url,timeout=10) as r:token=re.search(r'name="zel-token" content="([^"]+)"',r.read().decode())[1]
    def api(path,body):
        req=urllib.request.Request(url+'api/'+path,data=json.dumps(body).encode(),headers={'Content-Type':'application/json','X-ZEL-Token':token})
        with op.open(req,timeout=120) as r:return json.load(r)
    o=api("overview",{});ds=o.get("data_sync",{})
    if o["release"]!=code or ds.get("code_release")!=code or ds.get("data_commit")!=data_commit or ds.get("status")!="VERIFIED":raise ValueError("code/data release mismatch")
    if not complete(ds,code):raise ValueError("input gate incomplete")
    rows=[]
    for s in o["strategies"]:
        try:
            x=api("evaluate",{"strategy":s["id"]});rows.append(dict(strategy=s["id"],status=x["verification"]["status"],n=x["result"]["metrics"]["n"],net_pnl=x["result"]["metrics"]["net_pnl"]))
        except Exception as e:rows.append(dict(strategy=s["id"],status="ERROR",error=type(e).__name__))
    n=sum(r["status"]=="CHECKED" for r in rows);summary=sum(r["status"]=="ARCHIVED_REPORT_MATCH" for r in rows);ok=len(rows)==len({r["strategy"] for r in rows})==n==64
    latest=api("overview",{});d=latest.get("data_sync",{})
    if latest.get("release")!=code or latest.get("restart_required") or not complete(d,code) or d.get("data_commit")!=data_commit or d.get("fingerprint")!=ds.get("fingerprint"):raise ValueError("data identity changed during strategy checks")
    return dict(status="PASS" if ok else "FAIL",os=platform.system(),code_release=code,data_commit=data_commit,fingerprint=ds.get("fingerprint"),checked_rows=n,summary=summary,failed=len(rows)-n-summary,results=rows)
def main():
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");p.add_argument("--sync-base",type=Path);p.add_argument("--dashboard-url");a=p.parse_args();state=a.state.resolve();base=a.sync_base or state/"notebook-sync"
    try:
        ds=json.loads((state/"data-sync-v311.json").read_text());code=ds["code_release"];c=ds["data_commit"]
        url=a.dashboard_url
        if not url:
            for i in range(60):
                try:
                    ep=json.loads((base/"dashboard_endpoint.json").read_text())
                    if ep.get("release")==code:url=ep["url"];break
                except (OSError,ValueError,KeyError):pass
                time.sleep(1)
        if not url:raise ValueError("Dashboard release not ready")
        r=check(url,code,c)
    except Exception as e:r=dict(status="BLOCKED",os=platform.system(),error=str(e)[:220])
    atomic(state/"accept-data-v311.json",r);print(json.dumps({k:v for k,v in r.items() if k!="results"}),flush=True);raise SystemExit(0 if r["status"]=="PASS" else 2)
if __name__=="__main__":main()
