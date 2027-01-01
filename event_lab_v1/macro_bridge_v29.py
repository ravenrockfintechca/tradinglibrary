"""Transfer only immutable macro inputs between owner and research machine."""
import argparse,hashlib,json,os,shutil,tempfile,zipfile
from pathlib import Path
from integrity_v28 import macro_plan
from backtest_v11 import digest
def safe(state,rel):
    p=state/rel
    if not p.resolve().is_relative_to(state.resolve()) or any(x.is_symlink() for x in [p,*p.parents] if x!=state.parent and x.is_relative_to(state)):raise ValueError("unsafe path")
    return p
def import_bundle(state,bundle,repair=False):
    pins=macro_plan();out=[]
    with zipfile.ZipFile(bundle) as z:
        names=z.namelist()
        if len(names)!=len(set(names)) or any(n not in pins for n in names):raise ValueError("unexpected zip member")
        # Validate every member before modifying any destination.
        for i in z.infolist():
            if i.file_size>100_000_000:raise ValueError("oversized input")
            if hashlib.sha256(z.read(i)).hexdigest()!=pins[i.filename][1]:raise ValueError("pin mismatch "+i.filename)
        for rel in names:
            p=safe(state,rel);h=pins[rel][1]
            if p.exists() and digest(p)==h:out.append({"path":rel,"status":"MATCH"});continue
            if p.exists() and not repair:out.append({"path":rel,"status":"MISMATCH_EXISTING"});continue
            p.parent.mkdir(parents=True,exist_ok=True)
            if p.exists():
                old=digest(p);q=safe(state,"macro_recovery_v29/quarantine/"+rel+"."+old);q.parent.mkdir(parents=True,exist_ok=True)
                if not q.exists():os.link(p,q)
                if digest(q)!=old:raise ValueError("backup mismatch")
            with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:f.write(z.read(rel));f.flush();os.fsync(f.fileno());tmp=Path(f.name)
            try:
                if p.exists() and repair:os.replace(tmp,p)
                else:os.link(tmp,p)
            finally:tmp.unlink(missing_ok=True)
            out.append({"path":rel,"status":"RESTORED"})
    return out
def export_non_bls(state,bundle):
    if bundle.exists():raise ValueError("export exists")
    rows=[]
    with zipfile.ZipFile(bundle,"x",zipfile.ZIP_DEFLATED) as z:
        for rel,(_,h) in macro_plan().items():
            if "/bls/" in rel:continue
            p=safe(state,rel)
            if p.is_file() and digest(p)==h:
                z.write(p,rel);rows.append(rel)
    return {"exported":rows,"count":len(rows),"scope":"exact non-BLS macro inputs only; no keys or configuration"}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");g=p.add_mutually_exclusive_group(required=True);g.add_argument("--import-bundle",type=Path);g.add_argument("--export-non-bls",type=Path);p.add_argument("--repair-existing",action="store_true");a=p.parse_args();a.state=a.state.resolve()
    r=import_bundle(a.state,a.import_bundle,a.repair_existing) if a.import_bundle else export_non_bls(a.state,a.export_non_bls)
    print(json.dumps(r,indent=2))
