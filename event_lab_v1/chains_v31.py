"""Read-only finalized USDC event research, signed chain id and pinned token addresses."""
import argparse,json,re,fcntl,shutil
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from multiasset_v30 import fetch,now,TRANSFER
from shadow_v27 import atomic
CHAINS={
 "Ethereum":(1,"https://ethereum-rpc.publicnode.com","0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48"),
 "Base":(8453,"https://base-rpc.publicnode.com","0x833589fcd6edb6e08f4c7c32d4f71b54bda02913"),
 "Arbitrum":(42161,"https://arb1.arbitrum.io/rpc","0xaf88d065e77c8cc2239327c5edb3a432268e5831"),
 "Optimism":(10,"https://mainnet.optimism.io","0x0b2c639c533813f4aa9d7837caf62653d097ff85"),
 "Polygon":(137,"https://polygon-bor-rpc.publicnode.com","0x3c499c542cef5e3811e1192ce70d8cc03d5c3359")}
ZERO="0x"+"0"*40
def rpc(root,url,method,params):
    x,m=fetch(root,url,{"jsonrpc":"2.0","id":1,"method":method,"params":params})
    if x.get("id")!=1 or "result" not in x or x["result"] is None:raise ValueError("RPC error")
    return x["result"],m
def addr(topic):
    if not re.fullmatch(r"0x0{24}[0-9a-fA-F]{40}",topic):raise ValueError("address topic")
    return "0x"+topic[-40:].lower()
def aggregate(logs,contract,lo,hi,watch):
    counts=dict(transfer=0,mint=0,burn=0,self=0);amounts={k:0 for k in counts};seen=set();whales=[];wallets={w:0 for w in watch}
    for r in logs:
        block=int(r["blockNumber"],16);tx=r["transactionHash"];key=(tx,int(r["logIndex"],16))
        if r.get("removed") or r["address"].lower()!=contract or not lo<=block<=hi or key in seen or len(r["topics"])!=3 or r["topics"][0].lower()!=TRANSFER or not re.fullmatch(r"0x[0-9a-fA-F]{64}",tx) or not re.fullmatch(r"0x[0-9a-fA-F]{64}",r["data"]):raise ValueError("invalid or duplicate transfer log")
        seen.add(key);fr,to=map(addr,r["topics"][1:]);v=int(r["data"],16)
        kind="mint" if fr==ZERO else "burn" if to==ZERO else "self" if fr==to else "transfer"
        counts[kind]+=1;amounts[kind]+=v
        if fr in wallets:wallets[fr]-=v
        if to in wallets:wallets[to]+=v
        if v>=1_000_000*10**6:whales.append(dict(tx=tx,log_index=key[1],block=block,sender=fr,receiver=to,kind=kind,amount_raw=str(v),usdc=v/10**6))
    return dict(log_count=len(seen),counts=counts,amount_raw={k:str(v) for k,v in amounts.items()},gross_units={k:v/10**6 for k,v in amounts.items()},large_count=len(whales),large=sorted(whales,key=lambda x:int(x["amount_raw"]),reverse=True)[:100],watchlist_net_units={k:v/10**6 for k,v in wallets.items()})
def scan(root,name,spec,watch):
    cid,url,token=spec;src=[]
    ident,m=rpc(root,url,"eth_chainId",[]);src.append(m)
    if int(ident,16)!=cid:raise ValueError("chain ID mismatch")
    end,m=rpc(root,url,"eth_getBlockByNumber",["finalized",False]);src.append(m)
    hi=int(end["number"],16);lo=max(0,hi-31)
    start,m=rpc(root,url,"eth_getBlockByNumber",[hex(lo),False]);src.append(m)
    if int(start["number"],16)!=lo or int(start["timestamp"],16)>int(end["timestamp"],16) or int(end["timestamp"],16)>now().timestamp()+60:raise ValueError("block range")
    decimals,m=rpc(root,url,"eth_call",[{"to":token,"data":"0x313ce567"},hex(hi)]);src.append(m)
    if int(decimals,16)!=6:raise ValueError("USDC decimals mismatch")
    logs,m=rpc(root,url,"eth_getLogs",[dict(fromBlock=hex(lo),toBlock=hex(hi),address=token,topics=[TRANSFER])]);src.append(m)
    if not isinstance(logs,list):raise ValueError("log type")
    again,m=rpc(root,url,"eth_getBlockByNumber",[hex(hi),False]);src.append(m)
    if again["hash"]!=end["hash"]:raise ValueError("finalized boundary changed")
    return dict(status="COMPLETE_SAMPLE",chain=name,chain_id=cid,token=token,from_block=lo,to_block=hi,from_time=int(start["timestamp"],16),to_time=int(end["timestamp"],16),end_hash=end["hash"],sources=src,**aggregate(logs,token,lo,hi,watch))
def run(state):
    root=state/"chains_v31";root.mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(root).free<1_000_000_000:raise ValueError("free disk below 1 GB; stop without deleting raw data")
    cfg=root/"watchlist.json";watch=json.loads(cfg.read_text()) if cfg.is_file() else {}
    for k,rows in watch.items():
        if k not in CHAINS or not isinstance(rows,list) or len(rows)>100 or any(not re.fullmatch(r"0x[0-9a-fA-F]{40}",w) or w.lower()==ZERO for w in rows):raise ValueError("invalid owner watch list")
    with (root/"scan.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        def one(item):
            name,spec=item
            try:return name,scan(root,name,spec,{w.lower() for w in watch.get(name,[])})
            except Exception as e:return name,dict(status="BLOCKED",error=type(e).__name__,detail=str(e)[:140])
        with ThreadPoolExecutor(max_workers=3) as pool:chains=dict(pool.map(one,CHAINS.items()))
        r=dict(asof_utc=now().isoformat(),chains=chains,scope="32 finalized blocks per chain; different time lengths, gross native USDC units, not exchange attribution or bridge-adjusted net flows. Owner watchlist optional; no wallet owners inferred.")
        atomic(root/"latest.json",r);atomic(root/(now().strftime("%Y%m%dT%H%M%S%fZ")+".json"),r);return r
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");a=p.parse_args();r=run(a.state);print(json.dumps({k:{a:b for a,b in v.items() if a not in ("sources","large")} for k,v in r["chains"].items()}))
