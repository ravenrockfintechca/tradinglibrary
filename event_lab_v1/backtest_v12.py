"""Real historical research only. Reuses V1.1 macro/fundamental rules; no orders or QCC."""
import argparse, fcntl, hashlib, json, os, tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import pyarrow.compute as pc
from backtest_v11 import (USMPD,FRED,SEC_FACTS,START,HOLDOUT,END,fetch,digest,read_events,
                         read_prices,macro_backtest,fundamental_backtest,summarize)
BASE="https://raw.githubusercontent.com/anahatsingh-ui/options-dataset-hist/"
AAPL="https://pubmarks.github.io/datasets/stocks/AAPL/ohlcv.csv"
DOLT="https://www.dolthub.com/api/v1alpha1/post-no-preference/options/master"
MARKETDATA="https://api.marketdata.app/v1/options/chain/SPY/"
MANIFEST=json.loads(Path(__file__).with_name("archive_spy_v12.json").read_text())
COLS=["date","expiration","strike","type","symbol","contract_id","bid","ask","bid_size","ask_size"]

def atomic_json(p,obj):
    p=Path(p); p.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w",dir=p.parent,delete=False) as f:
        name=f.name; json.dump(obj,f,indent=2,allow_nan=False); f.write("\n")
    os.replace(name,p)

def blob_check(path,spec):
    if not path.exists() or path.stat().st_size!=spec["bytes"]: return False
    h=hashlib.sha1(f"blob {spec['bytes']}\0".encode())
    with path.open("rb") as f:
        while b:=f.read(1024*1024): h.update(b)
    return h.hexdigest()==spec["git_blob_sha1"]

def archive(raw,download=False):
    folder=raw/"archive"; folder.mkdir(parents=True,exist_ok=True)
    meta=[]; files=[]
    for name,spec in MANIFEST["files"].items():
        p=folder/name
        if not blob_check(p,spec):
            if not download: raise ValueError("missing or mismatched pinned archive: "+name)
            staged=p.with_suffix(".candidate")
            try:
                fetch(BASE+MANIFEST["commit"]+"/spy/"+name,staged)
                if not blob_check(staged,spec): raise ValueError("archive integrity failure: "+name)
                staged.replace(p)
            finally: staged.unlink(missing_ok=True)
        f=pq.ParquetFile(p); rows=f.metadata.num_rows
        dates=pc.unique(f.read(columns=["date"])["date"]).to_pylist()
        if not dates or None in dates: raise ValueError("invalid archive date")
        meta.append({"file":name,"rows":rows,"bytes":spec["bytes"],"git_blob_sha1":spec["git_blob_sha1"],"sha256":digest(p),"first":min(dates),"last":max(dates),"sessions":len(dates)})
        files.append(p)
    n=sum(x["rows"] for x in meta if x["file"].startswith("options_"))
    if n!=MANIFEST["expected_option_rows"]: raise ValueError(f"option row count {n} disagrees with pinned archive")
    return files,meta,n

def load_underlying(p):
    d=pd.read_parquet(p,columns=["date","symbol","close","adjusted_close"])
    if not d.symbol.eq("SPY").all(): raise ValueError("wrong underlying")
    d["date"]=pd.to_datetime(d.date,errors="raise")
    if d.date.duplicated().any(): raise ValueError("duplicate underlying date")
    if (d[["close","adjusted_close"]]<=0).any().any() or not np.isfinite(d[["close","adjusted_close"]]).all().all(): raise ValueError("bad underlying prices")
    return d.set_index("date").sort_index()

