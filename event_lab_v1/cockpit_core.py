"""Read-only strategy cockpit and evidence-bound research helpers (no orders)."""
from dataclasses import dataclass,asdict
from pathlib import Path
from datetime import date,datetime,timezone
import hashlib,json,math,os,re,subprocess,sys,uuid
import numpy as np
import pandas as pd
APP=Path(__file__).resolve().parent
TICKERS=("SPY","QQQ","IWM")
FAMILIES=("CPI","NFP","FOMC","ECB","BOJ")
@dataclass(frozen=True)
class Strategy:
    id:str
    title:str
    version:int
    mode:str
    structure:str=""
    gate:bool=False
    legacy:bool=False
    @property
    def hold(self):
        return {"SHORT_H1":1,"COMMON_H1":1,"COMMON_H3":3,"COMMON_H5":5}.get(self.mode,3 if self.version in (18,19,20,21,22,23) else 3 if self.version==24 and self.mode in ("E1_H3","E2_H3","ENTRY_RANK") else None)

def registry():
    out=[]
    for s,f in (("CALENDAR","CPI/NFP Calendar"),("DEBIT","FOMC/ECB Debit")):
        for m in ("BASE_H3","FAMILY_SURFACE","ADAPTIVE_EXIT","STRICT_GATE"):
            out.append(Strategy(f"25/{s}/{m}",f"V2.5 · {f} · {m}",25,m,s))
    for s,f in (("CALENDAR","CPI/NFP Calendar"),("DEBIT","FOMC/ECB Debit")):
        for m in ("E1_H3","E2_H3","ENTRY_RANK","STOPPING","RISK_EXIT","CONDITIONAL_GATE"):
            out.append(Strategy(f"24/{s}/{m}",f"V2.4 · {f} · {m}",24,m,s))
    for s,f in (("CALENDAR","CPI/NFP Calendar"),("DEBIT","FOMC/ECB Debit")):
        for m in ("BASE","FRICTION","DEPTH","ATM","UTILITY_RANK","UTILITY_GATE"):
            out.append(Strategy(f"23/{s}/{m}",f"V2.3 · {f} · {m}",23,m,s))
    for s,f in (("CALENDAR","CPI/NFP Calendar"),("DEBIT","FOMC/ECB Debit")):
        for m in ("BASE","ROBUST","STRUCTURAL","CONDITIONAL","STRICT"):
            out.append(Strategy(f"22/{s}/{m}",f"V2.2 · {f} · {m}",22,m,s))
    for m in ("CALENDAR","DIAGONAL","DEBIT","POOLED","PARTIAL","BAYES_GATE"):
        out.append(Strategy(f"21/{m}",f"V2.1 · {m}",21,m))
    for m in ("CALENDAR_SSVI","DIAGONAL_SSVI","DEBIT_BASE","EQUAL_EXPERT","ONLINE_MEAN","ONLINE_NO_TRADE"):
        out.append(Strategy(f"20/{m}",f"V2.0 · {m}",20,m))
    for v,modes in ((17,("SHORT_H1","COMMON_H1","COMMON_H3","COMMON_H5")),(18,("CALENDAR","DIAGONAL")),(19,("CALENDAR",))):
        for m in modes:
            for gate in ((False,True) if v in (18,19) else (False,)):
                tag="/SSVI" if gate else ""
                out.append(Strategy(f"{v}/{m}{tag}",f"V1.{v-10} · {m}{tag}",v,m,gate=gate,legacy=True))
    d={x.id:x for x in out}
    if len(d)!=len(out):raise ValueError("duplicate strategy id")
    return d
REGISTRY=registry()
RUNNERS={20:"backtest_v20.py",21:"backtest_v21.py",22:"qualify_v22.py",23:"qualify_v23.py",24:"qualify_v24.py",25:"qualify_v25.py"}
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def _within(root,relative):
    root=Path(root).resolve();p=(root/relative).resolve()
    if not p.is_relative_to(root):raise ValueError("path outside state")
    return p
