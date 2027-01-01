"""Explicit zero-cost, hash-pinned archive restore into existing Event Lab state.
Never overwrite a mismatched existing file; no external paid fallback.
"""
import argparse,json,os,tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from backtest_v12 import BASE,MANIFEST,blob_check
from backtest_v11 import fetch
from backtest_v14 import CROSS
from backtest_v17 import EXTRA
def plan(state):
    entries=[]
    for name,s in MANIFEST["files"].items():
        if name=="underlying_prices.parquet" or name.startswith("options_") and int(name[-12:-8])>=2016:
            entries.append((state/"raw/archive"/name,BASE+MANIFEST["commit"]+"/spy/"+name,s))
    for manifest,folder in ((CROSS,"raw/cross_v14"),(EXTRA,"raw/v17_staged/archive")):
        for name,s in manifest["files"].items():entries.append((state/folder/name,BASE+manifest["commit"]+"/"+name,s))
    return entries
def one(entry,download):
    path,url,pin=entry
    if blob_check(path,pin):return dict(path=str(path),status="MATCH",bytes=pin["bytes"])
    if path.exists():return dict(path=str(path),status="MISMATCH_EXISTING",bytes=pin["bytes"])
    if not download:return dict(path=str(path),status="MISSING",bytes=pin["bytes"])
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(prefix=".v27-",dir=path.parent);os.close(fd);stage=Path(name)
    try:
        fetch(url,stage)
        if not blob_check(stage,pin):raise ValueError("pin mismatch")
        # exclusive hard link prevents overwriting a concurrent writer
        try:os.link(stage,path)
        except FileExistsError:
            if not blob_check(path,pin):raise ValueError("concurrent mismatch")
        return dict(path=str(path),status="MATCH",bytes=pin["bytes"])
    except Exception as exc:return dict(path=str(path),status="BLOCKED",error=str(exc)[:160],bytes=pin["bytes"])
    finally:stage.unlink(missing_ok=True)
def run(state,download=False):
    with ThreadPoolExecutor(max_workers=3) as pool:rows=list(pool.map(lambda e:one(e,download),plan(state)))
    return dict(complete=all(r["status"]=="MATCH" for r in rows),files=len(rows),verified=sum(r["status"]=="MATCH" for r in rows),expected_bytes=sum(r["bytes"] for r in rows),rows=rows,scope="STATIC_2016_2025_ARCHIVE_ONLY; macro vintage inputs and live feed separate")
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");p.add_argument("--download",action="store_true");a=p.parse_args();r=run(a.state,a.download);print(json.dumps(r,indent=2));raise SystemExit(0 if r["complete"] else 2)
