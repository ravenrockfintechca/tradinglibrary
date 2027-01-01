"""Mac V3.4 actual lifecycle API acceptance, optional fresh Paper/Copilot probes."""
import argparse,datetime as dt,getpass,json,math,platform,os
from pathlib import Path
from audit_runtime_v313 import dashboard,read
from data_gate_v331 import accepted,current_data
from shadow_v27 import atomic
from lifecycle_v34 import load_run
from strategy_ide_v33 import canonical,digest
def same(a,b):
    if type(a) is bool or type(b) is bool:return a is b
    if isinstance(a,(int,float)) and isinstance(b,(int,float)):return math.isclose(a,b,rel_tol=1e-8,abs_tol=1e-10)
    if isinstance(a,dict) and isinstance(b,dict):return set(a)==set(b) and all(same(a[k],b[k]) for k in a)
    if isinstance(a,list) and isinstance(b,list):return len(a)==len(b) and all(same(x,y) for x,y in zip(a,b))
    return a==b
def accept(state,profile=None,account=None,model_url=None,model=None,discover=False):
    api=dashboard(state/"notebook-sync")
    code=read(state/"notebook-sync/current/release.json").get("commit")
    o=api("overview");ds=current_data(state,o.get("data_sync",{}),code)
    gate=o.get("data_acceptance",{})
    out={"os":platform.system(),"release":o.get("release"),"expected_release":code,"data":ds,"data_gate":gate,"runs":[],"broker":{"status":"NOT_RUN"},"coding":{"status":"NOT_RUN"}}
    if not code or o.get("release")!=code or o.get("restart_required") or not accepted(ds,gate,code) or len(o.get("strategies",[]))!=64:
        return {**out,"status":"BLOCKED_DATA_OR_RELEASE"}
    expected=json.loads(Path(__file__).with_name("V34_EVIDENCE.json").read_text())["runs"]
    for e in expected:
        try:
            r=api("lifecycle-run",{"strategy":e["strategy"],"grid":e["grid"]})
            fields={k:v for k,v in e.items() if k!="run_id"}
            actual=load_run(state,r["run_id"])
            ok=same(fields,actual) and digest(canonical(actual))==r["run_id"]
            out["runs"].append({"ticker":e["ticker"],"status":"PASS" if ok else "MISMATCH","run_id":r["run_id"],"walk_forward":r["walk_forward"],"historical_test":r["historical_test"],"qualification":r["qualification"]})
        except Exception as e2:out["runs"].append({"ticker":e["ticker"],"status":"BLOCKED","error":type(e2).__name__})
    ide=api("ide-sync");out["private_sync"]=ide
    core=platform.system()=="Darwin" and gate.get("os")=="Darwin" and len(out["runs"])==3 and all(x["status"]=="PASS" for x in out["runs"]) and ide.get("status")=="SYNCED"
    latest=api("overview");newds=current_data(state,latest.get("data_sync",{}),code)
    core=core and latest.get("release")==code and not latest.get("restart_required") and newds.get("fingerprint")==ds.get("fingerprint") and accepted(newds,latest.get("data_acceptance",{}),code)
    if discover:
        urls=["http://127.0.0.1:"+str(p)+"/v1" for p in (11434,1234,8000,8080)]
        out["local_model_discovery"]={}
        for u in urls:
            try:out["local_model_discovery"][u]=api("models",{"url":u})
            except Exception as e:out["local_model_discovery"][u]={"status":"UNREACHABLE_OR_UNAVAILABLE","error":type(e).__name__}
    if profile and core:
        try:out["broker"]=api("lifecycle-paper",{"run_id":out["runs"][0]["run_id"],"profile":profile,"account":account,"confirmed":True})
        except Exception as e:out["broker"]={"status":"BLOCKED","error":type(e).__name__}
    if model and core:
        try:
            r=api("ide-coding",{"url":model_url,"model":model,"confirmed":True,"challenge":True})
            out["coding"]={k:v for k,v in r.items() if k!="source"}
        except Exception as e:out["coding"]={"status":"BLOCKED","error":type(e).__name__}
    connected=out["broker"].get("status")=="PAPER_READ_ONLY_REHEARSAL" and out["coding"].get("status")=="CODING_RESPONSE_PASS"
    out["core_status"]="PASS" if core else "UNVERIFIED"
    out["status"]="PASS_READ_ONLY_INTEGRATION" if core and connected else "CORE_PASS_INTEGRATIONS_PENDING" if core else "UNVERIFIED"
    out["orders_sent"]=0;out["at"]=dt.datetime.now(dt.timezone.utc).isoformat()
    return out
def main():
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");p.add_argument("--discover",action="store_true");p.add_argument("--paper-profile",choices=["tws-paper","gateway-paper"]);p.add_argument("--confirm-paper",action="store_true");p.add_argument("--model-url");p.add_argument("--model");p.add_argument("--confirm-local-model",action="store_true")
    a=p.parse_args()
    if a.paper_profile and not a.confirm_paper:p.error("confirm owner logged into Paper with Read Only API")
    if any((a.model_url,a.model,a.confirm_local_model)) and not all((a.model_url,a.model,a.confirm_local_model)):p.error("provide actual URL, exact model, and local-only confirmation")
    account=getpass.getpass("IBKR Portal Paper Account ID (not stored): ") if a.paper_profile else None
    try:r=accept(a.state,a.paper_profile,account,a.model_url,a.model,a.discover)
    except Exception as e:r={"status":"BLOCKED","error":type(e).__name__}
    atomic(a.state/"strategy-ide-v33/accept-v34.json",r)
    print(json.dumps(r,indent=2),flush=True)
    raise SystemExit(0 if r.get("status")=="PASS_READ_ONLY_INTEGRATION" or (r.get("status")=="CORE_PASS_INTEGRATIONS_PENDING" and not a.paper_profile and not a.model) else 2)
if __name__=="__main__":main()
