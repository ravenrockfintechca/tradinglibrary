"""Explicit offline preparation only; never installs a scheduler."""
import argparse
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from backtest_v13 import calendar
from backtest_v11 import fetch
from macro_surprise_v16 import URL,verified_file
def prepare(root,ext,raw):
    raw.mkdir(parents=True,exist_ok=True)
    p=raw/"forex_factory_cache.csv"
    if not verified_file(p):
        tmp=p.with_suffix(".candidate")
        try:
            fetch(URL,tmp)
            if not verified_file(tmp):raise ValueError("Pinned forecast snapshot mismatch")
            tmp.replace(p)
        finally:tmp.unlink(missing_ok=True)
    folder=raw/"bls";folder.mkdir(exist_ok=True)
    cal,_=calendar(ext,root/"raw")
    names=[("cpi" if r.family=="CPI" else "empsit")+"_"+r.date.strftime("%m%d%Y")+".htm" for r in cal.itertuples() if r.family in ("CPI","NFP") and "2016-01-01"<=str(r.date.date())<="2025-04-07"]
    def one(name):
        p=folder/name
        if p.exists():return name,"existing"
        tmp=p.with_suffix(".candidate")
        try:
            fetch("https://www.bls.gov/news.release/archives/"+name,tmp)
            tmp.replace(p);return name,"fetched"
        except Exception as e:return name,type(e).__name__
        finally:tmp.unlink(missing_ok=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        for name,status in pool.map(one,names):print(name,status,flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");p.add_argument("--extended",type=Path);p.add_argument("--macro",type=Path);a=p.parse_args()
    prepare(a.state,a.extended or a.state/"raw/v13",a.macro or a.state/"raw/v17_staged")
