"""Dedicated local collector job, no V1/data/QCC changes."""
import argparse,os,platform,plistlib,subprocess
from pathlib import Path
LABEL="ai.ztrader.eventlab.collector-v28"
def main():
    p=argparse.ArgumentParser();p.add_argument("--install",action="store_true",required=True);p.parse_args()
    if platform.system()!="Darwin":raise SystemExit("macOS only")
    home=Path.home();state=home/".ztrader-eventlab";app=state/"notebook-sync/current/event_lab_v1";py=home/"z-event-lab/event_lab_v1/.venv312/bin/python"
    if not py.is_file() or not (app/"collector_v28.py").is_file():raise SystemExit("Sync V28 first")
    agent=home/"Library/LaunchAgents"/(LABEL+".plist");agent.parent.mkdir(exist_ok=True)
    d=dict(Label=LABEL,ProgramArguments=[str(py),str(app/"collector_v28.py"),"--state",str(state)],RunAtLoad=True,StartInterval=60,StandardOutPath=str(state/"collector-v28.stdout.log"),StandardErrorPath=str(state/"collector-v28.stderr.log"))
    if agent.exists() and plistlib.loads(agent.read_bytes())!=d:raise SystemExit("Different installed collector; review first")
    if not agent.exists():agent.write_bytes(plistlib.dumps(d))
    domain=f"gui/{os.getuid()}"
    if subprocess.run(["launchctl","print",domain+"/"+LABEL],capture_output=True).returncode:subprocess.run(["launchctl","bootstrap",domain,str(agent)],check=True)
    print("Installed "+LABEL+"; no data vendor configured by installer")
if __name__=="__main__":main()
