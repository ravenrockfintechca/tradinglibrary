"""Run on owner's Mac with existing venv. No installs, no downloads, no scheduler edits."""
import argparse,json,os,platform
from pathlib import Path
from cockpit_core import APP,REGISTRY,available,evaluate,verify,Params
from cockpit_copilot import models,ask_local,evidence
def main():
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,default=Path.home()/".ztrader-eventlab");p.add_argument("--model-url");p.add_argument("--model");p.add_argument("--confirm-local-model",action="store_true");a=p.parse_args()
    snapshot=APP/"snapshots/v24";sid="24/DEBIT/E1_H3"
    state=a.state if (a.state/f"backtest_v{REGISTRY[sid].version}/selections.csv").is_file() else snapshot
    result={"host":platform.system(),"local_data":str(state)==str(a.state),"state":str(state),"catalog_present":(a.state/"catalog.json").is_file(),"model":"NOT_TESTED","browser_render":"USER_CONFIRMATION_REQUIRED"}
    from cockpit_ui import Cockpit
    c=Cockpit(state);c.strategy.value=sid;c.run.click();assert c.last is not None
    r,_=evaluate(state,sid,Params());assert abs(c.last["metrics"]["net_pnl"]-r["metrics"]["net_pnl"])<1e-8
    c.check.click();c.ask.click();assert "SHA256" in c.answer.value
    assert "application/vnd.jupyter.widget-view+json" in c.panel._repr_mimebundle_()
    result.update(widget_callbacks="PASS",evidence=verify(state,sid)["status"],trades=r["metrics"]["n"],pnl=r["metrics"]["net_pnl"])
    if a.confirm_local_model:
        if not a.model_url or not a.model:raise ValueError("explicit --model-url and --model required")
        try:
            if a.model not in models(a.model_url):raise ValueError("requested model not listed")
            b=evidence(state,sid,Params(),"Summarize the historical net PnL and data limitations. Cite the exact source.")
            answer=ask_local(a.model_url,a.model,b)
            if not answer.strip():raise ValueError("empty model response")
            result["model"]="RESPONSE_RECEIVED_OWNER_ROUTING_NOT_VERIFIED";result["model_id"]=a.model;result["response_chars"]=len(answer)
        except Exception as e:result["model"]="BLOCKED";result["model_error"]=str(e)[:250]
    print(json.dumps(result,ensure_ascii=False))
if __name__=="__main__":main()