def normalize_contracts(d):
    d=d.copy()
    d["date"]=pd.to_datetime(d.date,errors="raise")
    d["expiry"]=pd.to_datetime(d.expiration,errors="raise")
    d["type"]=d.type.str.lower()
    # Standard root / encoded expiry / call-put / strike; reject adjusted/nonstandard IDs.
    expected="SPY"+d.expiry.dt.strftime("%y%m%d")+d.type.map({"call":"C","put":"P"}).fillna("?")+(d.strike*1000).round().astype("int64").astype(str).str.zfill(8)
    d=d[d.symbol.eq("SPY") & d.contract_id.eq(expected) & d.type.isin(["call","put"]) & (d.expiry>=d.date)]
    if d.duplicated(["date","contract_id"]).any(): raise ValueError("duplicate contract/day")
    return d

def quote_valid(r,side="entry"):
    vals=[r.bid,r.ask,r.bid_size,r.ask_size]
    if not np.isfinite(vals).all() or r.bid<0 or r.ask<=0 or r.bid>r.ask: return False
    if side=="exit": return r.bid>=0 and r.bid_size>0
    return r.bid>0 and r.ask_size>0 and r.bid_size>0 and (r.ask-r.bid)/r.ask<=.25

def load_event_chain(files,events,sessions):
    dates=set()
    for day in events.loc[(events.unscheduled==0)&(events.date>=START)&(events.date<=END),"date"]:
        dates.add(day.strftime("%Y-%m-%d"))
        dates.update(x.strftime("%Y-%m-%d") for x in sessions[sessions<day][-2:])
    chunks=[]; raw_rows=0
    for p in files:
        if not p.name.startswith("options_"): continue
        y=p.stem[-4:]
        ds=sorted(d for d in dates if d.startswith(y))
        if not ds: continue
        d=pd.read_parquet(p,columns=COLS,filters=[("date","in",ds)])
        raw_rows+=len(d)
        chunks.append(normalize_contracts(d))
    chain=pd.concat(chunks,ignore_index=True) if chunks else pd.DataFrame()
    return chain,raw_rows

def replay(events,chain,spot,fee=.65,min_train=15):
    groups={d:g.set_index("contract_id",drop=False) for d,g in chain.groupby("date")}
    sessions=spot.index
    baseline=[]; selected=[]; audit=[]; history=[]
    for e in events.itertuples():
        day=e.date
        if e.unscheduled!=0 or not START<=str(day.date())<=END: continue
        prev=sessions[sessions<day]
        rec={"event":str(day.date())}
        def reject(reason): audit.append({**rec,"status":reason})
        if len(prev)<2 or day not in sessions: reject("NO_SESSION_OR_PRICE"); continue
        signal,entry=prev[-2],prev[-1]
        rec.update(signal=str(signal.date()),entry=str(entry.date()))
        if signal not in groups: reject("NO_SIGNAL_CHAIN"); continue
        # Selection uses ONLY prior signal snapshot, spot unadjusted.
        g=groups[signal]; g=g[(g.expiry>day)&((g.expiry-day).dt.days<=14)]
        g=g[g.apply(quote_valid,axis=1)] if not g.empty else g
        pairs=g.groupby(["expiry","strike"]).filter(lambda x:set(x.type)=={"call","put"} and len(x)==2)
        if pairs.empty: reject("NO_VALID_SIGNAL_PAIR"); continue
        pair_keys=pairs[["expiry","strike"]].drop_duplicates().assign(distance=lambda x:abs(x.strike-float(spot.loc[signal])))
        k=pair_keys.sort_values(["expiry","distance","strike"]).iloc[0]
        ids=list(pairs[(pairs.expiry==k.expiry)&(pairs.strike==k.strike)].contract_id)
        rec.update(expiration=str(k.expiry.date()),strike=float(k.strike),contracts="|".join(sorted(ids)))
        # Gate is known strictly before entry; no look-ahead to exit quality.
        gate=len(history)>=min_train and float(np.mean(history))>0
        if entry not in groups or not set(ids)<=set(groups[entry].index): reject("NO_ENTRY_CHAIN_OR_CONTRACT"); continue
        a=groups[entry].loc[ids]
        if not all(quote_valid(r) for r in a.itertuples()): reject("INVALID_ENTRY_QUOTE"); continue
        debit=float(100*a.ask.sum()+2*fee)
        rec.update(debit_usd=debit,gate=gate,train_n=len(history))
        if day not in groups or not set(ids)<=set(groups[day].index): reject("UNRESOLVED_EXIT"); continue
        b=groups[day].loc[ids]
        if not all(quote_valid(r,"exit") for r in b.itertuples()): reject("UNRESOLVED_EXIT_QUOTE"); continue
        pnl=float(100*b.bid.sum()-2*fee-debit)
        row={**rec,"exit":str(day.date()),"pnl_usd":pnl,"return_net":pnl/debit,"quote_time_basis":"source_claimed_close_no_row_timestamp"}
        baseline.append(row)
        if gate: selected.append(row)
        history.append(row["return_net"])
        audit.append({**rec,"status":"COMPLETED_SELECTED" if gate else "COMPLETED_BASELINE_ONLY"})
    return baseline,selected,audit

