"""Bounded Python-syntax strategy interpreter and daily close-to-close simulator.
Never compiles/executes user source. No import, attributes, I/O or arbitrary Python.
"""
import ast,math,hashlib,json,re,os,operator,fcntl,tempfile
from pathlib import Path
from datetime import datetime,timezone
import numpy as np
import pandas as pd
from backtest_v12 import blob_check,MANIFEST
from backtest_v14 import CROSS
APP=Path(__file__).resolve().parent
TICKERS=("SPY","QQQ","IWM")
PHASES={"development":("2016-01-01","2022-12-31"),"historical_test":("2023-01-01","2025-12-31")}
TEMPLATE='''def signal():
    fast = param("fast", 20)
    slow = param("slow", 100)
    if sma(fast) > sma(slow):
        return 1
    return 0
'''
FUNCS={"price":1,"sma":1,"momentum":1,"volatility":1,"param":2,"abs":1,"min":2,"max":2}
BIN={ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.Div:operator.truediv}
CMP={ast.Lt:operator.lt,ast.LtE:operator.le,ast.Gt:operator.gt,ast.GtE:operator.ge,ast.Eq:operator.eq,ast.NotEq:operator.ne}
NAME=re.compile(r"^[a-zA-Z][a-zA-Z0-9_]{0,31}$")
HEX=re.compile(r"^[0-9a-f]{64}$")
def digest(x):return hashlib.sha256(x).hexdigest()
def canonical(x):return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()
def number(x):
    if type(x) not in (int,float) or not math.isfinite(x) or abs(x)>1e9:raise ValueError("non-finite or oversized number")
    return float(x)
class Program:
    def __init__(self,source):
        if not isinstance(source,str) or not 1<=len(source.encode())<=8000:raise ValueError("strategy source length")
        tree=ast.parse(source)
        if sum(1 for _ in ast.walk(tree))>220:raise ValueError("too many syntax nodes")
        if len(tree.body)!=1 or type(tree.body[0]) is not ast.FunctionDef:raise ValueError("one def signal(): required")
        f=tree.body[0];a=f.args
        if getattr(f,"type_params",[]):raise ValueError("generic strategy unsupported")
        if f.name!="signal" or f.decorator_list or f.returns or any((a.posonlyargs,a.args,a.kwonlyargs,a.vararg,a.kwarg,a.defaults,a.kw_defaults)):raise ValueError("signal takes no arguments")
        self.body=f.body;self.params=set();self.check(self.body)
    def check(self,body):
        for n in body:
            if type(n) is ast.Assign and len(n.targets)==1 and type(n.targets[0]) is ast.Name and NAME.fullmatch(n.targets[0].id) and n.targets[0].id not in FUNCS:self.expr_check(n.value)
            elif type(n) is ast.Return and n.value is not None:self.expr_check(n.value)
            elif type(n) is ast.If:self.expr_check(n.test);self.check(n.body);self.check(n.orelse)
            else:raise ValueError("unsupported statement: "+type(n).__name__)
    def expr_check(self,n):
        if type(n) is ast.Constant:number(n.value)
        elif type(n) is ast.Name and NAME.fullmatch(n.id):pass
        elif type(n) is ast.BinOp and type(n.op) in BIN:self.expr_check(n.left);self.expr_check(n.right)
        elif type(n) is ast.UnaryOp and type(n.op) in (ast.UAdd,ast.USub,ast.Not):self.expr_check(n.operand)
        elif type(n) is ast.BoolOp and type(n.op) in (ast.And,ast.Or):
            for a in n.values:self.expr_check(a)
        elif type(n) is ast.Compare and all(type(o) in CMP for o in n.ops):
            for a in [n.left]+n.comparators:self.expr_check(a)
        elif type(n) is ast.Call and type(n.func) is ast.Name and n.func.id in FUNCS and len(n.args)==FUNCS[n.func.id] and not n.keywords:
            if n.func.id=="param":
                k=n.args[0]
                if type(k) is not ast.Constant or not isinstance(k.value,str) or not NAME.fullmatch(k.value):raise ValueError("param name must be literal")
                self.params.add(k.value);self.expr_check(n.args[1])
            else:
                for a in n.args:self.expr_check(a)
        elif type(n) is ast.IfExp:
            for x in (n.test,n.body,n.orelse):self.expr_check(x)
        else:raise ValueError("unsupported expression: "+type(n).__name__)
    def run(self,history,params):
        env={}
        def expr(n):
            if type(n) is ast.Constant:return number(n.value)
            if type(n) is ast.Name:
                if n.id not in env:raise ValueError("unknown variable "+n.id)
                return env[n.id]
            if type(n) is ast.BinOp:return number(BIN[type(n.op)](expr(n.left),expr(n.right)))
            if type(n) is ast.UnaryOp:
                v=expr(n.operand);return (not v) if type(n.op) is ast.Not else number(-v if type(n.op) is ast.USub else v)
            if type(n) is ast.BoolOp:return all(expr(x) for x in n.values) if type(n.op) is ast.And else any(expr(x) for x in n.values)
            if type(n) is ast.Compare:
                prev=expr(n.left)
                for op,x in zip(n.ops,n.comparators):
                    v=expr(x)
                    if not CMP[type(op)](prev,v):return False
                    prev=v
                return True
            if type(n) is ast.IfExp:return expr(n.body if expr(n.test) else n.orelse)
            fn=n.func.id
            if fn=="param":return params.get(n.args[0].value,expr(n.args[1]))
            args=[expr(x) for x in n.args]
            if fn in ("abs","min","max"):return number({"abs":abs,"min":min,"max":max}[fn](*args))
            w=args[0]
            if not float(w).is_integer() or not 0<=w<=252:raise ValueError("lookback must be integer 0..252")
            w=int(w)
            if fn=="price":return float(history[-1-w])
            if w<2:raise ValueError("indicator lookback at least 2")
            if fn=="sma":return float(np.mean(history[-w:]))
            if fn=="momentum":return float(history[-1]/history[-1-w]-1)
            return float(np.std(np.diff(np.log(history[-w-1:])),ddof=1)*np.sqrt(252))
        def block(body):
            for n in body:
                if type(n) is ast.Assign:env[n.targets[0].id]=expr(n.value)
                elif type(n) is ast.Return:return True,expr(n.value)
                else:
                    done,v=block(n.body if expr(n.test) else n.orelse)
                    if done:return done,v
            return False,None
        ok,v=block(self.body)
        if not ok or type(v) is bool or v not in (0,1):raise ValueError("signal must return 0 or 1 on every path")
        return int(v)
