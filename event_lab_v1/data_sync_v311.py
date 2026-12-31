"""Private Git data release, exact hash pins, local-only restore. No credentials stored."""
import argparse,fcntl,hashlib,json,os,re,subprocess,tempfile,time,shutil,shlex
from pathlib import Path
from datetime import datetime,timezone
from integrity_v28 import audit,macro_plan,reconcile
from restore_archive_v27 import plan
from macro_bridge_v29 import import_bundle,safe
from row_bundle_v31 import install,required
from shadow_v27 import atomic
PART=720000
BUNDLES={"macro":(20396858,"57f7ed34acf50052b8cb8ff561a4ce54a93309394cbccc965840579d0d4651ee"),"rows":(385400,"2900fcf50b5c83de5f486a34e8edd89e4d9a7833f736e3de9299e9614bf95ae7")}
CONFIG="data-sync-v311.config.json"
STATUS="data-sync-v311.json"
REMOTE_STATUS="data-remote-v312.json"
def now():return datetime.now(timezone.utc).isoformat()
def validate(c):
    if set(c)!={"remote","branch","commit"}:raise ValueError("invalid data config")
    if not re.fullmatch(r"(?:https://github\.com/|git@github\.com:)[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\.git",c["remote"]):raise ValueError("GitHub credential-free repository URL required")
    if not re.fullmatch(r"data/event-lab-v31-[0-9-]+",c["branch"]) or not re.fullmatch(r"[0-9a-f]{40}",c["commit"]):raise ValueError("invalid branch or commit pin")
    return c
def git(repo,*args,timeout=180):
    env={**os.environ,"GIT_TERMINAL_PROMPT":"0","GIT_SSH_COMMAND":"ssh -o BatchMode=yes -o StrictHostKeyChecking=yes","GCM_INTERACTIVE":"Never","GH_PROMPT_DISABLED":"1"}
    variants=[[]]
    # Only this process uses the CLI credential helper; never change global Git settings.
    if any(v.startswith("https://github.com/") for v in args):
        gh=shutil.which("gh")
        if gh:
            try:
                if subprocess.run([gh,"auth","status","--hostname","github.com"],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=15).returncode==0:
                    variants.insert(0,["-c","credential.helper=","-c","credential.helper=!"+shlex.quote(gh)+" auth git-credential"])
            except (OSError,subprocess.TimeoutExpired):pass
    for flags in variants:
        try:return subprocess.check_output(["git","-C",str(repo),*flags,*args],env=env,stderr=subprocess.DEVNULL,timeout=timeout)
        except (OSError,subprocess.CalledProcessError,subprocess.TimeoutExpired):pass
    raise ValueError("Git operation failed: "+args[0]+"; verify private repository/network access")
def probe_remote(state,c,force=False,probe=git):
    """Daily exact-branch check independent of verified local data; no secret output."""
    c=validate(c);target=state/REMOTE_STATUS
    try:old=json.loads(target.read_text())
    except (OSError,ValueError):old={}
    age=time.time()-old.get("checked_epoch",0)
    if not force and old.get("commit")==c["commit"] and old.get("branch")==c["branch"] and old.get("remote")==c["remote"] and 0<=age<(86400 if old.get("status")=="PASS" else 3600):return c,old
    prefix="git@github.com:" if c["remote"].startswith("https://") else "https://github.com/"
    suffix=c["remote"].split("github.com",1)[1][1:]
    candidates=[c["remote"],prefix+suffix]
    status="AUTH_OR_NETWORK_BLOCKED";remote=c["remote"]
    for candidate in candidates:
        try:response=probe(state,"ls-remote","--exit-code",candidate,"refs/heads/"+c["branch"],timeout=25).decode().strip().splitlines()
        except (ValueError,OSError,subprocess.TimeoutExpired):continue
        expected=c["commit"]+"\trefs/heads/"+c["branch"]
        if response!=[expected]:status="PIN_MISMATCH";break
        status="PASS";remote=candidate;break
    updated={**c,"remote":remote}
    if status=="PASS" and updated!=c:atomic(state/CONFIG,updated)
    result=dict(status=status,commit=c["commit"],branch=c["branch"],remote=remote,transport="SSH" if remote.startswith("git@") else "HTTPS",checked_epoch=time.time(),checked_at=now())
    atomic(target,result);return updated,result
