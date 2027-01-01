"""Fixed retrospective year split, adjusted close proxy, current-universe survivor pilot."""
import argparse,datetime as dt,json,math,time,urllib.parse
from pathlib import Path
from fundamentals_v31 import connect,pit,universe
from multiasset_v30 import fetch
from shadow_v27 import atomic
from zoneinfo import ZoneInfo
NY=ZoneInfo("America/New_York")
RULE={"reference":"2024","holdout":"2025","rank":"annual PIT growth + net margin + operating cash flow/assets, clipped each [-1,1] equally weighted","top":5,"fee_per_side":.001,"entry_exit":"first session close on/after Jan 1 and first session close on/after next Jan 1; Jan 1 cutoff filed strictly before","universe":"fixed 16 named large cap pilot (current mapping, survivor selection). No fitted parameters."}
SEED=("AAPL","MSFT","NVDA","AMZN","GOOGL","META","BRK-B","JPM","XOM","UNH","COST","WMT","LLY","V","MA","PG")
def prices(root,ticker):
    # Unofficial public chart route; no bypassing rate limits, no large automated collection.
    symbol=urllib.parse.quote(ticker,safe="")
    u=f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?period1=1704067200&period2=1767830400&interval=1d"
    raw,src=fetch(root,u);r=raw["chart"]["result"][0]
    if r["meta"]["symbol"]!=ticker or r["meta"]["currency"]!="USD":raise ValueError("symbol or currency")
    series=r["indicators"]["adjclose"][0]["adjclose"];dates=[dt.datetime.fromtimestamp(t,NY).date().isoformat() for t in r["timestamp"]]
    if len(series)!=len(dates) or len(set(dates))!=len(dates):raise ValueError("price series")
    p={d:float(v) for d,v in zip(dates,series) if v is not None and math.isfinite(v) and v>0}
    return p,src
def period(p,year):
    a=f"{year}-01-01";b=f"{year+1}-01-01"
    start=min((x for x in p if x>=a),default=None);end=min((x for x in p if x>=b),default=None)
    if not start or not end or (dt.date.fromisoformat(start)-dt.date.fromisoformat(a)).days>7 or (dt.date.fromisoformat(end)-dt.date.fromisoformat(b)).days>7:raise ValueError("boundary close unavailable")
    return dict(entry=start,exit=end,entry_adjclose=p[start],exit_adjclose=p[end],net_return=(p[end]/p[start])*(1-RULE["fee_per_side"])/(1+RULE["fee_per_side"])-1)
def run(state):
    root=state/"fundamentals_v31";db=connect(root);u={r["ticker"]:int(r["cik"]) for r in universe(state)}
    # Every named security must have raw price coverage, not cherry-picked from winners.
    series={};sources=[];errors=[]
    for ticker in SEED:
        if ticker not in u:errors.append(dict(ticker=ticker,error="mapping absent"));continue
        try:
            time.sleep(.3);series[ticker],m=prices(root,ticker);sources.append(dict(ticker=ticker,**m))
        except Exception as e:errors.append(dict(ticker=ticker,error=type(e).__name__))
    stats={}
    for year in (2024,2025):
        ranked=[]
        for t in SEED:
            if t not in u:continue
            x=pit(db,u[t],f"{year}-01-01")
            if x:ranked.append(dict(ticker=t,**x))
        ranked.sort(key=lambda x:(-x["score"],x["ticker"]))
        if len(ranked)<RULE["top"] or any(r["ticker"] not in series for r in ranked):stats[str(year)]={"status":"BLOCKED_INCOMPLETE_PRICES_OR_FACTS","rankable":len(ranked)};continue
        try:
            rows=[dict(ticker=r["ticker"],score=r["score"],facts=r["evidence"],**period(series[r["ticker"]],year)) for r in ranked]
            # Equal weighted equal coverage benchmark, no index substitution.
            top=rows[:RULE["top"]];a=sum(x["net_return"] for x in top)/len(top);b=sum(x["net_return"] for x in rows)/len(rows)
            stats[str(year)]=dict(status="RETROSPECTIVE_PROXY",rankable=len(rows),top_return=a,matched_equal_weight=b,excess=a-b,selected=top,all_rows=rows)
        except ValueError as e:stats[str(year)]={"status":"BLOCKED", "error":str(e)}
    r=dict(status="RETROSPECTIVE_RESEARCH_ONLY",rule=RULE,stats=stats,errors=errors,sources=sources,limitations="No true historical universe or market execution. Adjusted closes supplied by unofficial source, no independent verification, annual rank not validated for prospective use. Single year holdout, current names selected retrospectively.")
    atomic(root/"pilot.json",r);db.close();return r
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");a=p.parse_args();r=run(a.state);print(json.dumps({"status":r["status"],"stats":{k:{a:b for a,b in v.items() if a not in ("selected","all_rows")} for k,v in r["stats"].items()},"errors":r["errors"]}))
