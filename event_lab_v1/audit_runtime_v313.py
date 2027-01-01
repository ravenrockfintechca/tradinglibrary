"""Read-only live acceptance of the existing Event Lab stack on its owner Mac.
No orders, new agents, model downloads, credentials or external AI fallback.
"""
import argparse,datetime as dt,json,os,platform,re,subprocess,time,urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo
from sync_notebooks import LABEL
from event_lab import git,select_daily
from model_probe_v31 import discover
from shadow_v27 import atomic

JST=ZoneInfo("Asia/Tokyo")
REMOTE="https://github.com/ravenrockfintechca/tradinglibrary.git"
JOBS=("notebook-sync","sync","dashboard-v29","multiasset-v30","fundamentals-v31","chains-v31","data-v13","chain-v14","chain-v15","radar-v29","quotes-v29")
CHAINS={"Ethereum","Base","Arbitrum","Optimism","Polygon"}
def read(p):
    try:return json.loads(p.read_text())
    except (OSError,ValueError):return {}
def ts(s):
    try:return dt.datetime.fromisoformat(s).timestamp()
    except (ValueError,TypeError):return 0
def fresh(s,age,now):
    return bool(0<=now-ts(s)<=age)
def jobs():
    out={}
    for name in JOBS:
        p=subprocess.run(["launchctl","print",f"gui/{os.getuid()}/ai.ztrader.eventlab.{name}"],capture_output=True,text=True,timeout=10)
        fields=dict(re.findall(r"^\s*(runs|last exit code|state) = ([^\n]+)",p.stdout,re.M))
        # The first state is service state, not nested event-channel state.
        m=re.search(r"^\s*state = ([^\n]+)",p.stdout,re.M)
        if m:fields["state"]=m.group(1)
        out[name]={"loaded":p.returncode==0,**fields}
    return out
def background_ok(b,code,data,job,now):
    i=b.get("invocation",{});r=b.get("remote_auth",{});g=b.get("data_gate",{})
    start=ts(i.get("started_at"));end=ts(i.get("finished_at"));checked=ts(r.get("checked_at"))
    return (i.get("kind")=="LAUNCHD" and i.get("label")==LABEL and i.get("ppid")==1
            and 0<start<=checked<=end<=now and now-end<=7200
            and b.get("status")=="SYNCED" and b.get("commit")==code
            and r.get("status")=="PASS" and r.get("commit")==data
            and g.get("status")=="PASS" and g.get("code_release")==code
            and g.get("checked_rows")==64 and g.get("failed")==0
            and job.get("loaded") and job.get("last exit code")=="0")
def dashboard(base):
    u=read(base/"dashboard_endpoint.json").get("url","")
    if not re.fullmatch(r"http://127\.0\.0\.1:[0-9]{1,5}/",u):raise ValueError("invalid or missing local dashboard")
    op=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with op.open(u,timeout=10) as r:token=re.search(r'name="zel-token" content="([^"]+)"',r.read().decode())[1]
    def api(path,body=None):
        req=urllib.request.Request(u+"api/"+path,data=json.dumps(body or {}).encode(),headers={"Content-Type":"application/json","X-ZEL-Token":token})
        with op.open(req,timeout=30) as r:return json.load(r)
    return api
