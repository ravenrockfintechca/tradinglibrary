"""Private Git data release, exact hash pins, local-only restore. No credentials stored."""
import argparse,fcntl,hashlib,json,os,re,subprocess,tempfile,time,shutil,shlex
from pathlib import Path
from datetime import datetime,timezone
from integrity_v28 import audit,macro_plan,reconcile,macro_root,VAULT
from restore_archive_v27 import plan
from macro_bridge_v29 import import_bundle,safe
from row_bundle_v31 import install,required
from shadow_v27 import atomic
PART=720000
BUNDLES={"macro":(20396858,"57f7ed34acf50052b8cb8ff561a4ce54a93309394cbccc965840579d0d4651ee"),"rows":(385400,"2900fcf50b5c83de5f486a34e8edd89e4d9a7833f736e3de9299e9614bf95ae7")}
SUPPLEMENT_BRANCH="data/event-lab-macro-supplement-v331-2027-01-01"
SUPPLEMENT_COMMIT="7dc41457a7647fe6be88170415ff0b244fbdaa07"
SUPPLEMENT=(10994587,"568a990f7dfddb5f5b066b7d719510bbbd9e1d3eecf61d3aa9d4b302f8dc5f8d")
SUPPLEMENT_MEMBERS=frozenset(['raw/USMPD.xlsx', 'raw/v13/ECB.xlsx', 'raw/v13/boj_2011.html', 'raw/v13/boj_2012.html', 'raw/v13/boj_2013.html', 'raw/v13/boj_2014.html', 'raw/v13/boj_2015.html', 'raw/v13/boj_2016.html', 'raw/v13/boj_2017.html', 'raw/v13/boj_2018.html', 'raw/v13/boj_2019.html', 'raw/v13/boj_2020.html', 'raw/v13/boj_2021.html', 'raw/v13/boj_2022.html', 'raw/v13/boj_2023.html', 'raw/v13/boj_2024.html', 'raw/v13/boj_2025.html', 'raw/v13/rates.csv', 'raw/v17_staged/forex_factory_cache.csv', 'raw/v18_staged/DGS10.csv', 'raw/v18_staged/DGS2.csv', 'raw/v18_staged/DGS30.csv', 'raw/v18_staged/DGS5.csv', 'raw/v18_staged/DTWEXBGS.csv', 'raw/v18_staged/XAUUSD.csv', 'raw/v18_staged/gold2025.csv'])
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
    paths=[safe(macro_root(state),n) for n in macro_plan()]+[safe(state,n) for n in required()]+[p for p,_,_ in plan(state)]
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
def seed_vault(state):
    """Copy only exact bytes; do not mutate or hard-link the live source directory."""
    root=safe(state,VAULT);root.mkdir(exist_ok=True)
    from backtest_v11 import digest
    for rel,(_,pin) in macro_plan().items():
        dest=safe(root,rel)
        if dest.exists():continue
        source=safe(state,rel)
        if not source.is_file() or digest(source)!=pin:continue
        dest.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=dest.parent,delete=False) as f:
            tmp=Path(f.name)
            with source.open("rb") as src:shutil.copyfileobj(src,f)
        try:
            if digest(tmp)==pin:os.replace(tmp,dest)
        finally:tmp.unlink(missing_ok=True)
    return root
def fetch_supplement(c,dest):
    # This private supplement was published from the owner's exact 26-file archive.
    if c["remote"] not in ("https://github.com/ravenrockfintechca/ztraderresearch.git","git@github.com:ravenrockfintechca/ztraderresearch.git"):
        raise ValueError("supplement repository not approved")
    repo=dest/"supplement-git";repo.mkdir();git(repo,"init","--bare")
    git(repo,"fetch","--depth=1","--no-tags",c["remote"],"refs/heads/"+SUPPLEMENT_BRANCH)
    if git(repo,"rev-parse","FETCH_HEAD").decode().strip()!=SUPPLEMENT_COMMIT:raise ValueError("supplement commit mismatch")
    size,pin=SUPPLEMENT;p=dest/"supplement.zip";h=hashlib.sha256();n=0
    with p.open("xb") as f:
        for i in range((size+PART-1)//PART):
            b=git(repo,"show",f"{SUPPLEMENT_COMMIT}:macro-supplement/{i:03d}.part")
            if len(b)!=min(PART,size-i*PART):raise ValueError("supplement chunk size")
            f.write(b);h.update(b);n+=len(b)
    if n!=size or h.hexdigest()!=pin:raise ValueError("supplement SHA mismatch")
    return p
def status_from(state,code,c):
    start=fingerprint(state)
    a=audit(state);atomic(state/"integrity-v30.json",a);rows=reconcile(state)
    end=fingerprint(state)
    n=sum(r["status"]=="ROW_RECONCILED" for r in rows)
    problems=[{"path":x["path"],"status":x["status"]} for x in a["macro"] if x["status"]!="MATCH"]
    return dict(status="VERIFIED" if a["complete"] and n==32 and start==end else "BLOCKED",code_release=code,data_commit=c["commit"],macro_verified=a["macro_verified"],macro_required=a["macro_required"],archive_verified=a["archive"]["verified"],archive_required=a["archive"]["files"],rows_reconciled=n,rows_required=32,macro_vault=VAULT,macro_problems=problems,fingerprint=end,at=now(),error="inputs changed during audit" if start!=end else ("macro, archive or row gate incomplete" if not a["complete"] or n!=32 else None))
def run(state,c,code,fetch=fetch_bundles,supplement=fetch_supplement):
    state=state.resolve();state.mkdir(parents=True,exist_ok=True);c=validate(c)
    with (state/"data-sync-v311.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        target=state/STATUS
        try:
            old=json.loads(target.read_text()) if target.is_file() else {}
            if old.get("status")=="VERIFIED" and old.get("macro_vault")==VAULT and (state/VAULT).is_dir() and old.get("data_commit")==c["commit"] and old.get("code_release")==code and old.get("fingerprint")==fingerprint(state):
                return {**old,"mode":"UNCHANGED"}
            atomic(target,dict(status="VERIFYING",code_release=code,data_commit=c["commit"],at=now()))
            root=seed_vault(state)
            before=status_from(state,code,c)
            if before["status"]=="VERIFIED":atomic(target,before);return before
            with tempfile.TemporaryDirectory(prefix=".data-v311-",dir=state) as td:
                # Recover from the original 219-file data release first. Neither bundle
                # is allowed to overwrite mutable live inputs.
                missing={x["path"] for x in before["macro_problems"]}
                if missing-SUPPLEMENT_MEMBERS or before["rows_reconciled"]!=32:
                    paths=fetch(c,Path(td))
                    if missing-SUPPLEMENT_MEMBERS:import_bundle(root,paths["macro"],repair=True)
                    if before["rows_reconciled"]!=32:install(state,paths["rows"])
                if missing & SUPPLEMENT_MEMBERS:
                    import_bundle(root,supplement(c,Path(td)),repair=True)
            result=status_from(state,code,c);result["recovery_macro_problems"]=before["macro_problems"];atomic(target,result);return result
        except Exception as exc:
            result=dict(status="BLOCKED",code_release=code,data_commit=c["commit"],error=f"{type(exc).__name__}: {str(exc)[:220]}",at=now())
            try:
                result={**status_from(state,code,c),**result}
            except Exception:pass
            atomic(target,result);return result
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
