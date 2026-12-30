"""Local, research-only event studies. No broker, QCC or remote-code execution."""
import argparse
import hashlib
import json
import os
from pathlib import Path
from datetime import datetime, timezone
from urllib.request import Request, urlopen
import numpy as np
import pandas as pd

USMPD = "https://www.frbsf.org/wp-content/uploads/USMPD.xlsx"
FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=SP500"
OPTION_SAMPLE = "https://www.optionsdx.com/wp-content/uploads/2021/03/spy_sample-1.csv"
SEC_FACTS = "https://data.sec.gov/api/xbrl/companyfacts/CIK0000320193.json"
SEC_SUBMISSIONS = "https://data.sec.gov/submissions/CIK0000320193.json"
# Research parameters are fixed, not optimized on reported results.
START, HOLDOUT, END = "2011-01-01", "2020-01-01", "2025-12-31"

def fetch(url, dest, user_agent="Z Event Lab research"):
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    temp = dest.with_suffix(dest.suffix + ".part")
    try:
        with urlopen(Request(url, headers={"User-Agent":user_agent}), timeout=45) as response:
            with temp.open("wb") as f:
                while chunk := response.read(1024*1024):
                    f.write(chunk)
        temp.replace(dest)
    finally:
        temp.unlink(missing_ok=True)

def digest(path):
    h = hashlib.sha256()
    with open(path,"rb") as f:
        for chunk in iter(lambda:f.read(1024*1024), b""): h.update(chunk)
    return h.hexdigest()

def freeze_files(files):
    return [{"name":p.name,"bytes":p.stat().st_size,"sha256":digest(p)} for p in sorted(files)]

def read_events(path):
    df=pd.read_excel(path,sheet_name="Monetary Events")
    df=df.rename(columns={"Date":"date","UST2Y":"rate","SP500":"reaction","Unscheduled":"unscheduled"})
    df["date"]=pd.to_datetime(df.date,errors="raise").dt.normalize()
    if df.date.duplicated().any(): raise ValueError("duplicate macro event dates")
    for c in ("rate","reaction","unscheduled"): df[c]=pd.to_numeric(df[c],errors="coerce")
    return df.sort_values("date")

def read_prices(path, column):
    df=pd.read_csv(path)
    dc=next((c for c in ("observation_date","DATE","Date","date") if c in df),None)
    if dc is None: raise ValueError("missing price date")
    date=pd.to_datetime(df[dc],errors="raise").dt.normalize()
    if date.duplicated().any(): raise ValueError("duplicate price dates")
    values=pd.to_numeric(df[column],errors="coerce")
    s=pd.Series(values.to_numpy(),index=date).dropna().sort_index()
    if s.empty or (s<=0).any() or not np.isfinite(s).all(): raise ValueError("invalid price history")
    return s

def forward_prices(prices, known_date, holding=1):
    # Never use the event/filing day close. First subsequent session close, then exit.
    after=prices.loc[prices.index>pd.Timestamp(known_date).normalize()]
    if len(after)<=holding: return None
    if (after.index[0]-pd.Timestamp(known_date)).days>7 or (after.index[holding]-after.index[0]).days>holding*4+4:
        return None
    return after.index[0],after.index[holding],float(after.iloc[0]),float(after.iloc[holding])

def macro_backtest(events, prices, min_train=30, threshold=1.5, cost_bps=10):
    history=[]; rows=[]
    for e in events.itertuples():
        if not np.isfinite([e.rate,e.reaction]).all(): continue
        if len(history)>=min_train:
            x,y=np.array(history).T
            if np.std(x)>0:
                slope,intercept=np.polyfit(x,y,1)
                sigma=np.std(y-(slope*x+intercept),ddof=2)
                if sigma>0:
                    z=(e.reaction-(slope*e.rate+intercept))/sigma
                    f=forward_prices(prices,e.date)
                    if f and abs(z)>=threshold and START<=str(e.date.date())<=END and str(f[1].date())<=END:
                        ent,ex,p,q=f
                        direction=-int(np.sign(z))
                        rows.append({"event":str(e.date.date()),"entry":str(ent.date()),"exit":str(ex.date()),
                                     "z":float(z),"direction":direction,"train_n":len(history),
                                     "return_net":direction*(q/p-1)-cost_bps/10000})
        history.append((e.rate,e.reaction))
    return rows