def audit(state,model_url=None,model=None):
    now=time.time();today=dt.datetime.now(JST).date().isoformat();base=state/"notebook-sync";b=read(base/"background-status-v313.json")
    current=read(base/"current/release.json");code=current.get("commit");ds=read(state/"data-sync-v311.json");data=ds.get("data_commit")
    j=jobs() if platform.system()=="Darwin" else {}
    out={"asof_jst":today,"os":platform.system(),"code":code,"data_commit":data,"jobs":j,
         "background":{"status":"PASS" if background_ok(b,code,data,j.get("notebook-sync",{}),now) else "UNVERIFIED","record":b.get("invocation"),"remote_auth":b.get("remote_auth")},
         "historical_inputs":{"status":ds.get("status"),**{k:ds.get(k) for k in ("macro_verified","archive_verified","rows_reconciled")},"scope":"Pinned archives, not daily new historical option quotes."}}
    try:
        api=dashboard(base);o=api("overview");cat=api("catalog");v=api("v31");multi=api("multiasset");eq=api("equity-search",{"query":"AAPL"})
        try:
            ide=api("ide-list");out["strategy_ide"]={"revisions":len(ide.get("revisions",[])),"sync":ide.get("sync"),"paper":ide.get("broker"),"coding":ide.get("coding")}
        except Exception as e:out["strategy_ide"]={"status":"UNAVAILABLE","error":type(e).__name__}
        gate=o.get("data_acceptance",{});strategies=o.get("strategies",[])
        from data_gate_v331 import accepted,current_data
        ds=current_data(state,o.get("data_sync",{}),code)
        out["historical_inputs"]={**out["historical_inputs"],**{k:ds.get(k) for k in ("status","macro_verified","archive_verified","rows_reconciled","macro_vault","macro_problems","error")}}
        ok=(accepted(ds,gate,code) and o.get("release")==code and not o.get("restart_required") and gate.get("status")=="PASS" and gate.get("code_release")==code and gate.get("data_commit")==data and gate.get("fingerprint")==ds.get("fingerprint") and gate.get("os")=="Darwin" and gate.get("checked_rows")==64 and gate.get("summary")==gate.get("failed")==0 and len(strategies)==len({s["id"] for s in strategies})==64 and all(s.get("available") for s in strategies))
        out["dashboard"]={"status":"PASS" if ok else "UNVERIFIED","release":o.get("release"),"strategies":len(strategies),"checked":gate.get("checked_rows"),"summary":gate.get("summary"),"failed":gate.get("failed")}
        local=read(state/"catalog.json");refs={}
        try:
            for line in git("ls-remote","--heads",REMOTE).splitlines():
                sha,ref=line.split("\t");refs[ref.removeprefix("refs/heads/")]=sha
            latest=select_daily(refs,today);aligned=(latest==local.get("qsi_ref") and refs[latest]==local.get("qsi_sha")==cat.get("qsi_sha") and refs["main"]==local.get("main_sha")==cat.get("main_sha") and local.get("count")==cat.get("count")==len(local.get("entries",[])) and local.get("status")==cat.get("status") and local.get("status") in ("SYNCED","STALE_RESEARCH") and fresh(local.get("synced_at_utc"),86400,now))
            out["catalog"]={"status":("PASS" if latest.endswith(today) and local.get("status")=="SYNCED" else "WAITING_DAILY_RESEARCH") if aligned else "STALE_OR_MISMATCH","count":cat.get("count"),"qsi_ref":latest,"qsi_sha":cat.get("qsi_sha"),"scope":"Research catalog, not additional executable strategies"}
        except Exception as e:out["catalog"]={"status":"BLOCKED","error":type(e).__name__}
        f=v.get("fundamentals",{});c=v.get("chains",{});m=multi.get("scan",{});u=read(state/"multiasset_v30/universe.json")
        source=read(state/"fundamentals_v31/latest.json");file=state/"fundamentals_v31/latest.json"
        ft=file.stat().st_mtime if file.exists() else 0
        fout={k:f.get(k) for k in ("status","asof","universe_securities","universe_issuers","covered_issuers","rankable","successful")}
        fout["fresh_dashboard_sample"]=bool(source and 0<=now-ft<=30*3600 and all(f.get(k)==source.get(k) for k in fout) and f.get("successful",0)>0)
        fout["AAPL_matches"]=eq.get("total");out["equities"]=fout
        out["quotes"]={k:x for k,x in api("quotes").items() if k in ("status","captured","at")}
        radar=api("radar");out["radar"]={"asof":radar.get("asof_jst"),"fresh":fresh(radar.get("fetched_utc"),30*3600,now),"stocks":radar.get("stocks",{}).get("status"),"crypto":radar.get("crypto",{}).get("status")}
        out["multiasset"]={"fresh":fresh(m.get("finished_utc"),30*3600,now),"universe_fresh":fresh(u.get("asof_utc"),30*3600,now),"sections":{k:x.get("status") for k,x in m.items() if isinstance(x,dict)}}
        chain=c.get("chains",{});localchain=read(state/"chains_v31/latest.json")
        out["chains"]={"status":"FRESH_BOUNDED_SAMPLE" if set(chain)==CHAINS and all(x.get("status")=="COMPLETE_SAMPLE" for x in chain.values()) and fresh(c.get("asof_utc"),3600,now) and c==localchain else "UNVERIFIED","asof":c.get("asof_utc"),"counts":{k:x.get("log_count") for k,x in chain.items()},"scope":"32 finalized blocks per chain, not continuous coverage"}
        urls=[model_url] if model_url else ["http://127.0.0.1:11434/v1","http://127.0.0.1:1234/v1","http://127.0.0.1:8000/v1","http://127.0.0.1:8080/v1"]
        out["copilot"]={"status":"DISCOVERY_ONLY","endpoints":[discover(u) for u in urls]}
        if model_url and model:
            ids=api("models",{"url":model_url}).get("models",[])
            if model not in ids or "cloud" in model.lower():raise ValueError("approved model not discovered")
            result=api("copilot",{"strategy":"25/DEBIT/BASE_H3","question":"Summarize verified results. Do not claim certified alpha.","use_model":True,"confirmed":True,"url":model_url,"model":model})
            out["copilot"].update(status="RESPONSE_RECEIVED" if result.get("answer","").strip() and result.get("mode")=="LOCAL_RESPONSE_UNVERIFIED_ROUTE" else "UNVERIFIED",model=model,routing="OWNER_VERIFICATION_REQUIRED")
    except Exception as e:out["live_error"]=type(e).__name__
    return out
def main():
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");p.add_argument("--wait",type=int,default=0);p.add_argument("--model-url");p.add_argument("--model");p.add_argument("--confirm-local-model",action="store_true");a=p.parse_args()
    if a.model and not (a.model_url and a.confirm_local_model):p.error("explicit owner approved local model required")
    if a.wait:
        end=time.time()+min(a.wait,1200)
        while time.time()<end:
            b=read(a.state/"notebook-sync/background-status-v313.json")
            if (ts(b.get("invocation",{}).get("finished_at"))>time.time()-min(a.wait+30,1230) and b.get("commit")==read(a.state/"notebook-sync/current/release.json").get("commit") and (platform.system()!="Darwin" or jobs().get("notebook-sync",{}).get("state")=="not running")):break
            time.sleep(3)
    r=audit(a.state,a.model_url if a.confirm_local_model else None,a.model if a.confirm_local_model else None)
    atomic(a.state/"runtime-audit-v313.json",r);print(json.dumps(r,ensure_ascii=False,indent=2))
if __name__=="__main__":main()
