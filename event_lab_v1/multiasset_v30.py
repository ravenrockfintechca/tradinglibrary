"""Read-only multi-asset collection; exact source bytes, distinct sample coverage."""
import argparse,datetime as dt,hashlib,json,math,os,urllib.request,fcntl,time,re,tempfile
from pathlib import Path
from shadow_v27 import atomic
from zoneinfo import ZoneInfo
UTC=dt.timezone.utc
def now():return dt.datetime.now(UTC)
SEC="https://www.sec.gov"
ETH="https://ethereum-rpc.publicnode.com"
OKX="https://www.okx.com/api/v5"
BIN="https://fapi.binance.com/fapi/v1"
SPOT="https://api.binance.com/api/v3"
FORMS={"8-K","10-K","10-Q","20-F","6-K","4","SC 13D","SC 13G","SCHEDULE 13D","SCHEDULE 13G"}
def fetch(root,url,payload=None,as_json=True):
    body=json.dumps(payload).encode() if payload is not None else None
    req=urllib.request.Request(url,data=body,headers={"User-Agent":os.environ.get("SEC_USER_AGENT","ZTrader Research research@ztrader.ai"),"Accept":"application/json, text/plain","Content-Type":"application/json"})
    with urllib.request.urlopen(req,timeout=25) as r:b=r.read(40_000_001)
    if len(b)>40_000_000:raise ValueError("response too large")
    h=hashlib.sha256(b).hexdigest();p=root/"raw"/h;p.parent.mkdir(parents=True,exist_ok=True)
    if not p.exists():
        with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:
            f.write(b);tmp=Path(f.name)
        try:os.replace(tmp,p)
        finally:tmp.unlink(missing_ok=True)
    return (json.loads(b) if as_json else b.decode("latin1")),dict(url=url,request=payload,sha256=h,fetched_utc=now().isoformat())
def sec_index(text,mapping):
    rows=[];invalid=0
    for line in text.splitlines():
        if "|" not in line or line.startswith("CIK|"):continue
        parts=line.split("|")
        if len(parts)!=5:invalid+=1;continue
        cik,company,form,filed,path=parts
        if re.fullmatch(r"\d{8}",filed):filed=filed[:4]+"-"+filed[4:6]+"-"+filed[6:]
        if not cik.isdigit() or not re.fullmatch(r"\d{4}-\d{2}-\d{2}",filed) or not re.fullmatch(r"edgar/data/\d+/[\d-]+\.txt",path):invalid+=1;continue
        if form not in FORMS or int(cik) not in mapping:continue
        rows.append(dict(cik=int(cik),company=company,tickers=mapping[int(cik)],form=form,filed=filed,path=path))
    return rows,invalid
def equities(root):
    raw,m=fetch(root,SEC+"/files/company_tickers_exchange.json")
    cols=raw["fields"];universe=[dict(zip(cols,r)) for r in raw["data"]]
    # Do not claim security-type or point-in-time universe coverage from current issuer mapping.
    listed=[r for r in universe if r.get("exchange") in ("Nasdaq","NYSE","NYSE American","Cboe","NYSE Arca","IEX")]
    mapping={}
    for r in listed:mapping.setdefault(int(r["cik"]),[]).append(r["ticker"])
    atomic(root/"universe.json",dict(asof_utc=now().isoformat(),source=m,rows=listed))
    sources=[m];events=[];errors=[];scanned=[];invalid=0
    day=now().date()-dt.timedelta(days=1)
    for _ in range(7):
        if len(scanned)>=3:break
        q=(day.month-1)//3+1
        if day.weekday()<5:
            url=f"{SEC}/Archives/edgar/daily-index/{day.year}/QTR{q}/master.{day:%Y%m%d}.idx"
            try:
                time.sleep(.35);txt,meta=fetch(root,url,as_json=False)
                if not re.search(r"CIK\|Company Name\|Form Type\|Date Filed\|File ?Name",txt,re.I):raise ValueError("invalid index")
                rows,bad=sec_index(txt,mapping);events.extend(rows);invalid+=bad;sources.append(meta);scanned.append(str(day))
            except Exception as e:errors.append(dict(day=str(day),error=type(e).__name__))
        day-=dt.timedelta(days=1)
    events.sort(key=lambda r:(r["filed"],r["path"]),reverse=True)
    atomic(root/"equity_events.json",events)
    return dict(status="COMPLETE_SAMPLE" if len(scanned)==3 else "PARTIAL",universe=len(listed),unique_issuers=len(mapping),events=len(events),scanned_days=scanned,invalid_rows=invalid,errors=errors,sources=sources,scope="Current SEC exchange mapping, last 3 available completed index dates; not survivorship-free or all security types; no price ranking.")
