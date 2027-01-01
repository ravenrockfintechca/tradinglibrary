"""Mac user-level version sync with optional private data gate; never edits source checkout."""
import argparse, time, urllib.request, webbrowser, fcntl, shlex, hashlib, json, os, plistlib, re, shutil, subprocess, sys, tarfile, tempfile
from pathlib import Path
from datetime import datetime,timezone
BRANCH="research/event-lab-v1-2026-12-30"
LABEL="ai.ztrader.eventlab.notebook-sync"
REF="refs/eventlab/notebook-sync"
FLOOR="00262f5b31e23824e16c714e46ce822bdbfbafd0"
ORIGINS={"https://github.com/ravenrockfintechca/tradinglibrary","https://github.com/ravenrockfintechca/tradinglibrary.git","git@github.com:ravenrockfintechca/tradinglibrary.git","ssh://git@github.com/ravenrockfintechca/tradinglibrary.git"}
def git(repo,*args):
    env={**os.environ,"GIT_TERMINAL_PROMPT":"0","GIT_SSH_COMMAND":"ssh -o BatchMode=yes"}
    return subprocess.check_output(["git","-C",str(repo),*args],env=env,stderr=subprocess.STDOUT,timeout=180)
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def atomic(p,data):
    p.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:
        f.write(data);n=f.name
    os.replace(n,p)
def stamp(p,d):
    atomic(p,json.dumps(d,indent=2).encode())
def verify_release(p,commit):
    try:
        m=json.loads((p/"release.json").read_text())
        if m["commit"]!=commit:return False
        for name,h in m["files"].items():
            f=p/name
            if not f.resolve().is_relative_to(p.resolve()) or f.is_symlink() or not f.is_file() or sha(f)!=h:return False
        return bool(m["files"])
    except (OSError,ValueError,KeyError,TypeError):return False
