"""Read-only local validation; no secrets, no network or service modifications."""
import json,sys,subprocess,os,re
from pathlib import Path
from datetime import datetime,timezone
def main():
    root=Path.home()/".ztrader-eventlab";domain=f"gui/{os.getuid()}"
    def job(name):
        p=subprocess.run(["launchctl","print",domain+"/"+name],capture_output=True,text=True)
        return {k:(re.search(r"(?m)^\s*"+k+r" = (.*)$",p.stdout).group(1) if re.search(r"(?m)^\s*"+k+r" = (.*)$",p.stdout) else None) for k in ["state","runs","last exit code"]} if p.returncode==0 else {"missing":True}
    data=job("ai.ztrader.eventlab.data-v13");sync=job("ai.ztrader.eventlab.sync")
    p=root/"backtest_v13/report.json";log=root/"data-v13.stdout.log";result={"v13":data,"v1_sync":sync,"report":"PENDING"}
    if p.exists():
        r=json.loads(p.read_text());utc=r["utc"];age=(datetime.now(timezone.utc)-datetime.fromisoformat(utc)).total_seconds()
        # Match current report payload to launchd stdout, not a manual/stale report.
        matched=log.exists() and utc in log.read_text(errors="replace")
        result["report"]={"utc":utc,"age_seconds":round(age),"archive_rows":r["archive_rows"],"calendar_rows":r["calendar_rows"],"version":r["version"],"launchd_stdout_match":matched}
        result["status"]="PASS" if data.get("last exit code")=="0" and data.get("state")=="not running" and sync.get("last exit code")=="0" and r["version"]=="1.3" and matched and 0<=age<86400 else "PENDING_OR_FAILED"
    else:result["status"]="PENDING_OR_FAILED"
    for key,path in [("base_refresh",root/"raw/refresh_status.json"),("extended_refresh",root/"raw/v13/refresh_status_v13.json")]:
        if path.exists():
            j=json.loads(path.read_text());result[key]={k:{x:y for x,y in v.items() if x in ("status","cached","error_type")} for k,v in j.items() if isinstance(v,dict)}
    print(json.dumps(result,indent=2))
    return 0 if result["status"]=="PASS" else 1
if __name__=="__main__":sys.exit(main())
