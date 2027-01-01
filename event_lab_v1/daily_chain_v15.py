"""Bounded free-plan EOD ingestion, gap recovery and explicit provenance."""
import argparse,json,os,fcntl,hashlib
from pathlib import Path
from datetime import datetime,timedelta,timezone
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from urllib.parse import urlencode
from daily_chain_v14 import eligible_date,validate,TICKERS,NY
from backtest_v12 import atomic_json,MARKETDATA

def quota_window(now):
    n=now.astimezone(NY)
    return str(n.date()-(timedelta(days=1) if (n.hour,n.minute)<(9,30) else timedelta()))
def days_to_check(now):
    latest=eligible_date(now)
    return [latest-timedelta(days=i) for i in range(7) if (latest-timedelta(days=i)).weekday()<5]
def collect(root,token,now=None,opener=urlopen):
    now=now or datetime.now(timezone.utc)
    out=root/"raw/marketdata_v14";out.mkdir(parents=True,exist_ok=True)
    status={"utc":now.isoformat(),"source":"Market Data historical candidate","target_date":str(eligible_date(now)),"symbols":{},"gaps":[]}
    def finish(label):
        status["status"]=label;atomic_json(out/"status_v15.json",status);return status
    if not token:return finish("TOKEN_REQUIRED")
    # User must expressly confirm account is Free Forever and local candidate storage authorized.
    if not (root/"marketdata_free_confirmed").exists():return finish("FREE_PLAN_CONFIRMATION_REQUIRED")
    ledger=out/"quota_v15.json";window=quota_window(now)
    j=json.loads(ledger.read_text()) if ledger.exists() else {}
    if j.get("window")!=window:j={"window":window,"requests":0,"remaining":None,"blocked":False}
    work=[]
    for day in days_to_check(now):
        for ticker in TICKERS:
            path=out/f"{ticker}_{day}.json"
            if path.exists():
                try:
                    v=validate(json.loads(path.read_text()),ticker,day)
                    status["symbols"][f"{ticker}_{day}"]={"status":"CACHED_VALID",**v,"sha256":hashlib.sha256(path.read_bytes()).hexdigest()}
                    continue
                except Exception:status["symbols"][f"{ticker}_{day}"]={"status":"CACHE_INVALID_PRESERVED"};continue
            work.append((day,ticker,path))
    for day,ticker,path in work:
        key=f"{ticker}_{day}"
        if j["blocked"] or j["requests"]>=3 or (j["remaining"] is not None and j["remaining"]<40):
            status["gaps"].append(key);continue
        # At most 3 calls per provider quota window, including errors/interruption.
        j["requests"]+=1;atomic_json(ledger,j)
        url=MARKETDATA.replace("/SPY/","/"+ticker+"/")+"?"+urlencode({"date":str(day),"expiration":"all","dte":"0-45","nonstandard":"false"})
        try:
            with opener(Request(url,headers={"Authorization":"Bearer "+token,"User-Agent":"ZTrader research"}),timeout=45) as resp:
                data=json.loads(resp.read(32*1024*1024));remaining=resp.headers.get("X-Api-Ratelimit-Remaining")
                limit=resp.headers.get("X-Api-Ratelimit-Limit");consumed=resp.headers.get("X-Api-Ratelimit-Consumed")
            if limit!="100" or remaining is None or consumed is None:
                j["blocked"]=True;status["symbols"][key]={"status":"QUOTA_HEADERS_UNVERIFIED"};continue
            j["remaining"]=int(remaining)
            if data.get("s")=="no_data":
                status["symbols"][key]={"status":"PROVIDER_NO_DATA","consumed":int(consumed)};continue
            v=validate(data,ticker,day)
            if j["remaining"]<0 or int(consumed)>40:j["blocked"]=True
            atomic_json(path,data)
            status["symbols"][key]={"status":"CAPTURED_CANDIDATE",**v,"sha256":hashlib.sha256(path.read_bytes()).hexdigest(),"consumed":int(consumed),"remaining":j["remaining"]}
        except HTTPError as e:
            j["blocked"]=True;status["symbols"][key]={"status":"HTTP_ERROR","code":e.code}
        except Exception as e:
            j["blocked"]=True;status["symbols"][key]={"status":"REJECTED","reason":type(e).__name__}
        finally:atomic_json(ledger,j)
    status["quota"]=j
    target=[status["symbols"].get(f"{x}_{status['target_date']}",{}).get("status") for x in TICKERS]
    return finish("LATEST_CANDIDATES_COMPLETE" if all(s in ("CACHED_VALID","CAPTURED_CANDIDATE") for s in target) else "PARTIAL_OR_BLOCKED")

def main():
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");a=p.parse_args()
    a.state.mkdir(parents=True,exist_ok=True);fp=a.state/"marketdata_v14_token.txt";t=os.environ.get("MARKETDATA_TOKEN")
    if not t and fp.exists():
        if fp.stat().st_mode&0o077:raise SystemExit("Token file permissions must be 600")
        t=fp.read_text().strip()
    with (a.state/"marketdata_v14.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);print(json.dumps(collect(a.state,t),indent=2))
if __name__=="__main__":main()
