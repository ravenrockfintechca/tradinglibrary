"""Mac recovery: exact known files/bundles first, then original URLs, no substitutions."""
import argparse,json,os,hashlib,shutil,tempfile,fcntl
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from integrity_v28 import macro_plan,audit,one,replay
from macro_bridge_v29 import import_bundle,safe
from backtest_v11 import digest
from shadow_v27 import atomic
NAMES=("ZEL_V29_BLS_217_frozen.zip","ZEL_V29_macro_7_frozen.zip","ZEL_macro_mac_exact.zip")
def recover(state,download=False,bundles=()):
    state.mkdir(parents=True,exist_ok=True);out=[]
    with (state/"macro-v30.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        for p in bundles:
            if p.is_file():out.extend(import_bundle(state,p,True))
        pins=macro_plan();need={rel:(url,h) for rel,(url,h) in pins.items() if not (state/rel).is_file() or digest(state/rel)!=h}
        # Search only known raw subtree and exact expected basenames, not home or credentials.
        names={Path(rel).name for rel in need};candidates={}
        if (state/"raw").is_dir():
            for p in (state/"raw").rglob("*"):
                if p.name in names and p.is_file() and not p.is_symlink():candidates.setdefault(p.name,[]).append(p)
        for rel,(_,h) in need.items():
            dest=safe(state,rel)
            for p in candidates.get(dest.name,[]):
                if p==dest or digest(p)!=h:continue
                # Reuse the same bridge/quarantine, even for local files.
                import zipfile
                with tempfile.TemporaryDirectory() as td:
                    z=Path(td)/"local.zip"
                    with zipfile.ZipFile(z,"w") as f:f.write(p,rel)
                    out.extend(import_bundle(state,z,True))
                break
        if download:
            todo=[(r,v) for r,v in pins.items() if not (state/r).exists()]
            with ThreadPoolExecutor(max_workers=3) as pool:out.extend(pool.map(lambda item:one(state,item,True),todo))
        result=audit(state);result["recovery_actions"]=out;atomic(state/"integrity-v30.json",result)
        return result
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");p.add_argument("--download",action="store_true");p.add_argument("--bundle",type=Path,action="append",default=[]);p.add_argument("--replay",type=Path);a=p.parse_args()
    defaults=[d/n for d in (Path.home()/"Downloads",Path.home()/"Desktop") for n in NAMES]
    r=recover(a.state,a.download,[*a.bundle,*defaults]);print(json.dumps(dict(macro_verified=r["macro_verified"],macro_required=r["macro_required"],archive_verified=r["archive"]["verified"],complete=r["complete"],missing=[x for x in r["macro"] if x["status"]!="MATCH"]),indent=2),flush=True)
    if not r["complete"]:raise SystemExit(2)
    if a.replay:
        rows=replay(a.state,a.replay);atomic(a.replay/"reconciliation-v30.json",rows);print(json.dumps(rows,indent=2));raise SystemExit(0 if all(x["status"]=="ROW_RECONCILED" for x in rows) else 3)
