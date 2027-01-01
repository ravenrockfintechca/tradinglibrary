"""Install only the dedicated owner-side shadow intake LaunchAgent."""
import argparse,os,platform,plistlib,subprocess,sys
from pathlib import Path
LABEL="ai.ztrader.eventlab.shadow-v27"
def main():
    a=argparse.ArgumentParser();a.add_argument("--install",action="store_true",required=True);x=a.parse_args()
    if platform.system()!="Darwin":raise SystemExit("macOS only")
    home=Path.home();state=home/".ztrader-eventlab";app=state/"notebook-sync/current/event_lab_v1"
    if not (app/"shadow_v27.py").is_file():raise SystemExit("Sync V27 first")
    py=home/"z-event-lab/event_lab_v1/.venv312/bin/python"
    if not py.is_file():raise SystemExit("Existing Python 3.12 environment missing")
    agent=home/"Library/LaunchAgents"/(LABEL+".plist");agent.parent.mkdir(exist_ok=True)
    state.mkdir(exist_ok=True)
    doc=dict(Label=LABEL,ProgramArguments=[str(py),str(app/"shadow_v27.py"),"--state",str(state)],RunAtLoad=True,StartInterval=60,StandardOutPath=str(state/"shadow-v27.stdout.log"),StandardErrorPath=str(state/"shadow-v27.stderr.log"))
    if agent.exists() and plistlib.loads(agent.read_bytes())!=doc:raise SystemExit("Existing different V27 agent: review before replacing")
    if not agent.exists():agent.write_bytes(plistlib.dumps(doc))
    domain=f"gui/{os.getuid()}"
    if subprocess.run(["launchctl","print",domain+"/"+LABEL],capture_output=True).returncode:subprocess.run(["launchctl","bootstrap",domain,str(agent)],check=True)
    print("Installed "+LABEL+"; no changes to V1 sync, data jobs or Z-QCC")
if __name__=="__main__":main()
