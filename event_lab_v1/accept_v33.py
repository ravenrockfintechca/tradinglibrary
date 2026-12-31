"""Owner Mac real Dashboard acceptance. No broker order or model startup."""
import argparse,json,platform,math,datetime as dt
from pathlib import Path
from audit_runtime_v313 import dashboard,read
from strategy_ide_v33 import canonical,digest,record
def accept(state):
    api=dashboard(state/"notebook-sync");o=api("overview")
    expected_release=read(state/"notebook-sync/current/release.json").get("commit")
    out={"os":platform.system(),"release":o.get("release"),"expected_release":expected_release,"legacy_strategies":len(o.get("strategies",[])),"runs":[]}
    if not expected_release or o.get("release")!=expected_release or o.get("restart_required"):raise ValueError("Dashboard release not aligned")
    g=api("ide-sync");out["private_sync"]=g
    ide=api("ide-list");out["private_revisions"]=len(ide.get("revisions",[]))
    expected=json.loads(Path(__file__).with_name("V33_EVIDENCE.json").read_text())["results"]
    by={r["id"]:r for r in ide["revisions"]}
    for e in expected:
        sid=e["strategy_id"]
        try:
            rev=by[sid];s=rev["strategy"];r=api("ide-run",{"strategy":s,"phase":e["phase"]})
            ok=(r["strategy_id"]==sid==digest(canonical(s)) and r["data"]==e["data"] and r["price_basis"]==e["price_basis"] and r["bars"]==e["bars"] and all((v is None and r["metrics"][k] is None) or (v is not None and math.isclose(v,r["metrics"][k],rel_tol=1e-8,abs_tol=1e-8)) for k,v in e["metrics"].items()) and r.get("run_id"))
            out["runs"].append({"ticker":e["ticker"],"phase":e["phase"],"status":"PASS" if ok else "MISMATCH","metrics":r["metrics"],"run_id":r.get("run_id")})
        except Exception as x:out["runs"].append({"ticker":e["ticker"],"phase":e["phase"],"status":"BLOCKED","error":type(x).__name__})
    out["data_acceptance"]=o.get("data_acceptance",{});out["broker"]=ide.get("broker",{});out["coding"]=ide.get("coding",{})
    out["status"]="PASS" if platform.system()=="Darwin" and g.get("status")=="SYNCED" and out["legacy_strategies"]==64 and out["data_acceptance"].get("status")=="PASS" and out["data_acceptance"].get("code_release")==expected_release and out["data_acceptance"].get("checked_rows")==64 and out["data_acceptance"].get("failed")==0 and out["data_acceptance"].get("summary")==0 and len(out["runs"])==6 and all(x["status"]=="PASS" for x in out["runs"]) else "UNVERIFIED"
    # Broker and coding are deliberately separate; not hidden in a price-backtest pass.
    out["at"]=dt.datetime.now(dt.timezone.utc).isoformat()
    return out
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");a=p.parse_args()
    try:r=accept(a.state)
    except Exception as e:r={"status":"BLOCKED","error":type(e).__name__}
    from strategy_git_v33 import atomic
    atomic(a.state/"strategy-ide-v33/accept.json",r);print(json.dumps(r,indent=2));raise SystemExit(0 if r["status"]=="PASS" else 2)
