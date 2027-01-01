import unittest,tempfile,datetime as dt,json,threading,time,subprocess,sys,urllib.request,re
from pathlib import Path
from unittest.mock import patch
from dashboard_server import dispatch,overview
from prospective_v26 import append,status,protocol,digest,replay
class DashboardTests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
    def tearDown(self):self.tmp.cleanup()
    def test_all_strategies(self):
        d=overview(self.root,self.root);self.assertEqual(len(d["strategies"]),64);self.assertEqual(sum(x["available"] for x in d["strategies"]),32)
        self.assertEqual(d["forward"]["status"],"NO_PROSPECTIVE_DATA")
    def test_real_snapshots(self):
        a=dispatch(self.root,self.root,"/api/evaluate",{"strategy":"25/DEBIT/BASE_H3"})
        self.assertAlmostEqual(a["result"]["metrics"]["net_pnl"],1858.2251995162624);self.assertEqual(a["verification"]["status"],"CHECKED")
        b=dispatch(self.root,self.root,"/api/evaluate",{"strategy":"24/CALENDAR/RISK_EXIT","params":{"extra_cost_per_leg_side":1}})
        self.assertAlmostEqual(b["result"]["metrics"]["net_pnl"],901.12,places=2)
        c=dispatch(self.root,self.root,"/api/evaluate",{"strategy":"25/DEBIT/STRICT_GATE"})
        self.assertEqual(c["result"]["metrics"]["n"],0);self.assertEqual(c["curve"],[])
    def test_model_guard(self):
        with self.assertRaises(ValueError):dispatch(self.root,self.root,"/api/copilot",{"strategy":"25/DEBIT/BASE_H3","use_model":True})
        a=dispatch(self.root,self.root,"/api/copilot",{"strategy":"25/DEBIT/BASE_H3"})
        self.assertIn("SHA256",a["evidence"])
    def test_sync_status(self):
        (self.root/"status.json").write_text(json.dumps({"status":"SYNCED","commit":"abc","at":"2026-12-31","error":"credential never returns"}))
        x=overview(self.root,self.root);self.assertTrue(x["restart_required"]);self.assertNotIn("error",x["sync"])
class ProspectiveTests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/"ledger.jsonl"
    def tearDown(self):self.tmp.cleanup()
    def write(self,p,t):
        with patch("prospective_v26.now",return_value=dt.datetime.fromisoformat(t)):append(self.path,p)
    def register(self):
        self.write(dict(type="REGISTER",event_id="2027-01-05",family="CPI",event_utc="2027-01-05T13:30:00+00:00",entry_utc="2027-01-06T21:00:00+00:00",exit_utc="2027-01-11T21:00:00+00:00",calendar_sha256="a"*64),"2027-01-02T00:00:00+00:00")
    def test_forward_order_and_closed(self):
        self.register()
        for ticker in ("SPY","QQQ","IWM"):self.write(dict(type="DECISION",event_id="2027-01-05",ticker=ticker,decision="NO_ENTRY",contracts=[],source_sha256="b"*64),"2027-01-05T15:00:00+00:00")
        self.assertEqual(status(self.path)["results"]["CALENDAR"]["closed_prefix"],1)
        self.assertEqual(status(self.path)["results"]["CALENDAR"]["certification"],"NOT_CERTIFIED")
    def test_tamper(self):
        self.register();self.path.write_text(self.path.read_text().replace("CPI","NFP"))
        with self.assertRaises(ValueError):status(self.path)
    def test_late_decision(self):
        self.register()
        with self.assertRaises(ValueError):self.write(dict(type="DECISION",event_id="2027-01-05",ticker="SPY",decision="NO_ENTRY",contracts=[],source_sha256="b"*64),"2027-01-07T00:00:00+00:00")
    def test_empty(self):
        self.assertEqual(status(self.path)["registered"],0)
