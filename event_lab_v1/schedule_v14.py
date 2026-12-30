"""Separate candidate collector; preserve V1 sync and V13 data job."""
import argparse, os, platform, plistlib,subprocess,sys
from pathlib import Path
LABEL="ai.ztrader.eventlab.chain-v14"
def spec(python,script,state):
    p=Path(python).absolute();s=Path(script).resolve();d=Path(state).expanduser().resolve()
    return {"Label":LABEL,"ProgramArguments":[str(p),str(s),"--state",str(d)],"WorkingDirectory":str(s.parent),
            "RunAtLoad":True,"StartCalendarInterval":{"Hour":11,"Minute":15},
            "StandardOutPath":str(d/"chain-v14.stdout.log"),"StandardErrorPath":str(d/"chain-v14.stderr.log")}
def main():
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");p.add_argument("--install",action="store_true");a=p.parse_args()
    s=spec(sys.executable,Path(__file__).with_name("daily_chain_v14.py"),a.state)
    if not a.install:print(plistlib.dumps(s).decode());return
    if platform.system()!="Darwin":raise SystemExit("Mac only")
    a.state.mkdir(parents=True,exist_ok=True);d=Path.home()/"Library/LaunchAgents";d.mkdir(parents=True,exist_ok=True)
    f=d/(LABEL+".plist");payload=plistlib.dumps(s)
    if f.exists() and f.read_bytes()!=payload:raise SystemExit("Existing V14 job differs")
    if not f.exists():
        with f.open("xb") as w:w.write(payload)
    domain=f"gui/{os.getuid()}"
    if subprocess.run(["launchctl","print",domain+"/"+LABEL],capture_output=True).returncode:subprocess.run(["launchctl","bootstrap",domain,str(f)],check=True)
    subprocess.run(["launchctl","print",domain+"/"+LABEL],check=True)
if __name__=="__main__":main()
