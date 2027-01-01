"""Offline macro surprise research. Consensus snapshot is not point-in-time certified."""
import hashlib,re,argparse
from pathlib import Path
from datetime import datetime
import numpy as np
import pandas as pd
from lxml import html
from backtest_v13 import calendar,ecb_events
from backtest_v11 import fetch
from backtest_v12 import atomic_json,save_rows
URL="https://huggingface.co/datasets/Ehsanrs2/Forex_Factory_Calendar/resolve/main/forex_factory_cache.csv"
SHA="f4e92bca4168cfe6e4598d3d2a69ac933dfd6c7c94550e056498a418e3efaf5e"
MIN_HISTORY=24;HOLDOUT="2023-01-01";LAST="2025-12-31"
def parse_num(x,unit):
    if not isinstance(x,str):return None
    mat=re.fullmatch(r"([+-]?(?:\d+(?:\.\d+)?|\.\d+))"+re.escape(unit),x.strip())
    return float(mat.group(1)) if mat else None
def bls_first(path,family):
    if not path.exists():return None
    s=" ".join(html.fromstring(path.read_bytes()).text_content().split())
    if family=="CPI":
        m=re.search(r"Consumer Price Index for All Urban Consumers\s*\(CPI-U\)\s+(increased|rose|decreased|declined|fell)\s+(\d+(?:\.\d+)?)\s+percent",s,re.I)
        if m:return float(m[2])*(1 if m[1].lower() in ("increased","rose") else -1)
        if re.search(r"Consumer Price Index for All Urban Consumers\s*\(CPI-U\)\s+(?:was unchanged|was flat|was little changed)",s,re.I):return 0.
    else:
        m=re.search(r"Total nonfarm payroll employment\s+(increased|rose|decreased|declined|fell)\s+(?:by\s+)?([\d,]+)",s,re.I)
        if m:return float(m[2].replace(",",""))/1000*(1 if m[1].lower() in ("increased","rose") else -1)
    return None
def verified_file(p):
    return p.exists() and hashlib.sha256(p.read_bytes()).hexdigest()==SHA
def prepare(raw,cal):
    raw.mkdir(parents=True,exist_ok=True);p=raw/"forex_factory_cache.csv"
    if not verified_file(p):
        stage=p.with_suffix(".candidate")
        try:
            fetch(URL,stage)
            if not verified_file(stage):raise ValueError("snapshot SHA mismatch")
            stage.replace(p)
        finally:stage.unlink(missing_ok=True)
    (raw/"bls").mkdir(exist_ok=True)
    # Deliberate staged download only; no scheduler integration.
    for row in cal.itertuples():
        if row.family not in ("CPI","NFP") or not pd.Timestamp(HOLDOUT)<=row.date<=pd.Timestamp("2025-04-07"):continue
        prefix="cpi" if row.family=="CPI" else "empsit";name=prefix+"_"+row.date.strftime("%m%d%Y")+".htm";target=raw/"bls"/name
        if not target.exists():
            try:fetch("https://www.bls.gov/news.release/archives/"+name,target)
            except Exception:pass
def build(root,extended,raw):
    cal,_=calendar(extended,root/"raw");valid={(r.date,r.family) for r in cal.itertuples()}
    rows=[];audit=[]
    p=raw/"forex_factory_cache.csv"
    if verified_file(p):
        d=pd.read_csv(p,dtype=str)
        mappings={"CPI m/m":("CPI","USD","%"),"Non-Farm Employment Change":("NFP","USD","K"),"BOJ Policy Rate":("BOJ","JPY","%")}
        # Source civil date intentionally matched to independent official release dates;
        # midnight placeholders are not timestamps. All signals use event-day US close.
        for title,(family,ccy,unit) in mappings.items():
            x=d[d.Event.eq(title)&d.Currency.eq(ccy)].copy()
            x["date"]=pd.to_datetime(x.DateTime.str[:10],errors="coerce")
            for day,g in x.groupby("date"):
                if (day,family) not in valid:continue
                if len(g)!=1:audit.append({"date":str(day.date()),"family":family,"status":"DUPLICATE"});continue
                a,f=[parse_num(g.iloc[0][k],unit) for k in ("Actual","Forecast")]
                if a is None or f is None:audit.append({"date":str(day.date()),"family":family,"status":"NONEXACT_OR_MISSING"});continue
                status="SNAPSHOT_DATE_MATCH_ONLY"
                if family in ("CPI","NFP"):
                    name=("cpi" if family=="CPI" else "empsit")+"_"+day.strftime("%m%d%Y")+".htm"
                    official=bls_first(raw/"bls"/name,family)
                    if official is not None:status="BLS_ACTUAL_MATCH" if abs(a-official)<1e-7 else "BLS_ACTUAL_MISMATCH"
                    if status=="BLS_ACTUAL_MISMATCH":audit.append({"date":str(day.date()),"family":family,"status":status});continue
                rows.append({"date":day,"family":family,"raw":a-f,"actual":a,"forecast":f,"unit":unit,"source":"FF retrospective snapshot","actual_check":status})
    else:audit.append({"family":"CPI/NFP/BOJ","status":"SNAPSHOT_MISSING_OR_HASH_MISMATCH"})
    # Market-rate surprises: different units, separately standardized, not analyst consensus.
    fed=pd.read_excel(root/"raw/USMPD.xlsx",sheet_name="Monetary Events")
    for r in fed.itertuples():
        day=pd.Timestamp(r.Date).normalize()
        if (day,"FOMC") in valid and pd.notna(r.UST2Y) and r.Unscheduled==0:
            rows.append({"date":day,"family":"FOMC","raw":float(r.UST2Y)*100,"unit":"bp","source":"SF Fed UST2Y monetary event window","actual_check":"OFFICIAL_HIGH_FREQUENCY"})
    for r in ecb_events(extended/"ECB.xlsx").itertuples():
        if (r.date,"ECB") in valid and pd.notna(r.OIS_2Y):rows.append({"date":r.date,"family":"ECB","raw":float(r.OIS_2Y),"unit":"bp","source":"ECB OIS_2Y monetary event window","actual_check":"OFFICIAL_HIGH_FREQUENCY"})
    df=pd.DataFrame(rows).sort_values(["date","family"])
    scores=[]
    for family,g in df.groupby("family"):
        prior=[]
        for r in g.itertuples(index=False):
            h=prior[-60:];sd=float(np.std(h,ddof=1)) if len(h)>=MIN_HISTORY else 0.
            # Zero is neutral, not mean-centred, to preserve hawkish/dovish economic sign.
            z=float(r.raw/sd) if sd>1e-12 else None
            scores.append({**r._asdict(),"z":z,"prior_n":len(h)})
            prior.append(r.raw)
    return pd.DataFrame(scores),audit

def main():
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");p.add_argument("--extended",type=Path);p.add_argument("--macro",type=Path);p.add_argument("--prepare",action="store_true");a=p.parse_args()
    ext=a.extended or a.state/"raw/v13";raw=a.macro or a.state/"raw/v16_staged"
    if a.prepare:prepare(raw,calendar(ext,a.state/"raw")[0])
    d,au=build(a.state,ext,raw);out=a.state/"backtest_v16";out.mkdir(parents=True,exist_ok=True)
    d.to_csv(out/"macro_surprise.csv",index=False);save_rows(out/"macro_reject.csv",au)
    print(d.groupby(["family","actual_check"]).size().to_string())
if __name__=="__main__":main()
