"""Dedicated V30 daily scan only. V1/QCC/V29 jobs unchanged."""
import argparse,platform,subprocess,os,plistlib
from pathlib import Path
def main():
    p=argparse.ArgumentParser();p.add_argument("--install",action="store_true",required=True);p.parse_args()
    if platform.system()!="Darwin":raise SystemExit("macOS only")
    h=Path.home();state=h/".ztrader-eventlab";app=state/"notebook-sync/current/event_lab_v1";py=h/"z-event-lab/event_lab_v1/.venv312/bin/python";label="ai.ztrader.eventlab.multiasset-v30";dest=h/"Library/LaunchAgents"/(label+".plist")
    if not (app/"multiasset_v30.py").is_file() or not py.is_file():raise SystemExit("sync V30 first")
    spec=dict(Label=label,ProgramArguments=[str(py),str(app/"multiasset_v30.py"),"--state",str(state)],RunAtLoad=True,StartCalendarInterval=dict(Hour=10,Minute=5),StandardOutPath=str(state/"multiasset-v30.stdout.log"),StandardErrorPath=str(state/"multiasset-v30.stderr.log"))
    if dest.exists() and plistlib.loads(dest.read_bytes())!=spec:raise SystemExit("existing different job, review")
    if not dest.exists():dest.write_bytes(plistlib.dumps(spec))
    domain=f"gui/{os.getuid()}"
    if subprocess.run(["launchctl","print",domain+"/"+label],capture_output=True).returncode:subprocess.run(["launchctl","bootstrap",domain,str(dest)],check=True)
    print("Installed "+label)
if __name__=="__main__":main()
