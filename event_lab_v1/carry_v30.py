"""Preregistered fixed funding carry research screen, candle-open proxy, no live fill claim."""
import argparse,datetime as dt,json,math
from pathlib import Path
from multiasset_v30 import fetch,now,BIN,SPOT
from shadow_v27 import atomic
H=3600000
RULE={"symbol":"BTCUSDT","window_days":40,"hold_hours":8,"delay_hours":1,"threshold":0.0001,"fee_per_leg_side":0.0005,"split":"first 20 days reference; last 20 days OOS; fixed thresholds, no optimization","capital":"fully funded spot plus short perpetual equal BTC amount; return denominator total entry gross notional"}
def scheduled(t):
    slot=round(t/(8*H))*8*H
    if abs(t-slot)>1000:raise ValueError("funding not on regular settlement slot")
    return slot
def candles(rows,lo,hi):
    x={}
    for r in rows:
        t=int(r[0]);p=float(r[1])
        if t in x or not math.isfinite(p) or p<=0 or t%H or not lo<=t<=hi:raise ValueError("invalid candle")
        x[t]=p
    return x
def evaluate(rates,spot,perp,lo,mid,hi):
    out=[]
    for previous,current in zip(rates,rates[1:]):
        t=previous["time"];settle=current["time"]
        # Entry one hour after observed funding; exit one hour after next regular 8h funding.
        e=t+H;z=settle+H
        if settle-t!=8*H or e<lo or z>=hi or previous["rate"]<RULE["threshold"]:continue
        if e<mid<=z:continue
        if not all(k in d for d in (spot,perp) for k in (e,z)):continue
        a,b,c,d=spot[e],perp[e],spot[z],perp[z]
        fee=RULE["fee_per_leg_side"]*(a+b+c+d)
        funding=current["rate"]*current["mark"]
        gross=c-a+b-d+funding
        out.append(dict(entry=e,exit=z,split="OOS" if e>=mid else "REFERENCE",spot_entry=a,perp_entry=b,spot_exit=c,perp_exit=d,funding=funding,fee=fee,net_pnl=gross-fee,return_on_gross=(gross-fee)/(a+b)))
    return out
def run(state):
    root=state/"multiasset_v30";root.mkdir(parents=True,exist_ok=True)
    hi=int(now().timestamp()*1000)//H*H;lo=hi-40*24*H;mid=lo+20*24*H
    # fetch each independently; never substitute an indicative price.
    src=[]
    r,m=fetch(root,BIN+f"/fundingRate?symbol=BTCUSDT&startTime={lo}&endTime={hi}&limit=1000");src.append(m)
    rates=sorted([dict(time=scheduled(int(x["fundingTime"])),raw_time=int(x["fundingTime"]),rate=float(x["fundingRate"]),mark=float(x["markPrice"])) for x in r if x["symbol"]=="BTCUSDT"],key=lambda x:x["time"])
    if len({x["time"] for x in rates})!=len(rates) or any(not math.isfinite(x["rate"]) or not math.isfinite(x["mark"]) or x["mark"]<=0 or not lo<=x["time"]<=hi for x in rates):raise ValueError("funding integrity")
    p,m=fetch(root,BIN+f"/klines?symbol=BTCUSDT&interval=1h&startTime={lo}&endTime={hi}&limit=1000");src.append(m)
    s,m=fetch(root,SPOT+f"/klines?symbol=BTCUSDT&interval=1h&startTime={lo}&endTime={hi}&limit=1000");src.append(m)
    sp,pp=candles(s,lo,hi),candles(p,lo,hi)
    expected=set(range(lo,hi,H))
    if not expected.issubset(sp) or not expected.issubset(pp):raise ValueError("incomplete hourly candles")
    if len(rates)<100 or any(b["time"]-a["time"]!=8*H for a,b in zip(rates,rates[1:])) or rates[0]["time"]-lo>8*H or hi-rates[-1]["time"]>8*H:raise ValueError("incomplete regular funding history")
    trades=evaluate(rates,sp,pp,lo,mid,hi)
    stats={}
    for split in ("REFERENCE","OOS"):
        xs=[r for r in trades if r["split"]==split];stats[split]={"n":len(xs),"net_pnl_usd_per_1_btc_each_leg":sum(r["net_pnl"] for r in xs),"mean_return_on_gross":sum(r["return_on_gross"] for r in xs)/len(xs) if xs else None}
    result=dict(status="HISTORICAL_PROXY_RESEARCH_ONLY",rule=RULE,lo=lo,mid=mid,hi=hi,source=src,coverage=dict(funding=len(rates),spot=len(sp),perp=len(pp)),stats=stats,trades=trades,limitations="Candle-open proxy not executable simultaneous fills. Fixed 5bp fees, no borrow/market impact, funding mark from exchange. Historical split not prospective certification.")
    atomic(root/"carry.json",result);return result
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");a=p.parse_args()
    try:r=run(a.state);print(json.dumps({k:r[k] for k in ("status","coverage","stats")}))
    except Exception as e:
        r={"status":"BLOCKED","error":type(e).__name__,"detail":str(e)[:160]};atomic(a.state/"multiasset_v30/carry.json",r);print(json.dumps(r));raise SystemExit(2)