def save_rows(path,rows):
    d=pd.DataFrame(rows) if rows else pd.DataFrame(columns=["event","entry","exit","return_net"])
    temp=path.with_suffix(".tmp"); d.to_csv(temp,index=False); temp.replace(path)

def option_summary(rows):
    metrics=summarize(rows)
    for name,group in (("development",[r for r in rows if r["entry"]<HOLDOUT]),("holdout",[r for r in rows if r["entry"]>=HOLDOUT])):
        metrics[name]["pnl_usd_one_straddle_sum"]=float(sum(r["pnl_usd"] for r in group)) if group else None
        metrics[name]["debit_usd_sum"]=float(sum(r["debit_usd"] for r in group)) if group else None
        metrics[name]["median_net_return"]=float(np.median([r["return_net"] for r in group])) if group else None
    return metrics

def refresh_one(url,path,validate,agent="Z Event Lab research"):
    stage=path.with_suffix(path.suffix+".candidate")
    try:
        fetch(url,stage,agent); validate(stage); stage.replace(path)
    finally: stage.unlink(missing_ok=True)

def marketdata_daily(raw,token):
    # 24h-delayed free plan: ask for an explicit date whose close is >=24h old.
    ny=datetime.now(ZoneInfo("America/New_York"))-timedelta(days=1)
    day=ny.date() if ny.hour>=17 else ny.date()-timedelta(days=1)
    while day.weekday()>4: day-=timedelta(days=1)
    path=raw/"marketdata"/f"SPY_{day}.json"
    def verify(j):
        if j.get("s")!="ok": raise ValueError("provider returned no data")
        keys=("optionSymbol","bid","ask","updated","underlyingPrice")
        n=len(j.get("optionSymbol",[]))
        if not 0<n<=1000 or any(len(j.get(k,[]))!=n for k in keys): raise ValueError("invalid or truncated chain")
        if len(set(j["optionSymbol"]))!=n: raise ValueError("duplicate option symbols")
        for timestamp in j["updated"]:
            t=datetime.fromtimestamp(timestamp,ZoneInfo("America/New_York"))
            if t.date()!=day or not (13<=t.hour<=16): raise ValueError("unexpected snapshot timestamp")
        return n
    if path.exists():
        return {"status":"CACHED_FILTERED_CHAIN_NOT_BACKTEST_INPUT","date":str(day),"rows":verify(json.loads(path.read_text()))}
    q=urlencode({"date":str(day),"dte":"1-16","strikeLimit":3})
    with urlopen(Request(MARKETDATA+"?"+q,headers={"Authorization":"Bearer "+token,"User-Agent":"Z Event Lab research"}),timeout=45) as response:
        j=json.loads(response.read(20*1024*1024))
    n=verify(j);atomic_json(path,j)
    return {"status":"REFRESHED_FILTERED_CHAIN_NOT_BACKTEST_INPUT","date":str(day),"rows":n}

