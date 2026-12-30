"""Native JupyterLab widgets; all callbacks call a small explicit research API."""
import html,json,os
from pathlib import Path
from datetime import date
import pandas as pd
import ipywidgets as W
from IPython.display import display,HTML
from cockpit_core import (REGISTRY,TICKERS,FAMILIES,Params,available,data_state,evaluate,verify,compare,save_preset,list_presets,load_preset,catalog_search,catalog_source,report_snapshot,launch_frozen)
from cockpit_copilot import evidence,explain,models,ask_local
def esc(x):return html.escape(str(x))
def table(x):
    return x.to_html(index=False,escape=True,border=0,classes="zel-table",float_format=lambda a:f"{a:,.4f}")
CSS="""<style>.zel-card{background:#111319;color:#f6f6f6;border:1px solid #37312a;border-radius:9px;padding:16px;margin:6px 0;font:14px system-ui}.zel-title{font-size:20px;color:#ffe09a;font-weight:500}.zel-sub{color:#b8b8b8;font-size:12px}.zel-kpi{display:inline-block;min-width:126px;margin:10px 18px 6px 0}.zel-num{font-size:25px;color:#ffe09a}.zel-table{width:100%;border-collapse:collapse;font-size:12px}.zel-table td,.zel-table th{padding:5px 8px;border-bottom:1px solid #8884;text-align:left}.zel-bar{height:10px;border-radius:4px;display:inline-block;vertical-align:middle}</style>"""
def _money(x):return f"USD {x:,.2f}"
def _pct(x):return "—" if x is None else f"{x*100:.2f}%"
def render(result,q):
    m=result["metrics"];pairs=[("净盈亏",_money(m["net_pnl"])),("累计权利金收益率",_pct(m["return_on_debit"])),("胜率",_pct(m["win_rate"])),("已结算 / 事件日",f"{m['n']} / {m['event_dates']}"),("未结算",m["unresolved"]),("ES10",_pct(m["es10"]))]
    v="".join(f'<div class="zel-kpi"><div class="zel-sub">{esc(k)}</div><div class="zel-num">{esc(x)}</div></div>' for k,x in pairs)
    chart=""
    if len(q):
        bars=q.assign(month=q.exit.str[:7]).groupby("month").adjusted_pnl.sum();scale=max(abs(bars).max(),1)
        chart="<h4>按退出月份净盈亏（USD）</h4>"+"".join(f'<div style="margin:4px 0"><span style="display:inline-block;width:75px">{esc(k)}</span><span class="zel-bar" style="width:{abs(x)/scale*65:.2f}%;background:{ "#51b985" if x>=0 else "#e16a6a"}"></span> {x:+,.2f}</div>' for k,x in bars.items())
    return CSS+f'<div class="zel-card"><div class="zel-title">{esc(result["strategy"]["title"])}</div><div class="zel-sub">Historical research · NO LIVE ORDERS · {esc(result["qualification"])}</div>{v}<p class="zel-sub">{esc(result["note"])}</p>{chart}</div>'
