"""Install only isolated V15 collector. Never modify V1 or V13."""
import argparse,os,platform,plistlib,subprocess,sys
from pathlib import Path
from schedule_v14 import spec
LABEL="ai.ztrader.eventlab.chain-v15"
def main():
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");p.add_argument("--install",action="store_true");a=p.parse_args()
    s=spec(sys.executable,Path(__file__).with_name("daily_chain_v15.py"),a.state)
    s["Label"]=LABEL;s["StandardOutPath"]=str(a.state/"chain-v15.stdout.log");s["StandardErrorPath"]=str(a.state/"chain-v15.stderr.log")
    if not a.install:print(plistlib.dumps(s).decode());return
    if platform.system()!="Darwin":raise SystemExit("Mac only")
    a.state.mkdir(parents=True,exist_ok=True);d=Path.home()/"Library/LaunchAgents";d.mkdir(parents=True,exist_ok=True)
    domain=f"gui/{os.getuid()}";old="ai.ztrader.eventlab.chain-v14"
    if (d/(old+".plist")).exists() or subprocess.run(["launchctl","print",domain+"/"+old],capture_output=True).returncode==0:raise SystemExit("V14 collector exists: stop and backup only that job before installing V15")
    f=d/(LABEL+".plist");payload=plistlib.dumps(s)
    if f.exists() and f.read_bytes()!=payload:raise SystemExit("Existing V15 job differs")
    if not f.exists():
        with f.open("xb") as w:w.write(payload)
    if subprocess.run(["launchctl","print",domain+"/"+LABEL],capture_output=True).returncode:subprocess.run(["launchctl","bootstrap",domain,str(f)],check=True)
    subprocess.run(["launchctl","print",domain+"/"+LABEL],check=True)
if __name__=="__main__":main()
