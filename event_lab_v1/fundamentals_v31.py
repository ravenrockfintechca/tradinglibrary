"""PIT fundamentals, current universe only, SEC raw evidence, bounded incremental scan."""
import argparse,datetime as dt,json,math,sqlite3,time,fcntl,re,shutil
from pathlib import Path
from multiasset_v30 import fetch,now
from shadow_v27 import atomic
DB="facts.sqlite"
TAGS={"revenue":("RevenueFromContractWithCustomerExcludingAssessedTax","Revenues","SalesRevenueNet"),"income":("NetIncomeLoss","ProfitLoss"),"cfo":("NetCashProvidedByUsedInOperatingActivities",),"assets":("Assets",),"equity":("StockholdersEquity",)}
FORMS={"10-K","10-K/A","20-F","20-F/A","40-F","40-F/A"}
def connect(root):
    root.mkdir(parents=True,exist_ok=True);db=sqlite3.connect(root/DB,timeout=20)
    db.executescript("""CREATE TABLE IF NOT EXISTS facts(cik INTEGER,metric TEXT,tag TEXT,priority INTEGER,start TEXT,end TEXT,filed TEXT,accn TEXT,value REAL,sha TEXT,PRIMARY KEY(cik,metric,tag,start,end,filed,accn,value));
    CREATE INDEX IF NOT EXISTS pit ON facts(cik,metric,filed,end);
    CREATE TABLE IF NOT EXISTS coverage(cik INTEGER PRIMARY KEY,checked TEXT,status TEXT,sha TEXT,n INTEGER);""")
    return db
def norm(doc,cik,sha):
    if int(doc["cik"])!=cik:raise ValueError("CIK mismatch")
    facts=doc["facts"].get("us-gaap",{});out=[]
    for metric,tags in TAGS.items():
        for priority,tag in enumerate(tags):
            for x in facts.get(tag,{}).get("units",{}).get("USD",[]):
                if x.get("form") not in FORMS:continue
                try:
                    end=dt.date.fromisoformat(x["end"]);filed=dt.date.fromisoformat(x["filed"]);start=dt.date.fromisoformat(x["start"]) if x.get("start") else None
                    v=float(x["val"]);acc=x["accn"]
                    if not re.fullmatch(r"\d{10}-\d{2}-\d{6}",acc) or not math.isfinite(v) or end>filed:continue
                    if metric in ("assets","equity"):
                        if start is not None:continue
                    elif start is None or not 330<=(end-start).days<=400:continue
                    out.append((cik,metric,tag,priority,str(start or ""),str(end),str(filed),acc,v,sha))
                except (ValueError,KeyError,TypeError):continue
    return out
def ingest(db,doc,cik,sha):
    rows=norm(doc,cik,sha)
    with db:
        db.executemany("INSERT OR IGNORE INTO facts VALUES(?,?,?,?,?,?,?,?,?,?)",rows)
        db.execute("INSERT OR REPLACE INTO coverage VALUES(?,?,?,?,?)",(cik,now().isoformat(),"OK" if rows else "NO_US_GAAP_ANNUAL",sha,len(rows)))
    return len(rows)
def pit(db,cik,asof):
    # Only filings strictly before cutoff date, newest disclosed revision for each tag & reporting period.
    dt.date.fromisoformat(asof)
    rows=db.execute("SELECT metric,tag,priority,start,end,filed,accn,value,sha FROM facts WHERE cik=? AND filed<? AND end<? ORDER BY filed DESC,priority,accn DESC",(cik,asof,asof)).fetchall()
    epochs={}
    for r in rows:
        metric,tag,priority,start,end,filed,acc,v,sha=r
        k=(metric,end)
        # latest filed first, prefer tag priority within same filing date. Conflicts at identical accession excluded.
        if k not in epochs:epochs[k]=r
        else:
            old=epochs[k]
            if old is not None and (old[1],old[3],old[5],old[6])==(tag,start,filed,acc) and old[7]!=v:epochs[k]=None
            # Once conflict, leave unavailable for period.
    def get(metric,end):
        r=epochs.get((metric,end))
        return None if r is None else dict(value=r[7],tag=r[1],period_start=r[3],period_end=r[4],filed=r[5],accession=r[6],sha256=r[8])
    ends=sorted([k[1] for k,r in epochs.items() if k[0]=="revenue" and r and r[7]>0],reverse=True)
    for end in ends:
        prev=next((e for e in ends if 330<=(dt.date.fromisoformat(end)-dt.date.fromisoformat(e)).days<=400),None)
        if not prev:continue
        revenue,prior,income,cfo,assets,equity=[get(m,e) for m,e in (("revenue",end),("revenue",prev),("income",end),("cfo",end),("assets",end),("equity",end))]
        if not income or not cfo or not assets or assets["value"]<=0:continue
        # Avoid annual statement mismatch: comparable durations and same fiscal year end.
        if any(abs((dt.date.fromisoformat(x["period_start"])-dt.date.fromisoformat(revenue["period_start"])).days)>7 for x in (income,cfo)):continue
        age=(dt.date.fromisoformat(asof)-dt.date.fromisoformat(end)).days
        if age>550:continue
        growth=revenue["value"]/prior["value"]-1; margin=income["value"]/revenue["value"]; cash=cfo["value"]/assets["value"]
        return dict(cik=cik,asof=asof,period=end,age_days=age,growth=growth,net_margin=margin,cfo_assets=cash,score=(max(-1,min(1,growth))+max(-1,min(1,margin))+max(-1,min(1,cash)))/3,evidence={"revenue":revenue,"prior_revenue":prior,"income":income,"cfo":cfo,"assets":assets,"equity":equity})
    return None
