import json,unittest,tempfile
from pathlib import Path
from unittest.mock import patch
import pandas as pd
from cockpit_core import REGISTRY,Params,evaluate,verify,save_preset,load_preset,catalog_search,compare
from cockpit_copilot import _base,models,ask_local,evidence,explain
class CockpitTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        p=self.root/"backtest_v22";p.mkdir()
        pd.DataFrame([dict(mode="ROBUST",structure="DEBIT",ticker="SPY",family="FOMC",event="2024-01-03",entry="2024-01-04",exit="2024-01-09",risk=100,pnl=50,status="COMPLETED",signal_friction=.1),dict(mode="ROBUST",structure="DEBIT",ticker="QQQ",family="ECB",event="2024-01-04",entry="2024-01-05",exit="2024-01-10",risk=100,pnl=-100,status="UNRESOLVED_EXIT",signal_friction=.2)]).to_csv(p/"selections.csv",index=False)
        (p/"report.json").write_text("{}")
        (self.root/"catalog.json").write_text(json.dumps({"status":"SYNCED","count":1,"entries":[{"catalog_id":"QSI-001","name":"Calendar Spread","source_sha":"a"*40,"code_path":"strategy.py","executable":True}]}))
    def tearDown(self):self.tmp.cleanup()
    def test_registry(self):self.assertEqual(len(REGISTRY),44)
    def test_research_filter(self):
        r,d=evaluate(self.root,"22/DEBIT/ROBUST",Params(extra_cost_per_leg_side=1))
        self.assertEqual(r["metrics"]["net_pnl"],46);self.assertEqual(r["metrics"]["unresolved"],1);self.assertEqual(r["metrics"]["loss_of_debit_stress_pnl"],-58)
        self.assertEqual(r["qualification"],"RESEARCH_ONLY")
    def test_filter(self):
        r,_=evaluate(self.root,"22/DEBIT/ROBUST",Params(max_signal_friction_pct=15));self.assertEqual(r["metrics"]["unresolved"],0)
    def test_invalid(self):
        with self.assertRaises(ValueError):evaluate(self.root,"22/DEBIT/ROBUST",Params(start="2026-01-01"))
        with self.assertRaises(ValueError):evaluate(self.root,"22/DEBIT/ROBUST",Params(min_iv_premium_pp=1))
    def test_verify_mismatch(self):
        self.assertEqual(verify(self.root,"22/DEBIT/ROBUST")["status"],"REVIEW_REQUIRED")
    def test_preset(self):
        r,_=evaluate(self.root,"22/DEBIT/ROBUST");p=save_preset(self.root,r);sid,params=load_preset(self.root,p.name);self.assertEqual(sid,"22/DEBIT/ROBUST");self.assertEqual(params.start,"2023-01-01")
        with self.assertRaises(ValueError):load_preset(self.root,"../../a.json")
    def test_catalog(self):
        r=catalog_search(self.root,"calendar");self.assertEqual(len(r["entries"]),1);self.assertFalse(r["entries"][0]["executable"])
    def test_loopback(self):
        self.assertEqual(_base("http://127.0.0.1:11434/v1"),"http://127.0.0.1:11434/v1")
        for x in ("https://api.openai.com/v1","http://192.168.1.2:11434/v1","http://127.0.0.1:11434/v1?secret=x","http://localhost:11434/v1"):
            with self.assertRaises(ValueError):_base(x)
    def test_adapter(self):
        bundle=evidence(self.root,"22/DEBIT/ROBUST",Params(),"Calendar")
        self.assertIn("SHA256",explain(bundle))
        with patch("cockpit_copilot._request",side_effect=[{"data":[{"id":"qwen3"}]},{"choices":[{"message":{"content":"review only"}}]}]) as m:
            self.assertEqual(ask_local("http://127.0.0.1:11434/v1","qwen3",bundle),"review only");self.assertEqual(m.call_count,2)
        with self.assertRaises(ValueError):ask_local("http://127.0.0.1:11434/v1","qwen3:cloud",bundle)
    def test_compare(self):
        r=compare(self.root,["22/DEBIT/ROBUST","22/DEBIT/STRICT"],Params());self.assertEqual(r[0]["n"],1);self.assertEqual(r[1]["n"],0)