def fingerprint(state):
    paths=[safe(state,n) for n in list(macro_plan())+list(required())]+[p for p,_,_ in plan(state)]
    f=[]
    for p in paths:
        try:
            st=p.stat();f.append([str(p.relative_to(state)),st.st_size,st.st_mtime_ns,st.st_ctime_ns,st.st_ino])
        except FileNotFoundError:f.append([str(p.relative_to(state)),None])
    return hashlib.sha256(json.dumps(f,separators=(",",":")).encode()).hexdigest()
def assemble(repo,commit,dest):
    out={}
    for name,(size,pin) in BUNDLES.items():
        p=dest/(name+".zip");h=hashlib.sha256();n=0
        with p.open("xb") as f:
            for i in range((size+PART-1)//PART):
                b=git(repo,"show",f"{commit}:bundles/{name}/{i:03d}.part")
                if len(b)!=min(PART,size-i*PART):raise ValueError("chunk size mismatch")
                f.write(b);h.update(b);n+=len(b)
        if n!=size or h.hexdigest()!=pin:raise ValueError("archive SHA mismatch "+name)
        out[name]=p
    return out
def fetch_bundles(c,dest):
    repo=dest/"git";repo.mkdir();git(repo,"init","--bare")
    git(repo,"fetch","--depth=1","--no-tags",c["remote"],"refs/heads/"+c["branch"])
    commit=git(repo,"rev-parse","FETCH_HEAD").decode().strip()
    if commit!=c["commit"]:raise ValueError("private data branch differs from pinned release")
    return assemble(repo,commit,dest)
def status_from(state,code,c):
    a=audit(state);atomic(state/"integrity-v30.json",a);rows=reconcile(state)
    n=sum(r["status"]=="ROW_RECONCILED" for r in rows)
    return dict(status="VERIFIED" if a["complete"] and n==32 else "BLOCKED",code_release=code,data_commit=c["commit"],macro_verified=a["macro_verified"],macro_required=a["macro_required"],archive_verified=a["archive"]["verified"],archive_required=a["archive"]["files"],rows_reconciled=n,rows_required=32,fingerprint=fingerprint(state),at=now())
def run(state,c,code,fetch=fetch_bundles):
    state=state.resolve();state.mkdir(parents=True,exist_ok=True);c=validate(c)
    with (state/"data-sync-v311.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        target=state/STATUS
        try:
            old=json.loads(target.read_text()) if target.is_file() else {}
            if old.get("status")=="VERIFIED" and old.get("data_commit")==c["commit"] and old.get("code_release")==code and old.get("fingerprint")==fingerprint(state):
                return {**old,"mode":"UNCHANGED"}
            atomic(target,dict(status="VERIFYING",code_release=code,data_commit=c["commit"],at=now()))
            before=status_from(state,code,c)
            if before["status"]=="VERIFIED":atomic(target,before);return before
            with tempfile.TemporaryDirectory(prefix=".data-v311-",dir=state) as td:
                paths=fetch(c,Path(td));import_bundle(state,paths["macro"],repair=True);install(state,paths["rows"])
            result=status_from(state,code,c);atomic(target,result);return result
        except Exception as exc:
            result=dict(status="BLOCKED",code_release=code,data_commit=c["commit"],error=f"{type(exc).__name__}: {str(exc)[:220]}",at=now());atomic(target,result);return result
def main():
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");p.add_argument("--code-release");p.add_argument("--check-auth",action="store_true");p.add_argument("--configure",nargs=3,metavar=("REMOTE","BRANCH","COMMIT"));a=p.parse_args();state=a.state.resolve();state.mkdir(parents=True,exist_ok=True)
    if a.configure:
        c=validate(dict(zip(("remote","branch","commit"),a.configure)));atomic(state/CONFIG,c)
    elif not (state/CONFIG).is_file():print(json.dumps(dict(status="NOT_CONFIGURED")));return
    else:c=validate(json.loads((state/CONFIG).read_text()))
    code=a.code_release
    if not code:
        p=Path(__file__).resolve().parents[1]/"release.json";code=json.loads(p.read_text())["commit"] if p.is_file() else "manual"
    c,remote=probe_remote(state,c,force=a.check_auth or bool(a.configure));r=run(state,c,code);print(json.dumps({**r,"remote_auth":remote["status"],"remote_checked_at":remote["checked_at"],"transport":remote["transport"]}),flush=True);raise SystemExit(0 if r["status"]=="VERIFIED" and (not a.check_auth or remote["status"]=="PASS") else 2)
if __name__=="__main__":main()