def option_chain(path, sample_only=False, required_days=None):
    cols=["quote_unixtime","quote_date","expire_date","underlying_last","strike","c_bid","c_ask","p_bid","p_ask"]
    def norm(c): return str(c).strip().strip("[]").lower()
    df=pd.read_csv(path,skipinitialspace=True,low_memory=False,usecols=lambda c:norm(c) in cols)
    df.columns=[norm(c) for c in df.columns]
    if not set(cols)<=set(df): raise ValueError("OptionsDX header schema missing")
    df=df[cols].copy()
    for c in set(cols)-{"quote_date","expire_date"}: df[c]=pd.to_numeric(df[c],errors="coerce")
    df["date"]=pd.to_datetime(df.quote_date,errors="raise").dt.normalize()
    df["expiry"]=pd.to_datetime(df.expire_date,errors="raise").dt.normalize()
    if required_days is not None: df=df[df.date.isin(required_days)].copy()
    df["ts"]=pd.to_datetime(df.quote_unixtime,unit="s",utc=True,errors="coerce")
    tt=df.ts.dt.tz_convert("America/New_York")
    valid=tt.dt.tz_localize(None).dt.normalize()==df.date
    if sample_only:
        return {"raw_rows":len(df),"date_count":int(df.date.nunique()),"first_quote":str(tt.min()),"last_quote":str(tt.max()),"timestamp_date_matches":int(valid.sum()),"valid_bid_ask_rows":int(((df.c_bid>=0)&(df.p_bid>=0)&(df.c_ask>=df.c_bid)&(df.p_ask>=df.p_bid)).sum())}
    # Standard research snapshot: 15:45–16:00 New York. No intraday substitution.
    df=df[valid & (((tt.dt.hour==15)&(tt.dt.minute>=45)) | ((tt.dt.hour==16)&(tt.dt.minute==0)))].copy()
    if df.empty: return df
    # One common timestamp per day; never combine legs across snapshots.
    latest=df.groupby("date").ts.transform("max")
    df=df[df.ts==latest]
    keys=["date","expiry","strike"]
    if df.duplicated(keys).any(): raise ValueError("duplicate option contract snapshot")
    return df

def quote_ok(r):
    vals=[r.c_bid,r.c_ask,r.p_bid,r.p_ask,r.underlying_last,r.strike]
    return np.isfinite(vals).all() and min(vals)>0 and r.c_bid<=r.c_ask and r.p_bid<=r.p_ask and (r.c_ask-r.c_bid)/r.c_ask<=.25 and (r.p_ask-r.p_bid)/r.p_ask<=.25

def option_backtest(events, chain, sessions, fee=0.65, min_train=15):
    # Buy ATM SPY straddle prior session; selection from session before entry.
    # Assumes standard 100-share deliverable in vendor file; verify before trading.
    rows=[]; history=[]; eligible=0; missing=0; outcomes=[]
    if chain.empty: return rows, {"eligible_events":0,"missing_or_invalid":0,"completed_baselines":0}
    days=pd.DatetimeIndex(sessions).sort_values().unique()
    groups={d:g for d,g in chain.groupby("date")}
    for e in events.itertuples():
        d=e.date
        if e.unscheduled!=0 or not START<=str(d.date())<=END or d<chain.date.min() or d>chain.date.max(): continue
        pre=days[days<d]
        if len(pre)<2 or d not in days: continue
        signal,entry=pre[-2],pre[-1]; eligible+=1
        if not all(t in groups for t in (signal,entry,d)): missing+=1; continue
        candidates=groups[signal]
        candidates=candidates[(candidates.expiry>d)&((candidates.expiry-d).dt.days<=14)]
        candidates=candidates[candidates.apply(quote_ok,axis=1)]
        if candidates.empty: missing+=1; continue
        candidates=candidates.assign(distance=abs(candidates.strike-candidates.underlying_last))
        selected=candidates.sort_values(["expiry","distance","strike"]).iloc[0]
        def same(t):
            g=groups[t]; g=g[(g.expiry==selected.expiry)&(g.strike==selected.strike)]
            return g.iloc[0] if len(g)==1 else None
        a,b=same(entry),same(d)
        if a is None or b is None or not quote_ok(a) or not quote_ok(b): missing+=1; continue
        debit=100*(a.c_ask+a.p_ask)+2*fee
        pnl=100*(b.c_bid+b.p_bid)-2*fee-debit
        ret=pnl/debit
        x={"event":str(d.date()),"signal":str(signal.date()),"entry":str(entry.date()),"exit":str(d.date()),
           "entry_ts":a.ts.isoformat(),"exit_ts":b.ts.isoformat(),"expiration":str(selected.expiry.date()),
           "strike":float(selected.strike),"debit_usd":float(debit),"pnl_usd":float(pnl),
           "return_net":float(ret),"train_n":len(history)}
        outcomes.append(x)
        # Gate determined only from earlier completed event returns.
        if len(history)>=min_train and np.mean(history)>0: rows.append(x)
        history.append(ret)
    return rows, {"eligible_events":eligible,"missing_or_invalid":missing,"completed_baselines":len(outcomes),
                  "baseline_holdout":summarize(outcomes)}