def universe(state):
    x=json.loads((state/"multiasset_v30/universe.json").read_text());return x["rows"]
def run(state,limit=32):
    root=state/"fundamentals_v31";root.mkdir(parents=True,exist_ok=True)
    with (root/"scan.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if shutil.disk_usage(root).free<1_000_000_000:raise ValueError("free disk below 1 GB; stop without deleting raw data")
        u=universe(state);by={}
        for r in u:by.setdefault(int(r["cik"]),r)
        db=connect(root);cov={r[0]:r[1] for r in db.execute("SELECT cik,checked FROM coverage")}
        # Prioritize never-scanned coverage, not performance. First wave is deterministic broad large-cap pilot.
        seed=["AAPL","MSFT","NVDA","AMZN","GOOGL","META","BRK-B","JPM","XOM","UNH","COST","WMT","LLY","V","MA","PG"]
        rank={s:i for i,s in enumerate(seed)}
        missing=sorted((k for k in by if k not in cov),key=lambda k:(rank.get(by[k]["ticker"],999),k))
        events=state/"multiasset_v30/equity_events.json"
        recent=[]
        if events.is_file():
            for r in json.loads(events.read_text()):
                k=int(r["cik"])
                if k in by and k in cov and k not in recent and r["filed"]>=cov[k][:10] and r["form"] in FORMS:recent.append(k)
        refresh=recent+sorted((k for k in by if k in cov and k not in recent),key=lambda k:cov[k])
        batch=list(dict.fromkeys(missing[:max(1,limit*3//4)]+refresh[:limit//4]+missing))[:limit]
        errors=[];sources=[]
        for cik in batch:
            try:
                time.sleep(.3);x,m=fetch(root,f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json")
                n=ingest(db,x,cik,m["sha256"]);sources.append(dict(cik=cik,rows=n,**m))
            except Exception as e:
                errors.append(dict(cik=cik,error=type(e).__name__))
                with db:db.execute("INSERT OR IGNORE INTO coverage VALUES(?,?,?,?,?)",(cik,now().isoformat(),"FETCH_ERROR","",0))
        asof=now().date().isoformat();covered=[r[0] for r in db.execute("SELECT cik FROM coverage WHERE status='OK'") if r[0] in by]
        ranks=[]
        for cik in covered:
            r=pit(db,cik,asof)
            if r:ranks.append({**r,"ticker":by[cik]["ticker"],"name":by[cik]["name"]})
        ranks.sort(key=lambda r:r["score"],reverse=True)
        result=dict(status="FULL_CURRENT_UNIVERSE" if len(covered)==len(by) else "PARTIAL_COVERAGE",asof=asof,universe_securities=len(u),universe_issuers=len(by),covered_issuers=len(covered),rankable=len(ranks),attempted=len(batch),successful=len(sources),errors=errors,sources=sources,rows=ranks,scope="Annual US GAAP USD facts; availability strictly before UTC cutoff date, conservative; current universe only, no survivorship-free historical universe, no price/valuation or investment recommendation.")
        atomic(root/"latest.json",result);atomic(root/(now().strftime("%Y%m%dT%H%M%S%fZ")+".json"),result);db.close();return result
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");p.add_argument("--limit",type=int,default=32);a=p.parse_args();r=run(a.state,max(1,min(64,a.limit)));print(json.dumps({k:v for k,v in r.items() if k not in ("sources","rows")}))