def _json(p):
    if p.stat().st_size>30_000_000:raise ValueError("oversized metadata")
    return json.loads(p.read_text())
def _available(state,s):
    d=Path(state)/f"backtest_v{s.version}"
    return all((d/f"{t}_trades.csv").is_file() for t in TICKERS) if s.legacy else (d/"selections.csv").is_file()
def data_state(state,s):
    state=Path(state)
    if _available(state,s):return state
    fallback=APP/f"snapshots/v{s.version}"
    return fallback if _available(fallback,s) else state
def available(state,s):return _available(data_state(state,s),s)
def raw_rows(state,strategy_id):
    s=REGISTRY[strategy_id];root=data_state(state,s);v=f"backtest_v{s.version}"
    files=[_within(root,f"{v}/{t}_trades.csv") for t in TICKERS] if s.legacy else [_within(root,f"{v}/selections.csv")]
    if not all(p.is_file() for p in files):raise FileNotFoundError("Run or stage required historical reports first. No automatic download.")
    d=pd.concat([pd.read_csv(p) for p in files],ignore_index=True)
    if s.legacy:
        if s.version!=19:d=d[d["variant"].eq(s.mode)]
        if s.gate:d=d[d["gate"].eq(True)]
        d=d.assign(status="COMPLETED") # legacy trade CSVs contain only settled quotes
    else:
        d=d[d["mode"].eq(s.mode)]
        if s.structure:d=d[d["structure"].eq(s.structure)]
    required={"event","entry","exit","ticker","family","risk","pnl","status"}
    if not required.issubset(d.columns):raise ValueError("historical data contract mismatch")
    if len(d):
        if not d["ticker"].isin(TICKERS).all() or not d["status"].isin(["COMPLETED","UNRESOLVED_EXIT"]).all():raise ValueError("unexpected rows")
        if not ((d["event"]<d["entry"])&(d["entry"]<d["exit"])).all():raise ValueError("invalid timeline")
        if not np.isfinite(d[["risk","pnl"]].to_numpy(float)).all() or not (d["risk"]>0).all():raise ValueError("invalid cashflows")
    return d.copy(),files
@dataclass(frozen=True)
class Params:
    start:str="2023-01-01"
    end:str="2025-12-31"
    tickers:tuple=TICKERS
    families:tuple=FAMILIES
    extra_cost_per_leg_side:float=0.
    min_iv_premium_pp:float=0.
    max_signal_friction_pct:float=100.
    def validate(self):
        a,b=date.fromisoformat(self.start),date.fromisoformat(self.end)
        if a>b or a<date(2016,1,1) or b>date(2025,12,31):raise ValueError("archive range 2016-2025")
        if not self.tickers or not set(self.tickers)<=set(TICKERS) or not self.families or not set(self.families)<=set(FAMILIES):raise ValueError("invalid universe")
        vals=(self.extra_cost_per_leg_side,self.min_iv_premium_pp,self.max_signal_friction_pct)
        if not all(math.isfinite(x) and x>=0 for x in vals) or vals[0]>100 or vals[1]>100 or vals[2]>100:raise ValueError("invalid parameters")
