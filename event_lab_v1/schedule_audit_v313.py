"""Install one user audit agent; does not change existing agents or Z-QCC."""
import argparse,os,platform,plistlib,subprocess
from pathlib import Path
LABEL="ai.ztrader.eventlab.audit-v313"
def main():
    p=argparse.ArgumentParser();p.add_argument("--install",action="store_true",required=True);p.parse_args()
    if platform.system()!="Darwin":raise SystemExit("macOS required")
    h=Path.home();state=h/".ztrader-eventlab";py=h/"z-event-lab/event_lab_v1/.venv312/bin/python";script=state/"notebook-sync/current/event_lab_v1/audit_runtime_v313.py"
    if not py.is_file() or not script.is_file():raise SystemExit("Sync current release first")
    dest=h/"Library/LaunchAgents"/(LABEL+".plist")
    spec=dict(Label=LABEL,ProgramArguments=[str(py),str(script)],StartCalendarInterval=dict(Hour=11,Minute=5),StandardOutPath=str(state/"audit-v313.stdout.log"),StandardErrorPath=str(state/"audit-v313.stderr.log"),EnvironmentVariables={"PATH":"/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"})
    if dest.exists() and plistlib.loads(dest.read_bytes())!=spec:raise SystemExit("Different existing audit job: review required")
    if not dest.exists():
        dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(plistlib.dumps(spec))
    domain=f"gui/{os.getuid()}"
    if subprocess.run(["launchctl","print",domain+"/"+LABEL],capture_output=True).returncode:subprocess.run(["launchctl","bootstrap",domain,str(dest)],check=True)
    print("INSTALLED "+LABEL)
if __name__=="__main__":main()