def filing_rows(facts):
    fields=facts["facts"]["us-gaap"]
    # Prefer one concept consistently, rather than opportunistic tag substitution.
    tag=next((t for t in ("RevenueFromContractWithCustomerExcludingAssessedTax","SalesRevenueNet","Revenues") if t in fields),None)
    if not tag: raise ValueError("no supported revenue tag")
    grouped={}
    for r in fields[tag]["units"]["USD"]:
        if r.get("form") not in ("10-K","10-Q") or not all(k in r for k in ("start","end","filed","accn","val")): continue
        start,end,filed=map(pd.Timestamp,(r["start"],r["end"],r["filed"]))
        n=(end-start).days
        if not (75<=n<=105 or 345<=n<=385) or end>filed or (filed-end).days>1200: continue
        val=float(r["val"])
        if np.isfinite(val) and val>0:
            grouped.setdefault((filed,r["accn"]),[]).append((start,end,val,"quarter" if n<110 else "annual"))
    stored={}; prev={}; result=[]
    for (filed,accn),facts_in in sorted(grouped.items()):
        # Accession-level facts, recast comparisons available only from that filing forward.
        for s,e,v,k in facts_in: stored[(e,k)]=(s,v,filed)
        for kind in ("quarter","annual"):
            current=[r for r in facts_in if r[3]==kind and 0<=(filed-r[1]).days<=120]
            if not current: continue
            s,e,v,k=max(current,key=lambda r:r[1])
            # Match period ending ~one year before, retaining latest as-of filing.
            comparable=[(abs((e-old).days-365),value) for (old,k2),(_,value,known) in stored.items()
                        if k2==kind and 350<=(e-old).days<=380 and known<=filed]
            if not comparable: continue
            yoy=v/min(comparable,key=lambda x:x[0])[1]-1
            # For quarter observations use previous quarter; annual uses previous annual.
            old=prev.get(kind)
            if old and e>old[0]:
                result.append({"filed":filed,"period":e,"accn":accn,"kind":kind,"growth":yoy,"acceleration":yoy-old[1]})
            if old is None or e>old[0]: prev[kind]=(e,yoy)
    return result,tag

def fundamental_backtest(facts, prices, cost_bps=20, threshold=.05):
    filings,tag=filing_rows(facts)
    rows=[]; seen=set(); last_exit=None
    for f in filings:
        # Only quarterly acceleration research; annual observations excluded.
        day=f["filed"]
        if f["kind"]!="quarter" or f["acceleration"]<threshold or day in seen: continue
        fwd=forward_prices(prices,day,holding=5)
        if not fwd or not START<=str(day.date())<=END or str(fwd[1].date())>END: continue
        ent,ex,p,q=fwd
        if last_exit is not None and ent<=last_exit: continue
        seen.add(day); last_exit=ex
        rows.append({"event":str(day.date()),"entry":str(ent.date()),"exit":str(ex.date()),
                     "accn":f["accn"],"growth":f["growth"],"acceleration":f["acceleration"],
                     "return_net":q/p-1-cost_bps/10000})
    return rows,{"revenue_tag":tag,"eligible_revisions":len(filings),"quarterly_revisions":sum(f["kind"]=="quarter" for f in filings)}

def summarize(rows):
    # Never compound per-trade returns as portfolio equity without capital allocation.
    out={}
    for name,cut in (("development",[r for r in rows if r["entry"]<HOLDOUT]),("holdout",[r for r in rows if r["entry"]>=HOLDOUT])):
        x=np.array([r["return_net"] for r in cut],dtype=float)
        out[name]={"trades":len(x),"mean_net_return":float(x.mean()) if len(x) else None,
                   "win_rate":float((x>0).mean()) if len(x) else None,
                   "worst_trade":float(x.min()) if len(x) else None}
    return out