def publish(repo,base,commit):
    if not re.fullmatch("[0-9a-f]{40}",commit):raise ValueError("invalid commit")
    base.mkdir(parents=True,exist_ok=True)
    release=base/"releases";release.mkdir(exist_ok=True)
    current=base/"current"
    if current.is_symlink() and verify_release(current.resolve(),commit):return current.resolve()
    with tempfile.TemporaryDirectory(dir=release,prefix=".stage-") as temp:
        stage=Path(temp)/"payload";stage.mkdir()
        tar=Path(temp)/"tree.tar";tar.write_bytes(git(repo,"archive","--format=tar",commit,"event_lab_v1"))
        with tarfile.open(tar) as f:
            for m in f.getmembers():
                if not (m.isfile() or m.isdir()) or not m.name.startswith("event_lab_v1") or not (stage/m.name).resolve().is_relative_to(stage):raise ValueError("unexpected archive member")
            f.extractall(stage,filter="data")
        app=stage/"event_lab_v1"
        for n in ("cockpit_ui.py","accept_terminal_v24.py","notebooks/19_optimal_stopping_v24.ipynb"):
            if not (app/n).is_file():raise ValueError("release missing "+n)
        for e in app.glob("V*_EVIDENCE.json"):
            spec=json.loads(e.read_text()).get("snapshot_sha256",{})
            v=e.stem.split("_")[0].lower();snap=app/"snapshots"/v/f"backtest_{v}"
            for n,h in spec.items():
                p=snap/n
                if not p.is_file() or sha(p)!=h:raise ValueError("snapshot hash mismatch "+str(p))
        files={str(p.relative_to(stage)):sha(p) for p in app.rglob("*") if p.is_file()}
        stamp(stage/"release.json",dict(commit=commit,files=files))
        target=release/(commit+"-"+datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S%f"))
        os.rename(stage,target)
    link=base/(".current-"+str(os.getpid()))
    link.symlink_to(target);os.replace(link,current)
    return target
def launchd_invocation():
    # The installed user agent is a direct child of launchd. A terminal
    # invocation must never overwrite the independently recorded evidence.
    return sys.platform=="darwin" and os.getppid()==1 and os.environ.get("XPC_SERVICE_NAME")==LABEL

def sync(repo,base,check_origin=True,floor=FLOOR):
    background=launchd_invocation()
    started=datetime.now(timezone.utc).isoformat()
    base.mkdir(parents=True,exist_ok=True)
    with (base/"sync.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        try:
            if check_origin and git(repo,"remote","get-url","origin").decode().strip() not in ORIGINS:raise ValueError("unexpected GitHub origin")
            git(repo,"fetch","--no-tags","origin",f"refs/heads/{BRANCH}:{REF}")
            commit=git(repo,"rev-parse",REF).decode().strip()
            if floor:git(repo,"merge-base","--is-ancestor",floor,commit)
            current=base/"current"
            if current.is_symlink():
                try:previous=json.loads((current/"release.json").read_text())["commit"]
                except Exception:raise ValueError("current release metadata invalid")
                git(repo,"merge-base","--is-ancestor",previous,commit)
            target=publish(repo,base,commit)
            # Keep the dedicated installed helper in sync with verified releases.
            installed=base/"tools/sync_notebooks.py";candidate=target/"event_lab_v1/sync_notebooks.py"
            if installed.is_file() and not installed.is_symlink() and candidate.is_file() and sha(installed)!=sha(candidate):
                atomic(installed,candidate.read_bytes())
            result=dict(status="SYNCED",commit=commit,release=str(target),notebooks=len(list((target/"event_lab_v1/notebooks").glob("*.ipynb"))),at=datetime.now(timezone.utc).isoformat())
            # Optional owner-configured private data transport. Separate evidence from code status.
            state=base.parent;data=target/"event_lab_v1/data_sync_v311.py"
            if (state/"data-sync-v311.config.json").is_file() and data.is_file():
                try:
                    r=subprocess.run([sys.executable,str(data),"--state",str(state),"--code-release",commit]+(["--check-auth"] if background else []),capture_output=True,text=True,timeout=900)
                    status=json.loads((state/"data-sync-v311.json").read_text())
                    result["data_sync"]={k:status.get(k) for k in ("status","code_release","data_commit","macro_verified","macro_required","archive_verified","archive_required","rows_reconciled","rows_required","macro_vault","macro_problems","recovery_macro_problems","fingerprint","error")}
                    remote=state/"data-remote-v312.json"
                    if remote.is_file():
                        rr=json.loads(remote.read_text());result["remote_auth"]={k:rr.get(k) for k in ("status","transport","checked_at","commit")}
                    if r.returncode and status.get("status")=="VERIFIED":result["data_sync"]={"status":"BLOCKED","error":"data subprocess or private remote check failed"}
                except (OSError,ValueError,subprocess.TimeoutExpired):result["data_sync"]={"status":"BLOCKED","error":"data subprocess unavailable"}
        except Exception as e:
            # Do not leak credentials from subprocess output.
            result=dict(status="BLOCKED",error=f"{type(e).__name__}: {str(e)[:300]}",at=datetime.now(timezone.utc).isoformat())
        if result.get("status")=="SYNCED":
            ide=Path(result["release"])/"event_lab_v1/strategy_git_v33.py"
            if ide.is_file():
                try:
                    process=subprocess.run([sys.executable,str(ide),"--state",str(base.parent)],capture_output=True,text=True,timeout=240)
                    result["ide_sync"]=json.loads(process.stdout)
                except (ValueError,OSError,subprocess.TimeoutExpired):result["ide_sync"]={"status":"BLOCKED","error":"IDE sync unavailable"}
        stamp(base/"status.json",result)
        if result.get("status")=="SYNCED" and result.get("data_sync",{}).get("status")=="VERIFIED":
            try:
                state=base.parent;gate=state/"accept-data-v311.json";d=json.loads((state/"data-sync-v311.json").read_text())
                old=json.loads(gate.read_text()) if gate.is_file() else {}
                if not (old.get("status")=="PASS" and old.get("code_release")==commit and old.get("data_commit")==d["data_commit"] and old.get("fingerprint")==d["fingerprint"] and old.get("checked_rows")==64 and old.get("summary")==old.get("failed")==0):
                    process=subprocess.run([sys.executable,str(target/"event_lab_v1/accept_data_v311.py"),"--state",str(state),"--sync-base",str(base)],capture_output=True,text=True,timeout=900)
                    old=json.loads(gate.read_text()) if gate.is_file() else {}
                    if process.returncode or old.get("fingerprint")!=d.get("fingerprint") or old.get("code_release")!=commit or old.get("data_commit")!=d.get("data_commit"):
                        old={"status":"BLOCKED","error":"fresh Dashboard gate unavailable"}
                result["data_gate"]={k:old.get(k) for k in ("status","checked_rows","summary","failed","code_release","os","error")}
            except (OSError,ValueError,subprocess.TimeoutExpired,KeyError):result["data_gate"]={"status":"BLOCKED","error":"Dashboard acceptance unavailable"}
            stamp(base/"status.json",result)
        if result.get("data_sync",{}).get("status")=="BLOCKED":
            result["data_gate"]={"status":"BLOCKED","error":"current data verification blocked"}
            stamp(base/"status.json",result)
        if background:
            result["invocation"]={"kind":"LAUNCHD","label":LABEL,"pid":os.getpid(),"ppid":os.getppid(),"started_at":started,"finished_at":datetime.now(timezone.utc).isoformat()}
            stamp(base/"background-status-v313.json",result)
            stamp(base/"status.json",result)
        return result
def install(repo,base):
    if sys.platform!="darwin":raise ValueError("LaunchAgent installation requires macOS")
    py=repo/"event_lab_v1/.venv312/bin/python"
    if not py.is_file():raise ValueError("existing .venv312 unavailable")
    helper=base/"tools/sync_notebooks.py";atomic(helper,Path(__file__).read_bytes())
    plist=Path.home()/"Library/LaunchAgents"/(LABEL+".plist")
    spec=dict(Label=LABEL,ProgramArguments=[str(py),str(helper),"--repo",str(repo),"--base",str(base)],RunAtLoad=True,StartInterval=3600,StartCalendarInterval=[dict(Hour=9,Minute=40),dict(Hour=10,Minute=40)],StandardOutPath=str(base/"sync.stdout.log"),StandardErrorPath=str(base/"sync.stderr.log"),EnvironmentVariables={"PATH":"/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"})
    # Only manage dedicated Notebook job. Do not modify QSI or data jobs.
    subprocess.run(["launchctl","bootout",f"gui/{os.getuid()}/{LABEL}"],capture_output=True)
    atomic(plist,plistlib.dumps(spec))
    subprocess.run(["launchctl","bootstrap",f"gui/{os.getuid()}",str(plist)],check=True)
def main():
    p=argparse.ArgumentParser();p.add_argument("--repo",type=Path,default=Path.home()/"z-event-lab");p.add_argument("--base",type=Path,default=Path.home()/".ztrader-eventlab/notebook-sync");p.add_argument("--install",action="store_true");p.add_argument("--open",action="store_true");p.add_argument("--dashboard",action="store_true");p.add_argument("--install-dashboard-launcher",action="store_true");a=p.parse_args()
    repo=a.repo.resolve();base=a.base.resolve()
    r=sync(repo,base);print(json.dumps(r,ensure_ascii=False),flush=True)
    if r["status"]!="SYNCED":
        current=base/"current"
        if not a.dashboard or not current.is_symlink():raise SystemExit(1)
        target=current.resolve();commit=json.loads((target/"release.json").read_text())["commit"]
        if not verify_release(target,commit):raise SystemExit("Offline release failed verification")
        r.update(release=str(target),commit=commit)
    if a.install_dashboard_launcher:
        py=repo/"event_lab_v1/.venv312/bin/python";helper=base/"tools/sync_notebooks.py"
        atomic(helper,Path(__file__).read_bytes())
        shortcut=Path.home()/"Desktop/Open Z Event Lab.command"
        atomic(shortcut,("#!/bin/bash\nexec "+shlex.quote(str(py))+" "+shlex.quote(str(helper))+" --repo "+shlex.quote(str(repo))+" --base "+shlex.quote(str(base))+" --dashboard\n").encode())
        shortcut.chmod(0o700);print("DASHBOARD_LAUNCHER",shortcut,flush=True)
    if a.dashboard:
        if sys.platform=="darwin" and subprocess.run(["launchctl","print",f"gui/{os.getuid()}/ai.ztrader.eventlab.dashboard-v29"],capture_output=True).returncode==0:
            for _ in range(30):
                try:
                    ep=json.loads((base/"dashboard_endpoint.json").read_text());url=ep["url"]
                    if ep["release"]==r["commit"] and re.fullmatch(r"http://127\.0\.0\.1:[0-9]{1,5}/",url):
                        op=urllib.request.build_opener(urllib.request.ProxyHandler({}))
                        with op.open(url,timeout=2) as response:
                            token=re.search(rb'name="zel-token" content="([^"]+)"',response.read())[1].decode()
                        request=urllib.request.Request(url+"api/overview",data=b"{}",headers={"Content-Type":"application/json","X-ZEL-Token":token})
                        with op.open(request,timeout=5) as response:running=json.load(response)
                        if running["release"]==r["commit"]:
                            webbrowser.open(url);return
                except (OSError,ValueError,KeyError,TypeError):pass
                time.sleep(1)
            raise SystemExit("Managed Dashboard not ready; check dashboard-v29 logs")
        app=Path(r["release"])/"event_lab_v1"
        py=repo/"event_lab_v1/.venv312/bin/python"
        env={**os.environ,"EVENTLAB_STATE":str(Path.home()/".ztrader-eventlab"),"EVENTLAB_RELEASE_SHA":r["commit"]}
        os.execve(str(py),[str(py),str(app/"dashboard_server.py"),"--sync-base",str(base)],env)
    if a.install:install(repo,base)
    if launchd_invocation() and (r.get("remote_auth",{}).get("status")!="PASS" or r.get("data_gate",{}).get("status")!="PASS"):raise SystemExit(2)
    if a.open:
        root=Path(r["release"])/"event_lab_v1/notebooks"
        py=repo/"event_lab_v1/.venv312/bin/python"
        env={**os.environ,"EVENTLAB_STATE":str(Path.home()/".ztrader-eventlab"),"EVENTLAB_RELEASE_SHA":r["commit"]}
        os.execve(str(py),[str(py),"-m","jupyterlab","--ServerApp.ip=127.0.0.1",f"--ServerApp.root_dir={root}","--port=8892"],env)
if __name__=="__main__":main()