def rpc(root,method,params):
    x,m=fetch(root,ETH,{"jsonrpc":"2.0","id":1,"method":method,"params":params})
    if x.get("id")!=1 or not x.get("result"):raise ValueError("RPC result unavailable")
    return x["result"],m
def chain(root):
    block,m=rpc(root,"eth_getBlockByNumber",["finalized",True]);bh=block["hash"]
    if not re.fullmatch(r"0x[0-9a-fA-F]{64}",bh):raise ValueError("block hash")
    timestamp=int(block["timestamp"],16);tx=block["transactions"]
    if timestamp>now().timestamp()+60:raise ValueError("future block")
    # Large external native ETH transfers only, with receipt success; contract internal flows excluded.
    selected=sorted([t for t in tx if int(t["value"],16)>=100*10**18 and t.get("to")],key=lambda t:int(t["value"],16),reverse=True)
    transfers=[];sources=[m];errors=[]
    for t in selected[:20]:
        try:
            r,meta=rpc(root,"eth_getTransactionReceipt",[t["hash"]]);sources.append(meta)
            if r["blockHash"]!=bh or r["transactionHash"]!=t["hash"]:raise ValueError("receipt mismatch")
            if r["status"]=="0x1":transfers.append(dict(hash=t["hash"],sender=t["from"],receiver=t["to"],eth=int(t["value"],16)/10**18))
        except Exception as e:errors.append(type(e).__name__)
    return dict(status="PARTIAL" if errors or len(selected)>20 else "COMPLETE_SAMPLE",block=int(block["number"],16),block_hash=bh,block_time_utc=dt.datetime.fromtimestamp(timestamp,UTC).isoformat(),transactions=len(tx),candidate_count=len(selected),verified_large_transfers=transfers,sources=sources,errors=errors,scope="One finalized block per scan; native external transactions >=100 ETH, receipt success, not wallet identity, exchange netflows or ERC20.")

TOKENS={"0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48":"USDC","0xdac17f958d2ee523a2206206994597c13d831ec7":"USDT"}
TRANSFER="0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
def stable_flows(root):
    block,m=rpc(root,"eth_getBlockByNumber",["finalized",False]);end=int(block["number"],16);start=end-31
    # Empty log arrays are valid provider responses.
    raw,meta=fetch(root,ETH,{"jsonrpc":"2.0","id":1,"method":"eth_getLogs","params":[dict(fromBlock=hex(start),toBlock=hex(end),address=list(TOKENS),topics=[TRANSFER])]})
    logs=raw.get("result")
    if raw.get("id")!=1 or not isinstance(logs,list):raise ValueError("RPC log result unavailable")
    amounts={v:0 for v in TOKENS.values()};counts={v:0 for v in TOKENS.values()};whales=[];seen=set()
    for r in logs:
        n=int(r["blockNumber"],16);token=TOKENS[r["address"].lower()];key=(r["transactionHash"],r["logIndex"])
        if r.get("removed") or not start<=n<=end or key in seen or len(r["topics"])!=3 or r["topics"][0].lower()!=TRANSFER:raise ValueError("unexpected log")
        seen.add(key);value=int(r["data"],16);amounts[token]+=value;counts[token]+=1
        if value>=1_000_000*10**6:whales.append(dict(token=token,amount=value/10**6,transaction=r["transactionHash"],block=n,sender="0x"+r["topics"][1][-40:],receiver="0x"+r["topics"][2][-40:]))
    return dict(status="COMPLETE_SAMPLE",from_block=start,to_block=end,counts=counts,gross_token_units={k:v/10**6 for k,v in amounts.items()},large_transfers=sorted(whales,key=lambda r:r["amount"],reverse=True)[:100],large_transfer_count=len(whales),sources=[m,meta],scope="32 finalized Ethereum blocks USDC/USDT Transfer logs; gross token units, includes mint/burn/self/contract transfers, not net exchange flows or USD settlement")