def run(root):
    root=Path(root); raw=root/"raw"; out=root/"backtest_v11"; out.mkdir(parents=True,exist_ok=True)
    results={}; events=None; index=None
    files=[]
    def record(name,rows,meta,status):
        path=out/(name+"_trades.csv")
        if rows: pd.DataFrame(rows).to_csv(path,index=False)
        else: path.write_text("event,entry,exit,return_net\n")
        results[name]={"status":status,"metrics":summarize(rows),**meta}
    if (raw/"USMPD.xlsx").exists():
        p=raw/"USMPD.xlsx"; files.append(p); events=read_events(p)
    if (raw/"SP500.csv").exists():
        p=raw/"SP500.csv"; files.append(p); index=read_prices(p,"SP500")
    if events is not None and index is not None:
        rows=macro_backtest(events,index)
        record("macro_repricing",rows,{"event_rows":len(events),"price_rows":len(index),"price_start":str(index.index.min().date()),"price_end":str(index.index.max().date()),"instrument":"SP500 index proxy, not executable","cost_bps_assumed":10},"REAL_DATA_PROXY_RESEARCH")
    else: record("macro_repricing",[],{},"DATA_GATED")
    opts=sorted((raw/"optionsdx").glob("*.csv")) if (raw/"optionsdx").exists() else []
    sample=raw/"spy_sample.csv"
    if sample.exists():
        files.append(sample)
        sample_stats=option_chain(sample,sample_only=True)
        results["option_sample"]={"status":"SCHEMA_CHECK_ONLY",**sample_stats}
    if opts and events is not None and index is not None:
        files+=opts
        required=set()
        for day in events.loc[events.unscheduled==0,"date"]:
            if START<=str(day.date())<=END:
                required.add(day); required.update(index.index[index.index<day][-2:])
        chain=pd.concat([option_chain(p,required_days=required) for p in opts],ignore_index=True)
        if chain.duplicated(["date","expiry","strike"]).any(): raise ValueError("overlapping options inputs")
        rows,meta=option_backtest(events,chain,index.index)
        record("event_volatility",rows,meta,"QUOTE_REPLAY_RESEARCH" if meta["completed_baselines"] else "DATA_GATED_NO_EVENT_COVERAGE")
    else: record("event_volatility",[],{"reason":"approved SPY EOD option chain CSVs required; provider sample is validation only"},"DATA_GATED")
    facts=raw/"apple.json"; prices=raw/"AAPL.csv"
    if facts.exists():
        files.append(facts)
        rs,tag=filing_rows(json.loads(facts.read_text()))
        results["sec_ingestion"]={"status":"FACTS_PARSED","revenue_tag":tag,"revisions":len(rs),"quarterly_revisions":sum(f["kind"]=="quarter" for f in rs)}
    if facts.exists() and prices.exists():
        files.append(prices)
        rows,meta=fundamental_backtest(json.loads(facts.read_text()),read_prices(prices,"Close"))
        record("fundamental_revision",rows,{**meta,"instrument":"AAPL historical daily close proxy","cost_bps_assumed":20},"REAL_DATA_PROXY_RESEARCH")
    else: record("fundamental_revision",[],{"reason":"SEC companyfacts plus approved AAPL daily Close CSV required"},"DATA_GATED")
    result={"version":"1.1","created_utc":datetime.now(timezone.utc).isoformat(),"start":START,"holdout_start":HOLDOUT,"end":END,
            "live_orders":False,"input_manifest":freeze_files(set(files)),"strategies":results}
    tmp=out/"report.json.tmp"; tmp.write_text(json.dumps(result,indent=2,allow_nan=False)); tmp.replace(out/"report.json")
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser(); p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab")
    p.add_argument("--fetch-public",action="store_true"); p.add_argument("--sec-user-agent",default=os.environ.get("SEC_USER_AGENT"))
    p.add_argument("--fetch-sample",action="store_true")
    a=p.parse_args(); raw=a.state/"raw"
    if a.fetch_public:
        fetch(USMPD,raw/"USMPD.xlsx"); fetch(FRED,raw/"SP500.csv")
        if a.sec_user_agent: fetch(SEC_FACTS,raw/"apple.json",a.sec_user_agent)
    if a.fetch_sample: fetch(OPTION_SAMPLE,raw/"spy_sample.csv")
    print(json.dumps(run(a.state),indent=2,allow_nan=False))