def evaluate(state,strategy_id,p=Params(),*,row_source=None):
    p.validate();s=REGISTRY[strategy_id]
    if row_source is None:state=data_state(state,s);d,files=raw_rows(state,strategy_id)
    else: d,files=row_source;d=d.copy()
    d=d[d["ticker"].isin(p.tickers)&d["family"].isin(p.families)&d["event"].ge(p.start)&d["exit"].le(p.end)].copy()
    pre=len(d)
    if p.min_iv_premium_pp>0:
        col="post_iv_premium" if s.version==22 else "premium"
        if col not in d or (s.structure and s.structure=="DEBIT"):raise ValueError("IV premium unavailable for selected strategy")
        d=d[pd.to_numeric(d[col],errors="coerce").ge(p.min_iv_premium_pp/100)].copy()
    if p.max_signal_friction_pct<100:
        if "signal_friction" not in d:raise ValueError("friction filter only available on V2.2")
        d=d[pd.to_numeric(d["signal_friction"],errors="coerce").le(p.max_signal_friction_pct/100)].copy()
    # All registered modes are two-leg structures. Additional cost includes entry + exit.
    d["adjusted_pnl"]=d["pnl"]-4*p.extra_cost_per_leg_side
    q=d[d["status"].eq("COMPLETED")].copy().sort_values(["exit","event","ticker"])
    q["unit_return"]=q["adjusted_pnl"]/q["risk"]
    risk=float(q.risk.sum());net=float(q.adjusted_pnl.sum());n=len(q)
    u=q.unit_return.to_numpy(float);wins=u[u>0];loss=u[u<0]
    metrics={"n":n,"event_dates":int(q.event.nunique()),"unresolved":int(len(d)-n),"net_pnl":net,"cum_debit":risk,"return_on_debit":net/risk if risk else None,"win_rate":float(np.mean(u>0)) if n else None,
        "mean_unit_return":float(u.mean()) if n else None,"payoff_ratio":float(wins.mean()/-loss.mean()) if len(wins) and len(loss) else None,"es10":float(np.sort(u)[:max(1,math.ceil(.1*n))].mean()) if n else None,
        "loss_of_debit_stress_pnl":float(net-d.loc[d.status.eq("UNRESOLVED_EXIT"),"risk"].sum()-4*p.extra_cost_per_leg_side*(len(d)-n)),"before_parameter_filters":pre}
    source=[{"path":str(x.relative_to(Path(state).resolve())),"sha256":sha(x)} for x in files]
    return {"strategy":asdict(s),"params":asdict(p),"metrics":metrics,"sources":source,"qualification":"RESEARCH_ONLY","data_root":str(Path(state).resolve()),"note":"Stored historical selections; filters and extra fees are exploratory, not model retraining, independent holdout or portfolio returns. Legacy settled-only tables omit unresolved entries."},q
def verify(state,strategy_id):
    s=REGISTRY[strategy_id];state=data_state(state,s);base=_within(state,f"backtest_v{s.version}");ep=APP/f"V{s.version}_EVIDENCE.json"
    evidence=_json(ep) if ep.is_file() else {}
    snapshot=(Path(state).resolve()==(APP/f"snapshots/v{s.version}").resolve())
    expected=evidence.get("snapshot_sha256" if snapshot else "output_sha256",{})
    names=([f"{t}_trades.csv" for t in TICKERS] if s.legacy else ["selections.csv","report.json"])
    out=[]
    for n in names:
        p=_within(base,n);actual=sha(p) if p.is_file() else None;exp=expected.get(n)
        out.append({"path":f"backtest_v{s.version}/{n}","actual":actual,"expected":exp,"status":"MISSING" if not actual else "MATCH" if exp==actual else "MISMATCH" if exp else "UNPINNED"})
    return {"strategy":strategy_id,"evidence":ep.name if ep.is_file() else None,"evidence_sha256":sha(ep) if ep.is_file() else None,"files":out,"status":"CHECKED" if all(x["status"]=="MATCH" for x in out) else "REVIEW_REQUIRED","qualification":"RESEARCH_ONLY","snapshot":snapshot}
def catalog_search(state,query="",limit=30):
    p=_within(state,"catalog.json")
    if not p.exists():return {"status":"NO_LOCAL_CATALOG","entries":[]}
    x=_json(p);terms=re.findall(r"[\w-]+",query.lower())
    entries=[]
    for r in x.get("entries",[]):
        fields={k:r.get(k) for k in ("catalog_id","name","title","description","mechanism_key","category","tags","path","code_path","source_ref","source_sha","declared_path_exists","verification","deployment","bibliography_status","doi","reported_date")}
        text=json.dumps(fields,ensure_ascii=False).lower()
        score=sum(t in text for t in terms)
        if not terms or score:entries.append((score,{**fields,"executable":False}))
    entries.sort(key=lambda z:(z[0],str(z[1].get("reported_date") or ""),str(z[1]["catalog_id"])),reverse=True)
    return {"status":x.get("status","UNKNOWN"),"asof_jst":x.get("asof_jst"),"count":x.get("count"),"main_sha":x.get("main_sha"),"qsi_sha":x.get("qsi_sha"),"qsi_ref":x.get("qsi_ref"),"entries":[z[1] for z in entries[:limit]]}
