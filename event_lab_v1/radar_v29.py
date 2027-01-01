"""Daily read-only stock and crypto research snapshots. No orders, no synthetic market data."""
import argparse,datetime as dt,json,math,os,time,urllib.request,hashlib
from pathlib import Path
from zoneinfo import ZoneInfo
from shadow_v27 import atomic
RAW_ROOT=None
UA="Z Event Lab research (https://ztrader.ai)"
CHAINS="https://api.llama.fi/chains";PROTOCOLS="https://api.llama.fi/protocols";STABLE="https://stablecoins.llama.fi/stablecoins?includePrices=true"
DEX="https://api.llama.fi/overview/dexs?excludeTotalDataChart=true&excludeTotalDataChartBreakdown=true&dataType=dailyVolume"
FEES="https://api.llama.fi/overview/fees?excludeTotalDataChart=true&excludeTotalDataChartBreakdown=true&dataType=dailyFees"
SEC="https://www.sec.gov/files/company_tickers.json"
UNIVERSE=("AAPL","MSFT","NVDA","AMZN","META","GOOG","TSLA","AVGO","JPM","XOM","LLY","V")
def utc():return dt.datetime.now(dt.timezone.utc).isoformat()
def get(url,limit=40_000_000):
    req=urllib.request.Request(url,headers={"User-Agent":UA,"Accept":"application/json"})
    with urllib.request.urlopen(req,timeout=30) as r:b=r.read(limit+1)
    if len(b)>limit:raise ValueError("response too large")
    a=json.loads(b);digest=hashlib.sha256(b).hexdigest()
    if RAW_ROOT is not None:
        RAW_ROOT.mkdir(parents=True,exist_ok=True);target=RAW_ROOT/(digest+".json")
        if not target.exists():
            tmp=target.with_suffix(".tmp");tmp.write_bytes(b);os.replace(tmp,target)
    return a,{"url":url,"fetched_utc":utc(),"sha256":hashlib.sha256(b).hexdigest()}
def number(v):
    return float(v) if type(v) in (int,float) and math.isfinite(v) else None
def top(rows,key,n=20):
    return sorted([x for x in rows if number(x.get(key)) is not None],key=lambda x:x[key],reverse=True)[:n]
def crypto():
    sources={};errors={};result={}
    for name,url in (("chains",CHAINS),("protocols",PROTOCOLS),("stablecoins",STABLE),("dex",DEX),("fees",FEES)):
        try:
            x,meta=get(url);sources[name]=meta
            if name=="chains":result[name]=top([{"name":r["name"],"tvl":number(r["tvl"])} for r in x],"tvl")
            elif name=="protocols":result[name]=top([{"name":r["name"],"category":r.get("category"),"chain":r.get("chain"),"tvl":number(r.get("tvl")),"change_1d":number(r.get("change_1d")),"change_7d":number(r.get("change_7d"))} for r in x if r.get("category")!="CEX"],"tvl")
            elif name=="stablecoins":result[name]=top([{"name":r["name"],"symbol":r.get("symbol"),"circulating_usd":number(r.get("circulating",{}).get("peggedUSD")),"price":number(r.get("price"))} for r in x["peggedAssets"]],"circulating_usd")
            else:result[name]={"total24h":number(x.get("total24h")),"top":top([{"name":r["name"],"daily_usd":number(r.get("total24h"))} for r in x.get("protocols",[])],"daily_usd")}
        except Exception as e:errors[name]=type(e).__name__
    return {"status":"COMPLETE" if len(result)==5 else "PARTIAL" if result else "BLOCKED","sources":sources,"errors":errors,"data":result,"scope":"provider aggregates; TVL not exchange executable liquidity, no independent on-chain RPC verification"}
def stocks():
    sourced=[];errors={};rows=[]
    try:
        mapping,m=get(SEC);sourced.append(m)
    except Exception as e:return {"status":"BLOCKED","errors":{"ticker_map":type(e).__name__},"rows":[]}
    by={r["ticker"]:r for r in mapping.values()}
    for t in UNIVERSE:
        try:
            cik=by[t]["cik_str"];url=f"https://data.sec.gov/submissions/CIK{cik:010d}.json";time.sleep(.3);x,m=get(url);sourced.append(m)
            f=x["filings"]["recent"];records=[]
            for form,date,acc,accepted in zip(f["form"],f["filingDate"],f["accessionNumber"],f["acceptanceDateTime"]):
                if form in ("8-K","10-K","10-Q","20-F","6-K"):records.append({"form":form,"filed":date,"accession":acc,"accepted":accepted})
                if len(records)==5:break
            rows.append({"ticker":t,"name":by[t]["title"],"cik":cik,"latest":records[0] if records else None,"recent":records})
        except Exception as e:errors[t]=type(e).__name__
    rows.sort(key=lambda r:(r["latest"] or {}).get("accepted",""),reverse=True)
    return {"status":"COMPLETE" if len(rows)==len(UNIVERSE) else "PARTIAL" if rows else "BLOCKED","rows":rows,"errors":errors,"sources":sourced,"universe":list(UNIVERSE),"scope":"SEC filing event radar only; no price/valuation ranking or recommendation"}
def run(state):
    global RAW_ROOT
    root=state/"radar_v29";root.mkdir(parents=True,exist_ok=True)
    RAW_ROOT=root/"raw"
    day=dt.datetime.now(ZoneInfo("Asia/Tokyo")).date().isoformat()
    x={"asof_jst":day,"fetched_utc":utc(),"crypto":crypto(),"stocks":stocks(),"scope":"RESEARCH_ONLY","catalog_status":"EXISTING_QSI_SYNC_READ_ONLY"}
    atomic(root/(day+".json"),x);atomic(root/"latest.json",x);return x
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");a=p.parse_args();r=run(a.state);print(json.dumps({"asof_jst":r["asof_jst"],"crypto":r["crypto"]["status"],"stocks":r["stocks"]["status"],"stock_rows":len(r["stocks"]["rows"])}))
