"""Market Data Free Forever: historical candidate snapshots, never silently merged with archive."""
import argparse, json, os, fcntl, math, re
from datetime import datetime,timedelta,timezone
from zoneinfo import ZoneInfo
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from backtest_v12 import atomic_json, MARKETDATA
NY=ZoneInfo("America/New_York")
TICKERS=("SPY","QQQ","IWM")
def eligible_date(now):
    d=(now.astimezone(NY)-timedelta(hours=24)).date()
    if (now.astimezone(NY)-timedelta(hours=24)).hour<17:d-=timedelta(days=1)
    while d.weekday()>4:d-=timedelta(days=1)
    return d
def validate(j,ticker,day):
    if j.get("s")!="ok":raise ValueError("provider no data")
    keys=("optionSymbol","strike","side","expiration","bid","ask","bidSize","askSize","iv","updated","underlyingPrice")
    n=len(j.get("optionSymbol",[]))
    if not 0<n<=40000 or any(len(j.get(k,[]))!=n for k in keys):raise ValueError("invalid chain shape")
    if len(set(j["optionSymbol"]))!=n:raise ValueError("duplicate symbols")
    clean=0; expiries=set()
    for i,sym in enumerate(j["optionSymbol"]):
        if not re.fullmatch(ticker+r"\d{6}[CP]\d{8}",sym):raise ValueError("nonstandard/wrong symbol")
        t=datetime.fromtimestamp(j["updated"][i],NY)
        if t.date()!=day or not (13<=t.hour<=16):raise ValueError("unexpected quote session")
        expiry=datetime.strptime(sym[len(ticker):len(ticker)+6],"%y%m%d").date()
        if not 0<=(expiry-day).days<=45:raise ValueError("unexpected DTE")
        if j["side"][i] not in ("call","put") or float(j["strike"][i])!=int(sym[-8:])/1000 or ("C" if j["side"][i]=="call" else "P")!=sym[-9]:raise ValueError("contract mismatch")
        try:
            b,a,bs,az,iv,u=[float(j[k][i]) for k in ("bid","ask","bidSize","askSize","iv","underlyingPrice")]
            if all(math.isfinite(x) for x in (b,a,bs,az,iv,u)) and 0<b<=a and bs>0 and az>0 and iv>0 and u>0:clean+=1;expiries.add(expiry)
        except (TypeError,ValueError):pass
    if not clean:raise ValueError("no valid quotes")
    return {"rows":n,"usable_quote_rows":clean,"expiry_count":len(expiries)}
def collect(root,token,now=None):
    out=root/"raw"/"marketdata_v14";out.mkdir(parents=True,exist_ok=True)
    day=eligible_date(now or datetime.now(timezone.utc));status={"target_date":str(day),"source":"Market Data historical, 24h+ delayed, candidate only","symbols":{}}
    if not token:
        status["status"]="TOKEN_REQUIRED";atomic_json(out/"status.json",status);return status
    # One historical request per ticker. 0-45 DTE, not all maturities.
    # Official historical billing is per 1000 returned contracts; stop on low remaining credits.
    remaining=100
    for t in TICKERS:
        path=out/f"{t}_{day}.json"
        try:
            if path.exists():
                v=validate(json.loads(path.read_text()),t,day);status["symbols"][t]={"status":"CACHED",**v};continue
            if remaining<40:status["symbols"][t]={"status":"CREDIT_GATED"};continue
            url=MARKETDATA.replace("/SPY/","/"+t+"/")+"?"+urlencode({"date":str(day),"dte":"0-45","expiration":"all","nonstandard":"false"})
            with urlopen(Request(url,headers={"Authorization":"Bearer "+token,"User-Agent":"ZTrader research"}),timeout=45) as resp:
                j=json.loads(resp.read(32*1024*1024));header=resp.headers.get("X-Api-Ratelimit-Remaining")
            v=validate(j,t,day);remaining=int(header) if header is not None and header.isdigit() else remaining-math.ceil(v["rows"]/1000)
            atomic_json(path,j);status["symbols"][t]={"status":"CAPTURED_CANDIDATE",**v,"remaining_credit_estimate":remaining}
        except HTTPError as e:
            status["symbols"][t]={"status":"HTTP_ERROR","code":e.code};break
        except Exception as e:
            status["symbols"][t]={"status":"REJECTED","error":type(e).__name__};break
    status["status"]="CANDIDATE_ONLY";atomic_json(out/"status.json",status);return status
def main():
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");a=p.parse_args()
    a.state.mkdir(parents=True,exist_ok=True);t=os.environ.get("MARKETDATA_TOKEN")
    f=a.state/"marketdata_v14_token.txt"
    if not t and f.exists():t=f.read_text().strip()
    with (a.state/"marketdata_v14.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        print(json.dumps(collect(a.state,t),indent=2))
if __name__=="__main__":main()
