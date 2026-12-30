"""Explicit owner-side model acceptance. No external fallback; no claims about server routing."""
import argparse,json,re
from pathlib import Path
from cockpit_core import APP,Params,evaluate,verify
from cockpit_copilot import models,_base,_request
def check_answer(answer,expected):
    try:
        s=answer.strip()
        if s.startswith("```"):s=re.sub(r"^```(?:json)?\s*|\s*```$","",s)
        a=json.loads(s)
        return type(a.get("trades")) is int and a["trades"]==expected["trades"] and abs(float(a["pnl"])-expected["pnl"])<=.01 and a["sha256"]==expected["sha256"] and a["qualification"]=="RESEARCH_ONLY"
    except (TypeError,ValueError,KeyError,AttributeError):return False
def main():
    p=argparse.ArgumentParser();p.add_argument("--model-url",default="http://127.0.0.1:11434/v1");p.add_argument("--model");p.add_argument("--confirm-local-model",action="store_true");a=p.parse_args()
    try:
        ids=models(a.model_url)
        if not a.confirm_local_model or not a.model:
            print(json.dumps(dict(status="DISCOVERY_ONLY",models=ids)));return
        if a.model not in ids or "cloud" in a.model.lower():raise ValueError("model not confirmed as local candidate")
        state=APP/"snapshots/v24";sid="24/DEBIT/E1_H3";r,_=evaluate(state,sid,Params())
        if verify(state,sid)["status"]!="CHECKED":raise ValueError("evidence hash mismatch")
        expect=dict(trades=r["metrics"]["n"],pnl=round(r["metrics"]["net_pnl"],2),sha256=r["sources"][0]["sha256"],qualification="RESEARCH_ONLY")
        q=dict(model=a.model,stream=False,temperature=0,max_tokens=2048,messages=[dict(role="system",content="Return only a JSON object with trades, pnl, sha256, qualification extracted from the provided record. Do not invent data."),dict(role="user",content=json.dumps(expect))])
        resp=_request(_base(a.model_url)+"/chat/completions",q);ans=resp["choices"][0]["message"]["content"] or ""
        ok=check_answer(ans,expect)
        print(json.dumps(dict(status="EVIDENCE_RESPONSE_PASS" if ok else "EVIDENCE_RESPONSE_FAIL",model=a.model,expected=expect,routing="OWNER_VERIFICATION_REQUIRED",response_chars=len(ans))))
        if not ok:raise SystemExit(2)
    except Exception as e:
        print(json.dumps(dict(status="BLOCKED",error=f"{type(e).__name__}: {str(e)[:200]}")));raise SystemExit(1)
if __name__=="__main__":main()