def refresh(raw,sec_agent,probe_dolt=False,marketdata_token=None):
    raw.mkdir(parents=True,exist_ok=True); status={}
    items=[("AAPL",AAPL,raw/"AAPL_pubmarks.csv",lambda p:read_prices(p,"close"),None),
           ("USMPD",USMPD,raw/"USMPD.xlsx",read_events,None),
           ("FRED",FRED,raw/"SP500.csv",lambda p:read_prices(p,"SP500"),None)]
    if sec_agent and "@" in sec_agent:
        items.append(("SEC",SEC_FACTS,raw/"apple.json",lambda p:json.loads(p.read_text())["facts"]["us-gaap"],sec_agent))
    else: status["SEC"]={"status":"CONTACT_REQUIRED","cached":(raw/"apple.json").exists()}
    for name,url,path,validator,agent in items:
        try:
            refresh_one(url,path,validator,agent or "Z Event Lab research"); status[name]={"status":"REFRESHED","sha256":digest(path)}
        except Exception as exc: status[name]={"status":"REFRESH_FAILED","cached":path.exists(),"error":type(exc).__name__+": "+str(exc)[:200]}
    if probe_dolt:
        # Explicit separate research feed; no timestamp/size/full-chain equivalence.
        ny=datetime.now(ZoneInfo("America/New_York"))
        day=ny.date() if ny.hour>=18 else ny.date()-timedelta(days=1)
        while day.weekday()>4: day-=timedelta(days=1)
        q=f"SELECT * FROM option_chain WHERE act_symbol='SPY' AND date='{day}' ORDER BY expiration,strike,call_put LIMIT 1001"
        p=raw/"dolt"/f"SPY_{day}.json"
        try:
            def check(f):
                j=json.loads(f.read_text())
                if j.get("query_execution_status")!="Success" or not j.get("rows"): raise ValueError("no successful rows")
                if len(j["rows"])>=1001: raise ValueError("truncated query")
                if any(r.get("date")!=str(day) or r.get("act_symbol")!="SPY" for r in j["rows"]): raise ValueError("unexpected date/symbol")
            refresh_one(DOLT+"?"+urlencode({"q":q}),p,check)
            status["SPY_daily_candidate"]={"status":"DATE_ONLY_PARTIAL_NOT_BACKTEST_INPUT","date":str(day),"rows":len(json.loads(p.read_text())["rows"])}
        except Exception as exc: status["SPY_daily_candidate"]={"status":"REFRESH_FAILED","date":str(day),"error":type(exc).__name__+": "+str(exc)[:200]}
    if marketdata_token:
        try: status["SPY_marketdata_candidate"]=marketdata_daily(raw,marketdata_token)
        except Exception as exc: status["SPY_marketdata_candidate"]={"status":"REFRESH_FAILED","error_type":type(exc).__name__}
    else: status["SPY_marketdata_candidate"]={"status":"FREE_ACCOUNT_TOKEN_REQUIRED"}
    status["SPY_archive"]={"status":"PINNED_STATIC","commit":MANIFEST["commit"],"latest_archive_year":2025}
    atomic_json(raw/"refresh_status.json",{"utc":datetime.now(timezone.utc).isoformat(),"sources":status})
    return status

