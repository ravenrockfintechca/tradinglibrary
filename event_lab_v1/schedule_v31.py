"""Incremental daily fundamentals, periodic bounded chain samples; no V30/QCC modifications."""
import argparse,platform,subprocess,os,plistlib
from pathlib import Path
def main():
    p=argparse.ArgumentParser();p.add_argument("--install",action="store_true",required=True);p.parse_args()
    if platform.system()!="Darwin":raise SystemExit("macOS only")
    h=Path.home();state=h/".ztrader-eventlab";app=state/"notebook-sync/current/event_lab_v1";py=h/"z-event-lab/event_lab_v1/.venv312/bin/python"
    for name,script,args,timing in (("fundamentals-v31","fundamentals_v31.py",["--limit","64"],{"StartCalendarInterval":dict(Hour=10,Minute=20)}),("chains-v31","chains_v31.py",[],{"StartInterval":900})):
        label="ai.ztrader.eventlab."+name;dest=h/"Library/LaunchAgents"/(label+".plist")
        if not (app/script).is_file() or not py.is_file():raise SystemExit("sync V31 first")
        spec=dict(Label=label,ProgramArguments=[str(py),str(app/script),"--state",str(state)]+args,RunAtLoad=True,StandardOutPath=str(state/(name+".stdout.log")),StandardErrorPath=str(state/(name+".stderr.log")),**timing)
        if dest.exists() and plistlib.loads(dest.read_bytes())!=spec:raise SystemExit("existing different job, review")
        if not dest.exists():dest.write_bytes(plistlib.dumps(spec))
        domain=f"gui/{os.getuid()}"
        if subprocess.run(["launchctl","print",domain+"/"+label],capture_output=True).returncode:subprocess.run(["launchctl","bootstrap",domain,str(dest)],check=True)
        print("Installed "+label)
if __name__=="__main__":main()
