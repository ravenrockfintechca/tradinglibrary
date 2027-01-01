"""Hash-bound historical restoration. Never changes original raw or backtest data."""
import argparse,json,hashlib,os,tempfile,shutil
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from cockpit_core import APP,REGISTRY,Params,evaluate,verify,sha
from historical_v27 import PINS,summary
from restore_archive_v27 import run as archive
from backtest_v11 import fetch,USMPD,digest
from backtest_v13 import BLS,ECB,BOJ,RATES
from backtest_v18 import GOLD,source_url
from macro_surprise_v16 import URL
def evidence(v):
    p=APP/f"V{v}_EVIDENCE.json"
    if v in PINS and sha(p)!=PINS[v]:raise ValueError("evidence changed")
    return json.loads(p.read_text())
def macro_plan():
    a=evidence(17)["macro_source_manifest"]; b=evidence(18)
    out={"raw/v17_staged/forex_factory_cache.csv":(URL,a["snapshot_sha256"])}
    for n,h in a["bls_files"].items():out["raw/v17_staged/bls/"+n]=("https://www.bls.gov/news.release/archives/"+n,h)
    for n,h in a["official_event_sources"].items():
        url=USMPD if n=="USMPD.xlsx" else ECB if n=="ECB.xlsx" else BLS["CPI"] if n=="cpi.html" else BLS["NFP"] if n=="nfp.html" else BOJ.format(year=n[4:8])
        out[("raw/" if n=="USMPD.xlsx" else "raw/v13/")+n]=(url,h)
    out["raw/v13/rates.csv"]=(RATES,b["event_source_hashes"]["rates.csv"])
    for n,h in b["source_hashes"].items():out["raw/v18_staged/"+n]=(GOLD[n][0] if n in GOLD else source_url(n[:-4]),h)
    return out
def one(state,item,download):
    rel,(url,pin)=item;p=state/rel
    if p.is_file():return {"path":rel,"status":"MATCH" if digest(p)==pin else "MISMATCH_EXISTING"}
    if not download:return {"path":rel,"status":"MISSING"}
    p.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=p.parent) as td:
        tmp=Path(td)/"source"
        try:
            fetch(url,tmp)
            if digest(tmp)!=pin:return {"path":rel,"status":"VINTAGE_MISMATCH"}
            try:os.link(tmp,p)
            except FileExistsError:
                if digest(p)!=pin:return {"path":rel,"status":"MISMATCH_EXISTING"}
            return {"path":rel,"status":"MATCH"}
        except Exception as exc:return {"path":rel,"status":"BLOCKED","error":type(exc).__name__}
VAULT="macro-vintage-v331"
def macro_root(state):
    """Frozen vintage, once initialized, is never substituted with mutable live inputs."""
    p=state/VAULT
    if p.is_symlink() or (p.exists() and not p.is_dir()):raise ValueError("invalid macro vintage directory")
    return p if p.exists() else state
def audit(state,download=False):
    a=archive(state,download)
    root=macro_root(state)
    with ThreadPoolExecutor(max_workers=6) as pool:
        rows=list(pool.map(lambda i:one(root,i,download),macro_plan().items()))
    return {"archive":a,"macro":rows,"macro_verified":sum(r["status"]=="MATCH" for r in rows),"macro_required":len(rows),"complete":a["complete"] and all(r["status"]=="MATCH" for r in rows)}
def output_pins(v):
    if v in (17,18,19):
        return {Path(p).name:h for p,h in evidence(20)["input_hashes"].items() if p.startswith(f"backtest_v{v}/")}
    a=evidence(v)
    return a.get("output_sha256",a.get("output_hashes",{}))
def rows_checked(state,s):
    """Original row files must match published hashes, not mere existence."""
    v=s.version;root=Path(state)/f"backtest_v{v}"
    names=([f"{t}_trades.csv" for t in ("SPY","QQQ","IWM")] if s.legacy else ["selections.csv"])
    pins=output_pins(v) if v in PINS else evidence(v).get("output_sha256",{})
    if v==19:return False # Original annual decision table not pinned; reconstructed separately.
    return all(n in pins and (root/n).is_file() and not (root/n).is_symlink() and sha(root/n)==pins[n] for n in names)
def reconcile(state):
    out=[]
    for s in REGISTRY.values():
        if s.version not in PINS:continue
        try:
            from rows_v28 import checked_legacy
            r,_,_=checked_legacy(state,s);m=r["metrics"];a=summary(s.id)["result"]["metrics"]
            if m["n"]!=a["n"] or abs(m["net_pnl"]-a["net_pnl"])>.01:raise ValueError("historical count/PnL mismatch")
            out.append(dict(strategy=s.id,status="ROW_RECONCILED",n=m["n"],net_pnl=m["net_pnl"]))
        except Exception as e:out.append(dict(strategy=s.id,status="BLOCKED",reason=str(e)[:160]))
    return out
def replay(state,output):
    """Fresh separate research workspace. Require every frozen input byte first."""
    if output.exists():raise ValueError("output already exists; use a new directory")
    x=audit(state)
    if not x["complete"]:raise ValueError(f"inputs incomplete: archive {x['archive']['verified']}/{x['archive']['files']}; macro {x['macro_verified']}/{x['macro_required']}")
    output.mkdir(parents=True)
    # Copy only the pinned inputs. No links to mutable owner files.
    from restore_archive_v27 import plan
    for p,_,_ in plan(state):
        q=output/p.relative_to(state);q.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,q)
    for rel in macro_plan():
        q=output/rel;q.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(macro_root(state)/rel,q)
    if not audit(output)["complete"]:raise ValueError("staged inputs changed")
    from backtest_v17 import run as v17
    from backtest_v18 import run as v18
    from backtest_v19 import run as v19
    from backtest_v20 import run as v20
    from expand_v21 import run as expand
    from backtest_v21 import run as v21
    from replay_v22 import run as replay22
    from qualify_v22 import run as v22
    ext=output/"raw/v13"; arc=output/"raw/v17_staged/archive"
    v17(output,ext,output/"raw/v17_staged",arc);v18(output,ext,output/"raw/v18_staged",arc);v19(output,ext,output/"raw/v18_staged",arc)
    v20(output);expand(output,ext,arc);v21(output);replay22(output,ext,arc);v22(output)
    return reconcile(output)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");p.add_argument("--download",action="store_true");p.add_argument("--replay",type=Path);a=p.parse_args()
    r=replay(a.state,a.replay) if a.replay else audit(a.state,a.download)
    print(json.dumps(r,indent=2));raise SystemExit(0 if (all(x["status"]=="ROW_RECONCILED" for x in r) if isinstance(r,list) else r["complete"]) else 2)
