"""Install an independent local data refresh job; never alter V1 catalog job."""
import argparse, os, platform, plistlib, subprocess, sys
from pathlib import Path
LABEL="ai.ztrader.eventlab.data-v12"
def spec(python,script,state):
    p,s,d=(Path(x).expanduser().resolve() for x in (python,script,state))
    return {"Label":LABEL,"ProgramArguments":[str(p),str(s),"--state",str(d),"--refresh","--download-archive","--probe-dolt"],
            "WorkingDirectory":str(s.parent),"RunAtLoad":True,
            "StartCalendarInterval":{"Hour":10,"Minute":25},
            "StandardOutPath":str(d/"data-v12.stdout.log"),"StandardErrorPath":str(d/"data-v12.stderr.log")}
def main():
    a=argparse.ArgumentParser();a.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");a.add_argument("--install",action="store_true");a=a.parse_args()
    state=a.state.expanduser().resolve()
    # Preserve venv executable path; resolving symlink would invoke system Python.
    py=Path(sys.executable).absolute()
    s=spec(py,Path(__file__).with_name("backtest_v12.py"),state)
    s["ProgramArguments"][0]=str(py)
    payload=plistlib.dumps(s)
    if not a.install: print(payload.decode());return
    if platform.system()!="Darwin": raise SystemExit("Mac only")
    state.mkdir(parents=True,exist_ok=True)
    contact=os.environ.get("SEC_USER_AGENT","").strip()
    if contact and "@" in contact:
        config=state/"sec_user_agent.txt"
        fd=os.open(config,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
        with os.fdopen(fd,"w") as f: f.write(contact+"\n")
        config.chmod(0o600)
    target=Path.home()/"Library/LaunchAgents"/(LABEL+".plist")
    target.parent.mkdir(parents=True,exist_ok=True)
    if target.exists():
        if target.read_bytes()!=payload: raise SystemExit("Existing V1.2 job differs; review manually")
    else:
        with target.open("xb") as f:f.write(payload)
    domain=f"gui/{os.getuid()}"
    if subprocess.run(["launchctl","print",domain+"/"+LABEL],capture_output=True).returncode:
        subprocess.run(["launchctl","bootstrap",domain,str(target)],check=True)
    subprocess.run(["launchctl","print",domain+"/"+LABEL],check=True)
if __name__=="__main__":main()
