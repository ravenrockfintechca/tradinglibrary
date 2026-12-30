"""Read-only research catalog and event research primitives. No brokerage integration."""
import argparse, datetime as dt, json, math, os, re, subprocess, tempfile
from pathlib import Path
from zoneinfo import ZoneInfo
import yaml

REMOTE = "https://github.com/ravenrockfintechca/tradinglibrary.git"

def finite(*xs):
    result = tuple(float(x) for x in xs)
    if not all(math.isfinite(x) for x in result): raise ValueError("nonfinite input")
    return result

def event_variance(iv_before, t_before, iv_after, t_after, base_interval_variance):
    a,t,b,u,v=finite(iv_before,t_before,iv_after,t_after,base_interval_variance)
    if min(a,b,t,v)<0 or u<=t: raise ValueError("invalid tenor/variance")
    result=b*b*u-a*a*t-v
    if result<0: raise ValueError("negative residual; inspect quotes and baseline")
    return result

def expected_payoff(probabilities, pnl_after_premium, cost):
    p=finite(*probabilities); x=finite(*pnl_after_premium); c,=finite(cost)
    if not p or len(p)!=len(x) or min(p)<0 or max(p)>1 or not math.isclose(sum(p),1,abs_tol=1e-9) or c<0:
        raise ValueError("invalid probabilities, payoffs or cost")
    return sum(a*b for a,b in zip(p,x))-c

def macro_residual(observed_return, conditional_prediction, residual_scale):
    a,b,s=finite(observed_return,conditional_prediction,residual_scale)
    if s<=0: raise ValueError("positive scale required")
    return (a-b)/s

def revision_score(new_expected_cashflow, old_expected_cashflow, equity_value):
    n,o,v=finite(new_expected_cashflow,old_expected_cashflow,equity_value)
    if v<=0: raise ValueError("positive equity value required")
    return (n-o)/v

def validate_asof(published_at, decision_at):
    a,b=(dt.datetime.fromisoformat(x.replace("Z","+00:00")) for x in (published_at,decision_at))
    if a.tzinfo is None or b.tzinfo is None or a>b: raise ValueError("missing timezone or look-ahead")
    return True

def candidate(ev, point_in_time, executable_quotes, out_of_sample, risk_review):
    if not all(x is True for x in (point_in_time,executable_quotes,out_of_sample,risk_review)):
        return {"status":"DATA_GATED","reason":"manual evidence gates incomplete"}
    val,=finite(ev)
    return {"status":"PAPER_REVIEW" if val>0 else "NO_TRADE","ev":val,"reason":"research only; no live trade"}

def catalog(legacy, qsi, main_sha, qsi_sha):
    if not isinstance(legacy,list) or not isinstance(qsi.get("entries"),list): raise ValueError("invalid catalog schema")
    rows=[]; ids=set()
    for i,row in enumerate(legacy):
        if not isinstance(row,dict) or not row.get("name") or not row.get("path"): raise ValueError("invalid legacy row")
        rows.append({**row,"catalog_id":f"LEGACY:{row['path']}","source_ref":"main","source_sha":main_sha,"executable":False})
    for row in qsi["entries"]:
        ident=row.get("id")
        if not isinstance(ident,str) or not ident or ident in ids: raise ValueError("invalid or duplicate QSI id")
        ids.add(ident)
        rows.append({**row,"catalog_id":ident,"source_ref":"qsi/daily","source_sha":qsi_sha,"executable":False})
    if len({r['catalog_id'] for r in rows})!=len(rows): raise ValueError("duplicate catalog ID")
    return rows

def select_daily(branches, asof):
    cutoff=dt.date.fromisoformat(asof)
    result=[]
    for name in branches:
        if not re.fullmatch(r"qsi/daily-\d{4}-\d{2}-\d{2}",name): continue
        try: day=dt.date.fromisoformat(name.rsplit("daily-",1)[1])
        except ValueError: continue
        if day<=cutoff: result.append(name)
    if not result: raise ValueError("no eligible daily research branch")
    return max(result)

def git(*args):
    return subprocess.run(["git",*args],check=True,capture_output=True,text=True,timeout=180).stdout

def atomic_json(path, value):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=path.parent,delete=False) as f:
        json.dump(value,f,ensure_ascii=False,indent=2); f.write("\n"); temp=Path(f.name)
    os.replace(temp,path)

def sync(remote, state, asof=None):
    """Fetch public Git objects, inspect only; never checkout, import, or execute remote code."""
    state=Path(state).resolve(); state.mkdir(parents=True,exist_ok=True)
    asof=asof or dt.datetime.now(ZoneInfo("Asia/Tokyo")).date().isoformat()
    mirror=state/"mirror.git"
    try:
        if not mirror.exists(): git("init","--bare",str(mirror))
        refs={}
        for line in git("ls-remote","--heads",remote).splitlines():
            sha,ref=line.split("\t")
            if re.fullmatch(r"[0-9a-f]{40}",sha): refs[ref.removeprefix("refs/heads/")]=sha
        latest=select_daily(refs,asof)
        main,daily=refs["main"],refs[latest]
        # Explicit named ref fetch; verify object SHA to detect concurrent movement.
        for name,sha,slot in [("main",main,"main"),(latest,daily,"daily")]:
            destination="refs/eventlab/"+slot
            git("--git-dir",str(mirror),"fetch","--no-tags",remote,f"+refs/heads/{name}:{destination}")
            actual=git("--git-dir",str(mirror),"rev-parse",destination).strip()
            if actual!=sha: raise ValueError("remote ref changed during fetch; retry next run")
        def show(sha,path): return git("--git-dir",str(mirror),"show",sha+":"+path)
        def paths(sha): return set(git("--git-dir",str(mirror),"ls-tree","-r","--name-only",sha).splitlines())
        lm=yaml.safe_load(show(main,"strategy_index.yaml"))
        q=json.loads(show(daily,"qsi/index.json"))
        rows=catalog(lm["strategies"],q,main,daily)
        main_paths,daily_paths=paths(main),paths(daily)
        for row in rows:
            path=row.get("code_path") or row.get("path")
            row["declared_path_exists"]=bool(path and path in (main_paths if row["source_ref"]=="main" else daily_paths))
        indexed={r.get("path") for r in rows}|{r.get("code_path") for r in rows}
        result={"schema_version":1,"asof_jst":asof,"synced_at_utc":dt.datetime.now(dt.timezone.utc).isoformat(),
                "main_sha":main,"qsi_ref":latest,"qsi_sha":daily,"count":len(rows),
                "status":"SYNCED" if latest.endswith(asof) else "STALE_RESEARCH",
                "qsi_scope":q.get("scope"),"history_001_055":q.get("history_001_055"),
                "entries":rows,"unindexed_code_paths":sorted(p for p in main_paths|daily_paths if p.endswith((".py",".ipynb")) and p not in indexed)}
        atomic_json(state/"catalog.json",result)
        atomic_json(state/"sync_status.json",{k:result[k] for k in ("status","asof_jst","synced_at_utc","count","main_sha","qsi_ref","qsi_sha")})
        return result
    except Exception as exc:
        atomic_json(state/"sync_status.json",{"status":"SYNC_FAILED","asof_jst":asof,"error_type":type(exc).__name__})
        raise

if __name__=="__main__":
    p=argparse.ArgumentParser(); p.add_argument("--state",type=Path,required=True); p.add_argument("--remote",default=REMOTE)
    args=p.parse_args(); result=sync(args.remote,args.state)
    print(json.dumps({k:v for k,v in result.items() if k not in ("entries","unindexed_code_paths")},ensure_ascii=False))
