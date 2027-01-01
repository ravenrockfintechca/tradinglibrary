"""Generate macOS per-user LaunchAgent; installation must be explicitly requested."""
import argparse, os, platform, plistlib, subprocess, sys
from pathlib import Path

LABEL="ai.ztrader.eventlab.sync"
def mac_plist(python,script,state):
    p,s,d=map(lambda x:Path(x).absolute(),(python,script,state))
    return {"Label":LABEL,"ProgramArguments":[str(p),str(s),"--state",str(d)],
            "WorkingDirectory":str(s.parent),"StartCalendarInterval":[{"Hour":9,"Minute":30},{"Hour":10,"Minute":15}],
            "StandardOutPath":str(d/"sync.stdout.log"),"StandardErrorPath":str(d/"sync.stderr.log")}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab")
    p.add_argument("--install",action="store_true")
    a=p.parse_args()
    spec=mac_plist(Path(sys.executable),Path(__file__).with_name("event_lab.py"),a.state.expanduser())
    payload=plistlib.dumps(spec)
    if not a.install:
        print(payload.decode()); return
    if platform.system()!="Darwin": raise SystemExit("macOS only; use OS scheduler instructions in README")
    # Refuse replacement; preserve existing user jobs and explicit manual review.
    target=Path.home()/"Library/LaunchAgents"/(LABEL+".plist")
    if target.exists(): raise SystemExit("Existing LaunchAgent; review manually, not overwritten")
    target.parent.mkdir(parents=True,exist_ok=True); a.state.expanduser().mkdir(parents=True,exist_ok=True)
    with target.open("xb") as out: out.write(payload)
    subprocess.run(["launchctl","bootstrap",f"gui/{os.getuid()}",str(target)],check=True)
    print("Verify with launchctl print gui/"+str(os.getuid())+"/"+LABEL)
if __name__=="__main__": main()