def run(root,download=False):
    root=Path(root);raw=root/"raw";out=root/"backtest_v12";out.mkdir(parents=True,exist_ok=True)
    files,arch,n=archive(raw,download)
    events=read_events(raw/"USMPD.xlsx")
    underlying=load_underlying(raw/"archive"/"underlying_prices.parquet")
    chain,raw_count=load_event_chain(files,events,underlying.index)
    baseline,selected,audit=replay(events,chain,underlying.close)
    aapl=read_prices(raw/"AAPL_pubmarks.csv","close") if (raw/"AAPL_pubmarks.csv").exists() else None
    facts=json.loads((raw/"apple.json").read_text()) if (raw/"apple.json").exists() else None
    fund,fmeta=fundamental_backtest(facts,aapl) if facts is not None and aapl is not None else ([],{"reason":"SEC facts or AAPL cache missing"})
    macro=macro_backtest(events,underlying.adjusted_close)
    index=read_prices(raw/"SP500.csv","SP500") if (raw/"SP500.csv").exists() else None
    macro_index=macro_backtest(events,index) if index is not None else []
    for name,rows in [("event_volatility_baseline",baseline),("event_volatility_selected",selected),("event_coverage",audit),("macro_repricing_spy",macro),("macro_repricing_index_reference",macro_index),("fundamental_revision",fund)]:
        save_rows(out/(name+".csv"),rows)
    coverage=pd.Series([x["status"] for x in audit]).value_counts().to_dict()
    report={"version":"1.2","created_utc":datetime.now(timezone.utc).isoformat(),"start":START,"holdout_start":HOLDOUT,"end":END,"live_orders":False,
            "archive":{"commit":MANIFEST["commit"],"option_rows":n,"files":arch,"event_slice_rows":raw_count,"standard_event_slice_rows":len(chain),"underlying_rows":len(underlying),"underlying_first":str(underlying.index.min().date()),"underlying_last":str(underlying.index.max().date())},
            "data":{"AAPL":({"rows":len(aapl),"first":str(aapl.index.min().date()),"last":str(aapl.index.max().date()),"source":AAPL,"adjustment":"upstream yfinance auto_adjust=False; split continuity observed; price-return, not dividend total return"} if aapl is not None else {"status":"DATA_GATED"}),"USMPD_events":len(events),
                    "manifest":[{"name":x,"sha256":digest(raw/x),"bytes":(raw/x).stat().st_size} for x in ("USMPD.xlsx","SP500.csv","apple.json","AAPL_pubmarks.csv") if (raw/x).exists()]},
            "strategies":{"event_volatility":{"status":"HISTORICAL_EOD_QUOTE_REPLAY_RESEARCH","baseline":option_summary(baseline),"gated":option_summary(selected),"coverage":coverage,"scheduled_events":len(audit),"baseline_count":len(baseline),"selected_count":len(selected),"unresolved_exit":sum(v for k,v in coverage.items() if k.startswith("UNRESOLVED"))},
                          "macro_repricing":{"status":"HISTORICAL_SPY_CLOSE_PROXY_RESEARCH","SPY":summarize(macro),"index_reference":summarize(macro_index)},
                          "fundamental_revision":{"status":"HISTORICAL_AAPL_CLOSE_PROXY_RESEARCH" if facts is not None and aapl is not None else "DATA_GATED","metrics":summarize(fund),**fmeta}}}
    if (raw/"refresh_status.json").exists(): report["last_refresh"]=json.loads((raw/"refresh_status.json").read_text())
    atomic_json(out/"report.json",report);return report

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab")
    p.add_argument("--refresh",action="store_true");p.add_argument("--download-archive",action="store_true");p.add_argument("--probe-dolt",action="store_true")
    a=p.parse_args();raw=a.state/"raw"; contact=os.environ.get("SEC_USER_AGENT")
    config=a.state/"sec_user_agent.txt"
    if not contact and config.exists(): contact=config.read_text().strip()
    token=os.environ.get("MARKETDATA_TOKEN")
    tokenfile=a.state/"marketdata_token.txt"
    if not token and tokenfile.exists(): token=tokenfile.read_text().strip()
    a.state.mkdir(parents=True,exist_ok=True)
    with (a.state/"v12.lock").open("a") as lock:
        try: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError: raise SystemExit("V1.2 job already running")
        if a.refresh: print(json.dumps(refresh(raw,contact,a.probe_dolt,token),indent=2))
        print(json.dumps(run(a.state,a.download_archive),indent=2,allow_nan=False))