def spec(raw):
    if not isinstance(raw,dict) or set(raw)!={"title","source","ticker","params","cost_bps"}:raise ValueError("invalid strategy fields")
    title=raw["title"]
    if not isinstance(title,str) or not 1<=len(title.strip())<=100 or any(ord(c)<32 for c in title):raise ValueError("title")
    if raw["ticker"] not in TICKERS:raise ValueError("ticker not in pinned universe")
    program=Program(raw["source"]);ps=raw["params"]
    if not isinstance(ps,dict) or len(ps)>24 or not set(ps)<=program.params:raise ValueError("unknown/excess parameters")
    ps={k:number(v) for k,v in ps.items()};cost=number(raw["cost_bps"])
    if not 0<=cost<=100:raise ValueError("cost 0..100 bps")
    return dict(title=title.strip(),source=raw["source"],ticker=raw["ticker"],params=ps,cost_bps=cost),program
def price_file(state,ticker):
    if ticker=="SPY":return state/"raw/archive/underlying_prices.parquet",MANIFEST["files"]["underlying_prices.parquet"]
    name=ticker.lower()+"/underlying_prices.parquet"
    return state/"raw/cross_v14"/name,CROSS["files"][name]
def prices(state,ticker):
    p,pin=price_file(state,ticker)
    if p.is_symlink() or not blob_check(p,pin):raise ValueError("pinned historical price archive missing or changed")
    x=pd.read_parquet(p,columns=["date","symbol","close","adjusted_close"])
    x["date"]=pd.to_datetime(x.date,errors="raise");x["adjusted_close"]=pd.to_numeric(x.adjusted_close,errors="raise").astype(float);x=x.sort_values("date")
    basis="adjusted_close"
    if x.adjusted_close.isna().all() and ticker=="IWM":
        # Pinned IWM source has no adjusted values; use entire raw-close series,
        # never fill isolated holes or mix adjusted and unadjusted prices.
        x["adjusted_close"]=pd.to_numeric(x.close,errors="raise").astype(float);basis="raw_close_PRICE_RETURN_ONLY"
    if not x.symbol.eq(ticker).all() or x.date.duplicated().any() or not np.isfinite(x.adjusted_close).all() or not (x.adjusted_close>0).all():raise ValueError("invalid price archive")
    return x,pin,basis
