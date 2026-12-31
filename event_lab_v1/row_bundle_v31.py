"""Private transfer only of original hash-pinned strategy row outputs; no overwrite."""
import argparse,json,hashlib,os,tempfile,zipfile,shutil
from pathlib import Path
from integrity_v28 import output_pins,reconcile
from historical_v27 import PINS
from cockpit_core import REGISTRY,sha
from macro_bridge_v29 import safe
def required():
    out={}
    for s in REGISTRY.values():
        if s.version not in PINS:continue
        pins=output_pins(s.version)
        names=[f"{t}_{k}.csv" for t in ("SPY","QQQ","IWM") for k in ("trades","audit")] if s.legacy else ["selections.csv"]
        for n in names:out[f"backtest_v{s.version}/{n}"]=pins[n]
    return out
def export(state,bundle):
    pins=required()
    for n,h in pins.items():
        p=safe(state,n)
        if not p.is_file() or sha(p)!=h:raise ValueError("row pin mismatch "+n)
    rows=reconcile(state)
    if len(rows)!=32 or any(r["status"]!="ROW_RECONCILED" for r in rows):raise ValueError("row reconciliation incomplete")
    with zipfile.ZipFile(bundle,"x",zipfile.ZIP_DEFLATED) as z:
        for n in pins:z.write(state/n,n)
    return {"files":len(pins),"strategies":len(rows),"sha256":sha(bundle)}
def install(state,bundle):
    pins=required()
    with zipfile.ZipFile(bundle) as z,tempfile.TemporaryDirectory(dir=state) as td:
        tmp=Path(td);names=z.namelist()
        if len(names)!=len(pins) or set(names)!=set(pins):raise ValueError("bundle members mismatch")
        for n,h in pins.items():
            info=z.getinfo(n)
            if info.file_size>20_000_000:raise ValueError("row file too large")
            b=z.read(n)
            if hashlib.sha256(b).hexdigest()!=h:raise ValueError("row SHA mismatch "+n)
            p=tmp/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
        rows=reconcile(tmp)
        if len(rows)!=32 or any(r["status"]!="ROW_RECONCILED" for r in rows):raise ValueError("staged row reconciliation failed")
        for n,h in pins.items():
            p=safe(state,n)
            if p.exists() and (not p.is_file() or sha(p)!=h):raise ValueError("existing row conflicts; no overwrite: "+n)
        for n,h in pins.items():
            p=safe(state,n);p.parent.mkdir(parents=True,exist_ok=True)
            if not p.exists():
                try:os.link(tmp/n,p)
                except FileExistsError:
                    if sha(p)!=h:raise ValueError("concurrent row conflict")
    return {"installed_files":len(pins),"strategies":len(rows),"rows":rows}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");g=p.add_mutually_exclusive_group(required=True);g.add_argument("--export",type=Path);g.add_argument("--import-bundle",type=Path);a=p.parse_args();a.state.mkdir(parents=True,exist_ok=True);print(json.dumps(export(a.state,a.export) if a.export else install(a.state,a.import_bundle),indent=2))
