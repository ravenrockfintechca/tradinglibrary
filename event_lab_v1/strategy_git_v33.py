"""Private branch only: explicit publish queues immutable validated strategy revisions.
No tokens stored, no prices/results/positions sent, no main/data branch edits.
"""
import argparse,base64,fcntl,json,os,shutil,subprocess,tempfile
from pathlib import Path
from datetime import datetime,timezone
from urllib.parse import quote
from strategy_ide_v33 import canonical,read_revision,HEX,store,digest,spec
REPO="ravenrockfintechca/ztraderresearch"
BRANCH="research/event-lab-user-strategies-v33"
DIR="event-lab-strategies-v33"
def atomic(p,obj):
    p.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:
        tmp=f.name;f.write(canonical(obj))
    os.replace(tmp,p)
def gh(path,method="GET",body=None):
    exe=shutil.which("gh") or next((p for p in ("/opt/homebrew/bin/gh","/usr/local/bin/gh") if Path(p).is_file()),None)
    if not exe:raise ValueError("GH_CLI_UNAVAILABLE")
    args=[exe,"api","--hostname","github.com","-X",method,path]
    if body is not None:args+=["--input","-"]
    p=subprocess.run(args,input=canonical(body) if body is not None else None,capture_output=True,timeout=25,env={**os.environ,"GH_PROMPT_DISABLED":"1","GIT_TERMINAL_PROMPT":"0"})
    if p.returncode or len(p.stdout)>2_000_000:raise ValueError("GITHUB_REQUEST_BLOCKED")
    return json.loads(p.stdout)
def private():
    x=gh("repos/"+REPO)
    if x.get("private") is not True or x.get("full_name","").lower()!=REPO:raise ValueError("PRIVATE_REPOSITORY_REQUIRED")
def branch_sha():
    x=gh("repos/"+REPO+"/git/ref/heads/"+BRANCH)
    sha=x.get("object",{}).get("sha")
    if x.get("ref")!="refs/heads/"+BRANCH or not isinstance(sha,str) or len(sha)!=40 or any(c not in "0123456789abcdef" for c in sha):raise ValueError("INVALID_PRIVATE_REF")
    return sha
def listing(head):
    rows=gh("repos/"+REPO+"/contents/"+DIR+"?ref="+quote(head,safe=""))
    if not isinstance(rows,list) or len(rows)>200:raise ValueError("REPOSITORY_DIRECTORY_LIMIT")
    out={}
    for r in rows:
        name=r.get("name","")
        if r.get("type")!="file" or not name.endswith(".json") or not HEX.fullmatch(name[:-5]) or r.get("path")!=DIR+"/"+name:raise ValueError("unexpected remote revision path")
        out[name[:-5]]=r
    return out
def pull_one(sid,head):
    r=gh("repos/"+REPO+"/contents/"+DIR+"/"+sid+".json?ref="+head)
    if r.get("encoding")!="base64" or r.get("size",999999)>16000:raise ValueError("remote revision encoding/size")
    x=base64.b64decode("".join(r["content"].split()),validate=True)
    s,_=spec(json.loads(x))
    if digest(canonical(s))!=sid:raise ValueError("REMOTE_REVISION_HASH_MISMATCH")
    return s
def queue(state,raw):
    sid,s=store(state,raw);root=state/"strategy-ide-v33";atomic(root/"outbox"/(sid+".json"),s);return sid
def sync(state):
    root=state/"strategy-ide-v33";root.mkdir(parents=True,exist_ok=True)
    with (root/".git.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        result={"status":"BLOCKED","repository":REPO,"branch":BRANCH,"at":datetime.now(timezone.utc).isoformat(),"uploaded":0}
        try:
            private();head=branch_sha();existing=listing(head)
            pending=sorted((root/"outbox").glob("*.json"))
            if len(pending)>200 or len(set(existing)|{p.stem for p in pending})>200:raise ValueError("revision capacity")
            for p in pending:
                s=read_revision(p);sid=p.stem
                if sid not in existing:
                    gh("repos/"+REPO+"/contents/"+DIR+"/"+sid+".json","PUT",{"message":"Z Event Lab research revision "+sid[:12],"branch":BRANCH,"content":base64.b64encode(canonical(s)).decode()})
                    result["uploaded"]+=1
                    head=branch_sha();existing=listing(head)
                if sid not in existing or pull_one(sid,head)!=s:raise ValueError("publish readback mismatch")
                p.unlink()
            # Confirm each immutable revision and never execute remote code.
            known={}
            for sid in existing:
                local=root/"remote"/(sid+".json")
                if local.is_file():
                    s=read_revision(local)
                    # immutable hash name identifies exact canonical payload;
                    # still verify the remote blob hash against canonical bytes.
                    b=canonical(s);blob=hashlib_sha1(b)
                    if existing[sid].get("sha")==blob:known[sid]=s;continue
                known[sid]=pull_one(sid,head)
            if any(p.stem not in known for p in (root/"remote").glob("*.json")):raise ValueError("REMOTE_REVISION_REMOVED")
            for sid,s in known.items():atomic(root/"remote"/(sid+".json"),s)
            result.update(status="SYNCED",head=head,remote_revisions=len(known),pending=0)
        except Exception as e:result.update(error=type(e).__name__+(": "+str(e)[:100] if isinstance(e,ValueError) else ""),pending=len(list((root/"outbox").glob("*.json"))))
        atomic(root/"sync.json",result);return result
def hashlib_sha1(b):
    import hashlib
    return hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest()
def main():
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,required=True);a=p.parse_args();r=sync(a.state);print(json.dumps(r));raise SystemExit(0 if r["status"]=="SYNCED" else 2)
if __name__=="__main__":main()