class Cockpit:
    def __init__(self,state=None,preferred=None):
        self.state=Path(state or os.environ.get("EVENTLAB_STATE",Path.home()/".ztrader-eventlab")).expanduser().resolve()
        self.jobs=None;self.last=None;self.catalog_entries=[]
        self.snapshot=self.state.is_relative_to(Path(__file__).resolve().parent/"snapshots")
        self.catalog_state=Path(os.environ.get("EVENTLAB_STATE",Path.home()/".ztrader-eventlab")).expanduser().resolve() if self.snapshot else self.state
        v25=available(self.state,REGISTRY["25/DEBIT/BASE_H3"])
        v24=available(self.state,REGISTRY["24/DEBIT/E1_H3"])
        v23=available(self.state,REGISTRY["23/DEBIT/DEPTH"])
        options=[(s.title+(" [data missing]" if not available(self.state,s) else ""),s.id) for s in REGISTRY.values()]
        default=preferred or ("24/DEBIT/E1_H3" if self.snapshot and self.state.name=="v24" else "23/DEBIT/DEPTH" if self.snapshot and self.state.name=="v23" else "25/DEBIT/BASE_H3" if v25 else "24/DEBIT/E1_H3" if v24 else "23/DEBIT/DEPTH" if v23 else "22/DEBIT/ROBUST")
        self.strategy=W.Dropdown(options=options,value=default,description="策略",layout=W.Layout(width="100%"))
        self.start=W.DatePicker(description="开始",value=date(2023,1,1));self.end=W.DatePicker(description="结束",value=date(2025,12,31))
        self.tickers=W.SelectMultiple(options=TICKERS,value=TICKERS,description="资产",rows=3)
        self.families=W.SelectMultiple(options=FAMILIES,value=FAMILIES,description="事件",rows=5)
        self.fee=W.FloatSlider(description="额外费用",min=0,max=5,step=.1,value=0,continuous_update=False,style={"description_width":"100px"})
        self.iv=W.FloatSlider(description="最低 IV 差 pp",min=0,max=10,step=.5,value=0,continuous_update=False,style={"description_width":"100px"})
        self.friction=W.FloatSlider(description="最大摩擦 %",min=1,max=100,step=1,value=100,continuous_update=False,style={"description_width":"100px"})
        self.run=W.Button(description="运行历史筛选",button_style="success",icon="play");self.check=W.Button(description="核查证据",icon="check")
        self.save=W.Button(description="保存研究预设",icon="save");self.presets=W.Dropdown(description="已保存",options=[]);self.load=W.Button(description="加载预设")
        self.result=W.HTML();self.detail=W.Output();self.notice=W.HTML();self.frozen=W.HTML();self.status=W.HTML()
        self.compare_ids=W.SelectMultiple(options=options,value=("25/DEBIT/BASE_H3","25/DEBIT/FAMILY_SURFACE") if v25 else ("24/DEBIT/E1_H3","24/DEBIT/STOPPING") if v24 else ("23/DEBIT/BASE","23/DEBIT/DEPTH") if v23 else ("22/DEBIT/BASE","22/DEBIT/ROBUST"),rows=7,layout=W.Layout(width="99%"))
        self.compare_btn=W.Button(description="同参数比较",button_style="info");self.compare_out=W.Output()
        self.query=W.Text(description="搜索",placeholder="Calendar, volatility, QSI-...",layout=W.Layout(width="100%"));self.search_btn=W.Button(description="读取最新本地索引")
        self.cat_out=W.Output();self.cat_choice=W.Dropdown(description="源码",options=[],layout=W.Layout(width="100%"));self.preview_btn=W.Button(description="只读源码预览")
        self.code=W.Textarea(layout=W.Layout(width="100%",height="250px"),disabled=True)
        self.ver=W.Dropdown(description="报告版本",options=[(f"V{v//10}.{v%10}",v) for v in range(12,26)],value=25 if v25 else 24 if v24 else 23 if v23 else 22)
        self.report_btn=W.Button(description="读取报告");self.report_out=W.Textarea(layout=W.Layout(width="100%",height="290px"),disabled=True)
        self.job=W.Dropdown(description="冻结回测",options=[("V2.0 离线",20),("V2.1 离线",21),("V2.2 重新统计",22),("V2.3 重新统计",23),("V2.4 冻结路径重新统计",24),("V2.5 冻结路径重新统计",25)],value=25 if v25 else 24 if v24 else 23 if v23 else 22)
        self.job_btn=W.Button(description="明确启动冻结回测",button_style="warning");self.poll=W.Button(description="刷新运行状态");self.job_out=W.Textarea(disabled=True,layout=W.Layout(width="100%",height="180px"))
        self.question=W.Textarea(description="研究问题",placeholder="例如：这个策略盈利主要来自哪里？证据是否完整？",layout=W.Layout(width="100%",height="85px"))
        self.ask=W.Button(description="本地证据核查",button_style="success")
        self.url=W.Text(description="本地接口",value=os.getenv("EVENTLAB_COPILOT_URL","http://127.0.0.1:11434/v1"),layout=W.Layout(width="100%"))
        self.model=W.Dropdown(description="自有模型",options=[],layout=W.Layout(width="100%"))
        self.probe=W.Button(description="查核自有模型");self.ask_ai=W.Button(description="调用已验证本地模型",disabled=True)
        self.answer=W.Textarea(disabled=True,layout=W.Layout(width="100%",height="330px"))
        self.probed_url=None
        for b,fn in [(self.run,self.on_run),(self.check,self.on_verify),(self.save,self.on_save),(self.load,self.on_load),(self.compare_btn,self.on_compare),(self.search_btn,self.on_search),(self.preview_btn,self.on_preview),(self.report_btn,self.on_report),(self.job_btn,self.on_job),(self.poll,self.on_poll),(self.ask,self.on_ask),(self.probe,self.on_probe),(self.ask_ai,self.on_ai)]:
            b.on_click(self._guard(fn))
        self.strategy.observe(self._strategy_changed,names="value")
        self.url.observe(self._invalidate_probe,names="value")
        for w in (self.start,self.end,self.tickers,self.families,self.fee,self.iv,self.friction):
            w.observe(self._mark_stale,names="value")
        self._preset_list()
        self.save.disabled=self.snapshot;self.load.disabled=self.snapshot;self.job_btn.disabled=self.snapshot
        self._strategy_changed()
        filters=W.VBox([self.strategy,W.HBox([self.start,self.end],layout=W.Layout(flex_flow="row wrap")),W.HBox([self.tickers,self.families]),self.fee,self.iv,self.friction,self.frozen,W.HBox([self.run,self.check,self.save],layout=W.Layout(flex_flow="row wrap")),W.HBox([self.presets,self.load]),self.notice,self.result,self.detail])
        tabs=W.Tab(children=[filters,W.VBox([self.compare_ids,self.compare_btn,self.compare_out]),W.VBox([self.query,self.search_btn,self.cat_out,self.cat_choice,self.preview_btn,self.code]),W.VBox([self.ver,self.report_btn,self.report_out,self.job,self.job_btn,self.poll,self.job_out]),W.VBox([self.question,self.ask,self.url,W.HBox([self.probe,self.ask_ai]),self.model,self.answer])])
        for i,name in enumerate(("策略交易台","对比研究","每日策略库","证据与回测","Copilot")):tabs.set_title(i,name)
        self.panel=W.VBox([W.HTML(value=CSS+'<div class="zel-card"><div class="zel-title">Z EVENT LAB · RESEARCH TERMINAL</div><div class="zel-sub">Local research workspace — Z-QCC frozen · historic data only</div></div>'),self.status,tabs])
        self.status.value=f"<small>Release: {esc(os.environ.get('EVENTLAB_RELEASE_SHA','manual checkout'))} ｜ {"只读历史快照" if self.snapshot else "状态目录"}：{esc(self.state)} ｜ {len(REGISTRY)} 个注册模式 ｜ 不自动联网、不执行订单</small>"
    def _guard(self,fn):
        def call(_):
            try:fn()
            except Exception as e:self.status.value=f"<b style='color:#d55'>操作未完成：</b> {esc(type(e).__name__+': '+str(e))}"
        return call
    def _mark_stale(self,*_):
        self.last=None;self.notice.value="<small>参数已更改，请重新运行历史筛选。</small>"
    def _strategy_changed(self,*_):
        s=REGISTRY[self.strategy.value];self.iv.disabled=s.version not in (18,19,20,21,22) or s.structure=="DEBIT" or "DEBIT" in s.mode
        self.friction.disabled=s.version!=22
        if self.iv.disabled:self.iv.value=0
        if self.friction.disabled:self.friction.value=100
        self.frozen.value=f"<small>冻结持有期：{s.hold or '按原策略'} 个交易日；到期/行权价来自现有报价重放。变更筛选不重训模型。</small>"
        self._mark_stale()
    def _invalidate_probe(self,*_):
        self.probed_url=None;self.ask_ai.disabled=True;self.model.options=[]
    def params(self):
        return Params(self.start.value.isoformat(),self.end.value.isoformat(),tuple(self.tickers.value),tuple(self.families.value),self.fee.value,self.iv.value,self.friction.value)
    def on_run(self):
        r,q=evaluate(self.state,self.strategy.value,self.params());self.last=r;self.result.value=render(r,q)
        self.notice.value=f"<small>已读取 {esc(r.get('data_root',''))} 。研究用途。</small>"
        with self.detail:
            self.detail.clear_output();cols=[k for k in ("event","ticker","family","entry","exit","contracts","risk","adjusted_pnl","unit_return") if k in q]
            display(HTML(table(q[cols].tail(50))))
    def on_verify(self):
        v=verify(self.state,self.strategy.value)
        with self.detail:self.detail.clear_output();display(HTML(table(pd.DataFrame(v["files"]))))
        self.notice.value=f"<small>证据状态：{esc(v['status'])}。未固定哈希不视为验证通过。</small>"
    def _preset_list(self):
        self.presets.options=[(p.name,p.name) for p in list_presets(self.state)]
    def on_save(self):
        if self.last is None:raise ValueError("请先运行本次参数")
        p=save_preset(self.state,self.last);self._preset_list();self.notice.value=f"<small>已保存 {esc(p.name)}</small>"
    def on_load(self):
        sid,p=load_preset(self.state,self.presets.value);self.strategy.value=sid;self.start.value=date.fromisoformat(p.start);self.end.value=date.fromisoformat(p.end);self.tickers.value=tuple(p.tickers);self.families.value=tuple(p.families);self.fee.value=p.extra_cost_per_leg_side;self.iv.value=p.min_iv_premium_pp;self.friction.value=p.max_signal_friction_pct;self.on_run()
    def on_compare(self):
        rows=compare(self.state,self.compare_ids.value,self.params())
        with self.compare_out:self.compare_out.clear_output();display(HTML(table(pd.DataFrame(rows))))
    def on_search(self):
        r=catalog_search(self.catalog_state,self.query.value);self.catalog_entries=r["entries"];self.cat_choice.options=[(str(z.get("catalog_id"))+" "+str(z.get("name") or z.get("title") or ""),i) for i,z in enumerate(self.catalog_entries)]
        with self.cat_out:
            self.cat_out.clear_output();display(HTML(f"<p>{esc(r['status'])} / {esc(r.get('asof_jst'))} — indexed {esc(r.get('count'))}</p>"+table(pd.DataFrame(self.catalog_entries))))
    def on_preview(self):
        x=catalog_source(self.catalog_state,self.catalog_entries[self.cat_choice.value]);self.code.value=x["reference"]+"\n\n"+x["content"]
    def on_report(self):
        self.report_out.value=json.dumps(report_snapshot(self.state,self.ver.value),ensure_ascii=False,indent=2)[:160000]
    def on_job(self):
        if self.jobs and self.jobs[0].poll() is None:raise ValueError("本面板已有任务正在运行")
        self.jobs=launch_frozen(self.state,self.job.value);self.on_poll()
    def on_poll(self):
        if not self.jobs:raise ValueError("尚未启动任务")
        p,l=self.jobs;self.job_out.value=f"PID {p.pid}; exit={p.poll()}\n"+l.read_text(errors="replace")[-16000:]
    def on_ask(self):
        b=evidence(self.state,self.strategy.value,self.params(),self.question.value);b["related_catalog"]=catalog_search(self.catalog_state,self.question.value,limit=6);self.answer.value=explain(b)
    def on_probe(self):
        self._invalidate_probe();m=models(self.url.value)
        if not m:raise ValueError("本地接口无可用模型")
        self.model.options=m;self.probed_url=self.url.value;self.ask_ai.disabled=False;self.answer.value="已核查本地模型列表。请选择自有模型；本面板无法证明服务端不会代理外部付费模型。"
    def on_ai(self):
        if self.probed_url!=self.url.value:raise ValueError("先核查模型")
        b=evidence(self.state,self.strategy.value,self.params(),self.question.value);b["related_catalog"]=catalog_search(self.catalog_state,self.question.value,limit=6)
        self.answer.value=explain(b)+"\n\n【本地模型回答，需核查】\n"+ask_local(self.url.value,self.model.value,b)

def show_cockpit(state=None,preferred=None):
    c=Cockpit(state,preferred);display(c.panel)
    if available(c.state,REGISTRY[c.strategy.value]):c._guard(c.on_run)(None)
    return c
