import unittest,tempfile,json
from pathlib import Path
from unittest.mock import patch,AsyncMock
import numpy as np
import pandas as pd
from strategy_ide_v33 import *
from strategy_git_v33 import sync,queue,hashlib_sha1,BRANCH,DIR
from dashboard_server import dispatch
from coding_copilot_v33 import challenge
from broker_v32 import paper_probe
def example(t="SPY",source=TEMPLATE):
    return dict(title="MA baseline",source=source,ticker=t,params={"fast":20,"slow":100} if source==TEMPLATE else {},cost_bps=5)
class IDETests(unittest.TestCase):
    def test_program_syntax(self):
        self.assertEqual(Program(TEMPLATE).run(np.arange(1.,301),{}),1)
        self.assertEqual(Program(TEMPLATE).run(np.arange(301.,1,-1),{}),0)
    def test_ast_denies_code_escape(self):
        bad=["import os\ndef signal():\n return 1","def signal():\n return __import__('os')","def signal():\n return (1).__class__","def signal():\n while True: pass","def signal():\n return [1][0]","def signal():\n return 2**10000","def signal():\n return price(9999)","def signal():\n return param('x',1) / 0"]
        for s in bad:
            with self.subTest(s=s):
                with self.assertRaises((ValueError,ArithmeticError,SyntaxError)):Program(s).run(np.arange(1.,301),{})
    def test_unrecognized_params(self):
        with self.assertRaises(ValueError):spec({**example(),"params":{"unapproved":1}})
    def test_next_close_and_terminal_exit(self):
        dates=pd.bdate_range("2015-01-01","2025-12-31");values=np.arange(1.,len(dates)+1)
        d=pd.DataFrame({"date":dates,"adjusted_close":values})
        with patch("strategy_ide_v33.prices",return_value=(d,{"git_blob_sha1":"x"},"adjusted_close")):
            r=simulate(Path("."),example(source="def signal():\n return 1\n"),"development")
            self.assertLess(r["fills"][0]["decision"],r["fills"][0]["execution"])
            self.assertTrue(r["fills"][-1]["terminal_liquidation"])
            self.assertAlmostEqual(1+r["metrics"]["total_return"],(1-.0005)**2*(1+r["metrics"]["benchmark_return"]))
            self.assertEqual(r["fills"][-1]["position"],0)
    def test_immutable_revision_and_run(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);sid,s=store(p,example())
            self.assertEqual(store(p,example())[0],sid)
            self.assertEqual(list_revisions(p)[0]["id"],sid)
            self.assertEqual(record(p,{"test":1})["run_id"],record(p,{"test":1})["run_id"])
            self.assertNotEqual(store(p,{**example(),"cost_bps":6})[0],sid)
    def test_github_outbox_readback(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);sid=queue(p,example());s,_=spec(example());head="a"*40;remote={}
            def fake(path,method="GET",body=None):
                if path=="repos/ravenrockfintechca/ztraderresearch":return {"private":True,"full_name":"ravenrockfintechca/ztraderresearch"}
                if "/git/ref/" in path:return {"ref":"refs/heads/"+BRANCH,"object":{"sha":head}}
                if method=="PUT":
                    self.assertEqual(body["branch"],BRANCH);remote[sid]=s;return {}
                if "/contents/"+DIR+"?" in path:return [{"name":k+".json","type":"file","path":DIR+"/"+k+".json","sha":hashlib_sha1(canonical(v))} for k,v in remote.items()]
                import base64
                return {"encoding":"base64","size":len(canonical(s)),"content":base64.b64encode(canonical(s)).decode()}
            with patch("strategy_git_v33.gh",side_effect=fake):
                r=sync(p);self.assertEqual(r["status"],"SYNCED");self.assertEqual(r["uploaded"],1);self.assertEqual(sync(p)["uploaded"],0)
            self.assertFalse((p/"strategy-ide-v33/outbox"/(sid+".json")).exists())
    def test_private_gate(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);sid=queue(p,example())
            with patch("strategy_git_v33.gh",return_value={"private":False}):self.assertEqual(sync(p)["status"],"BLOCKED")
            self.assertTrue((p/"strategy-ide-v33/outbox"/(sid+".json")).exists())
    def test_coding_challenge_mock_not_real(self):
        with patch("coding_copilot_v33.models",return_value=["qwen"]),patch("coding_copilot_v33._request",return_value={"choices":[{"message":{"content":"def signal():\n return 1 if momentum(20)>0 else 0"}}]}):
            self.assertEqual(challenge("http://127.0.0.1:11434/v1","qwen",True)["status"],"CODING_RESPONSE_PASS")
        with self.assertRaises(ValueError):challenge("https://example.com/v1","qwen",True)
    def test_paper_approval_and_match_no_account_output(self):
        with self.assertRaises(ValueError):paper_probe("tws-paper","DU12345",False)
        with patch("broker_v32.handshake",new=AsyncMock(return_value={"status":"PAPER_ACCOUNT_MATCH_READ_ONLY"})) as h:
            r=paper_probe("tws-paper","DU12345",True);h.assert_awaited_once_with(7497,"DU12345")
            self.assertNotIn("DU12345",json.dumps(r));self.assertFalse(r["orders_enabled"])
    def test_no_actual_archive_fallback(self):
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaises(ValueError):simulate(Path(t),example(),"development")