def simulate(state,raw,phase):
    s,program=spec(raw)
    if phase not in PHASES:raise ValueError("explicit development or historical_test phase")
    x,pin,basis=prices(state,s["ticker"]);v=x.adjusted_close.to_numpy(float);dates=x.date.dt.strftime("%Y-%m-%d").tolist()
    lo,hi=PHASES[phase];idx=[i for i,d in enumerate(dates) if lo<=d<=hi]
    if len(idx)<2 or idx[0]<253:raise ValueError("insufficient historical coverage")
    equity=1.;position=0;turns=0;curve=[];daily=[];fills=[];cost=s["cost_bps"]/10000
    for i in idx:
        before=equity
        if i!=idx[0]:equity*=1+position*(v[i]/v[i-1]-1)
        # Signal evaluated through the PREVIOUS close only; execute at current close.
        desired=0 if i==idx[-1] else program.run(v[:i],s["params"])
        if desired!=position:
            equity*=1-cost;turns+=1
            fills.append({"decision":dates[i-1],"execution":dates[i],"position":desired,"equity":equity,"terminal_liquidation":i==idx[-1]})
        position=desired;daily.append(equity/before-1);curve.append({"date":dates[i],"equity":equity})
    arr=np.array([1.]+[a["equity"] for a in curve]);r=np.array(daily);std=r.std(ddof=1)
    return {"status":"HISTORICAL_RESEARCH_ONLY","strategy_id":digest(canonical(s)),"phase":phase,"ticker":s["ticker"],"start":dates[idx[0]],"end":dates[idx[-1]],"bars":len(idx),"metrics":{"total_return":float(equity-1),"benchmark_return":float(v[idx[-1]]/v[idx[0]]-1),"max_drawdown":float((arr/np.maximum.accumulate(arr)-1).min()),"sharpe":float(r.mean()/std*np.sqrt(252)) if std>0 else None,"position_changes":turns},"data":pin,"price_basis":basis,"cost_bps":s["cost_bps"],"scope":"Historical close simulation (price basis reported; raw close excludes dividends and may reflect corporate actions), previous-close decision, next-close execution; long/cash, modeled costs, no fills/quotes or independent prospective qualification. Prior research may have seen test period.","equity_curve":curve,"fills":fills}
def store(state,raw):
    s,_=spec(raw);b=canonical(s);sid=digest(b);root=state/"strategy-ide-v33"/"local";root.mkdir(parents=True,exist_ok=True);p=root/(sid+".json")
    with (root/".lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if p.exists():
            if p.read_bytes()!=b:raise ValueError("strategy revision mismatch")
        else:
            with tempfile.NamedTemporaryFile(dir=root,delete=False) as f:
                tmp=f.name;f.write(b)
            os.replace(tmp,p)
    return sid,s
def read_revision(p):
    if p.is_symlink() or p.stat().st_size>16000 or not HEX.fullmatch(p.stem):raise ValueError("invalid revision file")
    s,_=spec(json.loads(p.read_text()))
    if digest(canonical(s))!=p.stem:raise ValueError("strategy hash mismatch")
    return s
def list_revisions(state):
    out={}
    for sub in ("remote","local"):
        for p in sorted((state/"strategy-ide-v33"/sub).glob("*.json"))[:200]:
            try:out[p.stem]={"id":p.stem,"strategy":read_revision(p),"origin":sub}
            except (ValueError,OSError,SyntaxError):continue
    return list(out.values())

def record(state,r):
    b=canonical(r);rid=digest(b);root=state/"strategy-ide-v33"/"runs";root.mkdir(parents=True,exist_ok=True)
    p=root/(rid+".json")
    if p.exists():
        if p.read_bytes()!=b:raise ValueError("run evidence mismatch")
    else:
        with tempfile.NamedTemporaryFile(dir=root,delete=False) as f:
            tmp=f.name;f.write(b)
        os.replace(tmp,p)
    return {**r,"run_id":rid}