def liquidations(root):
    u=OKX+"/public/liquidation-orders?instType=SWAP&uly=BTC-USDT&state=filled&limit=100"
    x,m=fetch(root,u)
    if x["code"]!="0":raise ValueError("provider status")
    rows=[];keys=set()
    for r in x["data"]:
        for d in r["details"]:
            obj=dict(instrument=r["instId"],time=int(d["ts"]),position_side=d["posSide"],side=d["side"],contracts=float(d["sz"]),bankruptcy_price=float(d["bkPx"]))
            if obj["time"]>now().timestamp()*1000+60000 or not all(math.isfinite(obj[k]) and obj[k]>=0 for k in ("contracts","bankruptcy_price")):raise ValueError("invalid liquidation")
            key=json.dumps(obj,sort_keys=True)
            if key not in keys:rows.append(obj);keys.add(key)
    rows.sort(key=lambda r:r["time"],reverse=True)
    return dict(status="COMPLETE_SAMPLE",rows=rows,sources=[m],scope="OKX returned snapshot, contracts not USD, dedup within response; not exchange-wide historical coverage")
def funding(root):
    data={};sources=[];errors={}
    for symbol in ("BTCUSDT","ETHUSDT","SOLUSDT"):
        try:
            x,m=fetch(root,BIN+f"/fundingRate?symbol={symbol}&limit=1000");sources.append(m)
            rows=[]
            for r in x:
                if r["symbol"]!=symbol:raise ValueError("symbol")
                t=int(r["fundingTime"]);rate=float(r["fundingRate"]);mark=float(r["markPrice"])
                if not math.isfinite(rate) or not math.isfinite(mark) or mark<=0 or t>now().timestamp()*1000:raise ValueError("invalid funding")
                rows.append(dict(time=t,rate=rate,mark=mark))
            if len({r["time"] for r in rows})!=len(rows):raise ValueError("duplicate funding")
            rows.sort(key=lambda r:r["time"]);data[symbol]=rows
        except Exception as e:errors[symbol]=type(e).__name__
    # Preserve full historical rate records in local data, dashboard receives summary only.
    atomic(root/"funding_history.json",data)
    return dict(status="COMPLETE_SAMPLE" if len(data)==3 else "PARTIAL",sources=sources,errors=errors,series={k:dict(n=len(v),first=v[0]["time"],last=v[-1]["time"],last_rate=v[-1]["rate"]) for k,v in data.items() if v},scope="Binance settled historical funding, not realized strategy performance")
def btc(root):
    x,m=fetch(root,"https://mempool.space/api/blocks")
    return dict(status="COMPLETE_SAMPLE",blocks=[{k:r[k] for k in ("id","height","timestamp","tx_count","size")} for r in x],sources=[m],scope="Recent block statistics, not whale transfer or exchange flow")
def run(state):
    root=state/"multiasset_v30";root.mkdir(parents=True,exist_ok=True)
    with (root/"scan.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        result={"asof_jst":now().astimezone(ZoneInfo("Asia/Tokyo")).date().isoformat(),"started_utc":now().isoformat()}
        for name,func in (("equities",equities),("ethereum",chain),("stablecoin_flows",stable_flows),("bitcoin",btc),("funding",funding),("liquidations",liquidations)):
            try:result[name]=func(root)
            except Exception as e:result[name]={"status":"BLOCKED","error":type(e).__name__}
        try:
            from carry_v30 import run as carry
            carry(state)
        except Exception as e:atomic(root/"carry.json",{"status":"BLOCKED","error":type(e).__name__,"detail":str(e)[:160]})
        result["finished_utc"]=now().isoformat();atomic(root/(now().strftime("%Y%m%dT%H%M%S%fZ")+".json"),result);atomic(root/"latest.json",result);return result
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");a=p.parse_args();r=run(a.state);print(json.dumps({k:v.get("status") for k,v in r.items() if isinstance(v,dict)}))