def save_preset(state,result):
    # immutable per unique ID, local research evidence only
    d=_within(state,"cockpit/presets");d.mkdir(parents=True,exist_ok=True)
    p=d/(datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")+"-"+uuid.uuid4().hex[:8]+".json")
    with p.open("x") as f:json.dump(result,f,ensure_ascii=False,indent=2,allow_nan=False)
    return p
def list_presets(state):
    d=_within(state,"cockpit/presets");return sorted(d.glob("*.json"),reverse=True)[:100]
def load_preset(state,name):
    if not re.fullmatch(r"[0-9TZ-]+[0-9a-f]{8}\.json",name):raise ValueError("invalid preset id")
    x=_json(_within(state,"cockpit/presets/"+name));sid=x["strategy"]["id"]
    if sid not in REGISTRY:raise ValueError("unregistered strategy")
    p=Params(**x["params"]);p.validate();return sid,p
def report_snapshot(state,version):
    if version not in range(12,26):raise ValueError("unknown report")
    if not (Path(state)/f"backtest_v{version}/report.json").is_file():state=APP/f"snapshots/v{version}"
    p=_within(state,f"backtest_v{version}/report.json")
    return {"file":str(p.relative_to(Path(state).resolve())),"sha256":sha(p),"report":_json(p)}
def launch_frozen(state,version):
    if version not in RUNNERS:raise ValueError("no approved offline runner")
    if Path(state).resolve().is_relative_to((APP/"snapshots").resolve()):raise ValueError("read-only research snapshot; stage real archive first")
    root=Path(state).resolve()
    if not root.is_dir():raise ValueError("state unavailable")
    d=_within(root,"cockpit/runs");d.mkdir(parents=True,exist_ok=True)
    log=d/(f"v{version}-"+uuid.uuid4().hex[:12]+".log")
    with log.open("x") as f:
        proc=subprocess.Popen([sys.executable,str(APP/RUNNERS[version]),"--state",str(root)],cwd=APP,stdout=f,stderr=subprocess.STDOUT,env={**os.environ,"OPENBLAS_NUM_THREADS":"1"},start_new_session=True)
    return proc,log
def compare(state,ids,params):
    rows=[]
    for sid in ids:
        try:
            r,_=evaluate(state,sid,params);rows.append({"strategy":sid,**r["metrics"],"status":"RESEARCH_ONLY"})
        except (ValueError,FileNotFoundError) as e:rows.append({"strategy":sid,"status":str(e)})
    return rows
def catalog_source(state,entry):
    # Fetch only existing pinned Git object, not remote network or arbitrary file.
    ref=entry.get("source_sha");path=entry.get("code_path") or entry.get("path")
    if not isinstance(ref,str) or not re.fullmatch(r"[0-9a-f]{40}",ref):raise ValueError("source not pinned")
    if not isinstance(path,str) or not re.fullmatch(r"[A-Za-z0-9_./ -]+\.(py|ipynb|md|yaml|json)",path) or path.startswith(("/", ".")) or ".." in Path(path).parts:raise ValueError("unsupported source path")
    mirror=_within(state,"mirror.git")
    if not mirror.is_dir():raise FileNotFoundError("local mirror unavailable")
    obj=ref+":"+path
    size=int(subprocess.run(["git","--git-dir",str(mirror),"cat-file","-s",obj],check=True,capture_output=True,text=True,timeout=5).stdout)
    if size>200000:raise ValueError("source too large for preview")
    code=subprocess.run(["git","--git-dir",str(mirror),"show",obj],check=True,capture_output=True,text=True,timeout=5).stdout
    return {"reference":obj,"content":code[:16000],"truncated":len(code)>16000}
