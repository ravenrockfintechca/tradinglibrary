"""Independent V13 updater; V1 catalog job untouched; never edit Z-QCC."""
import argparse, os, platform, plistlib, subprocess, sys
from pathlib import Path
LABEL="ai.ztrader.eventlab.data-v13"
OLD="ai.ztrader.eventlab.data-v12"

def spec(python,script,state):
    p=Path(python).expanduser().absolute();s=Path(script).resolve();d=Path(state).expanduser().resolve()
    return {"Label":LABEL,"ProgramArguments":[str(p),str(s),"--state",str(d),"--refresh","--download-archive"],
            "WorkingDirectory":str(s.parent),"RunAtLoad":True,"StartCalendarInterval":{"Hour":10,"Minute":25},
            "StandardOutPath":str(d/"data-v13.stdout.log"),"StandardErrorPath":str(d/"data-v13.stderr.log")}

def main():
    a=argparse.ArgumentParser();a.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");a.add_argument("--install",action="store_true");a=a.parse_args()
    state=a.state.expanduser().resolve();s=spec(sys.executable,Path(__file__).with_name("backtest_v13.py"),state);payload=plistlib.dumps(s)
    if not a.install:print(payload.decode());return
    if platform.system()!="Darwin":raise SystemExit("Mac only")
    domain=f"gui/{os.getuid()}";dir=Path.home()/"Library/LaunchAgents"
    if (dir/(OLD+".plist")).exists() or subprocess.run(["launchctl","print",domain+"/"+OLD],capture_output=True).returncode==0:
        raise SystemExit("V12 job exists. Disable only V12 data job and move its plist out of LaunchAgents before installing V13; do not touch V1 sync.")
    state.mkdir(parents=True,exist_ok=True)
    contact=os.environ.get("SEC_USER_AGENT","").strip();config=state/"sec_user_agent.txt"
    if contact and "@" in contact:
        fd=os.open(config,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
        with os.fdopen(fd,"w") as f:f.write(contact+"\n")
        config.chmod(0o600)
    if not config.exists():print("SEC_CONTACT_REQUIRED: other sources can update; set SEC_USER_AGENT before installation for SEC refresh")
    dir.mkdir(parents=True,exist_ok=True);target=dir/(LABEL+".plist")
    if target.exists():
        if target.read_bytes()!=payload:raise SystemExit("Existing V13 job differs; review")
    else:
        with target.open("xb") as f:f.write(payload)
    if subprocess.run(["launchctl","print",domain+"/"+LABEL],capture_output=True).returncode:
        subprocess.run(["launchctl","bootstrap",domain,str(target)],check=True)
    subprocess.run(["launchctl","print",domain+"/"+LABEL],check=True)
if __name__=="__main__":main()
