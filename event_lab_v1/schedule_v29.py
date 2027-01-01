"""Owner installs dedicated runtime, daily radar, optional quote capture. No other jobs touched."""
import argparse,os,platform,plistlib,subprocess
from pathlib import Path
def main():
    p=argparse.ArgumentParser();p.add_argument("--install",action="store_true",required=True);a=p.parse_args()
    if platform.system()!="Darwin":raise SystemExit("macOS only")
    h=Path.home();state=h/".ztrader-eventlab";app=state/"notebook-sync/current/event_lab_v1";py=h/"z-event-lab/event_lab_v1/.venv312/bin/python";agents=h/"Library/LaunchAgents";agents.mkdir(exist_ok=True)
    for short,script,extra in [("dashboard-v29","dashboard_runtime_v29.py",{"KeepAlive":True}),("radar-v29","radar_v29.py",{"StartCalendarInterval":{"Hour":9,"Minute":50}}),("quotes-v29","quotes_v29.py",{"StartInterval":60})]:
        label="ai.ztrader.eventlab."+short;target=agents/(label+".plist")
        if not (app/script).is_file():raise SystemExit("sync V29 first")
        doc=dict(Label=label,ProgramArguments=[str(py),str(app/script),"--state",str(state)],RunAtLoad=True,StandardOutPath=str(state/(short+".stdout.log")),StandardErrorPath=str(state/(short+".stderr.log")),**extra)
        if target.exists() and plistlib.loads(target.read_bytes())!=doc:raise SystemExit("Different installed job; review "+label)
        if not target.exists():target.write_bytes(plistlib.dumps(doc))
        domain=f"gui/{os.getuid()}"
        if subprocess.run(["launchctl","print",domain+"/"+label],capture_output=True).returncode:subprocess.run(["launchctl","bootstrap",domain,str(target)],check=True)
        print("Installed "+label)
if __name__=="__main__":main()
