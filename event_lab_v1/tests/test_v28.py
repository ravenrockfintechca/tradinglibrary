import unittest,tempfile,json
from pathlib import Path
from dashboard_server import dispatch,overview
from collector_v28 import collect,publish
from integrity_v28 import macro_plan,output_pins
class V28Tests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
    def tearDown(self):self.tmp.cleanup()
    def test_bad_local_csv_does_not_shadow_snapshot(self):
        p=self.root/"backtest_v25";p.mkdir();(p/"selections.csv").write_text("bad\n1\n")
        a=dispatch(self.root,self.root,"/api/evaluate",{"strategy":"25/DEBIT/BASE_H3"})
        self.assertEqual(a["verification"]["status"],"CHECKED");self.assertAlmostEqual(a["result"]["metrics"]["net_pnl"],1858.2251995162624)
    def test_bad_local_legacy_falls_back(self):
        p=self.root/"backtest_v22";p.mkdir();(p/"selections.csv").write_text("bad\n1\n")
        a=dispatch(self.root,self.root,"/api/evaluate",{"strategy":"22/DEBIT/ROBUST"})
        self.assertEqual(a["verification"]["status"],"ARCHIVED_REPORT_MATCH");self.assertEqual(a["trades"],[])
    def test_no_provider(self):
        self.assertEqual(collect(self.root)["status"],"NO_APPROVED_PROVIDER");self.assertFalse((self.root/"prospective_v26/ledger.jsonl").exists())
    def test_conflict(self):
        p=self.root/"inbox"/"a.json";self.assertTrue(publish(p,{"a":1}));self.assertFalse(publish(p,{"a":1}))
        with self.assertRaises(ValueError):publish(p,{"a":2})
    def test_macro_manifest(self):
        self.assertEqual(len(macro_plan()),245);self.assertIn("SPY_trades.csv",output_pins(17))
    def test_collector_entry_receipt(self):
        from unittest.mock import patch
        from prospective_v26 import digest,protocol,time,append
        from shadow_v27 import run
        from collector_v28 import collect
        eid="2027-01-08";event=eid+"T13:30:00+00:00";entry="2027-01-11T21:00:00+00:00";exit="2027-01-14T21:00:00+00:00";p=self.root/"prospective_v26/ledger.jsonl"
        with patch("prospective_v26.now",return_value=time("2027-01-07T12:00:00+00:00")):
            append(p,dict(type="REGISTER",event_id=eid,family="CPI",event_utc=event,entry_utc=entry,exit_utc=exit,calendar_sha256="a"*64))
        with patch("prospective_v26.now",return_value=time(eid+"T21:01:00+00:00")):
            append(p,dict(type="DECISION",event_id=eid,ticker="SPY",decision="SHADOW",contracts=["a","b"],source_sha256="b"*64))
        root=self.root/"collector_v28";feed=root/"feed";feed.mkdir(parents=True)
        (root/"provider.json").write_text(json.dumps(dict(provider="TEST_FIXTURE",owner_confirmed=True,protocol_sha256=digest(protocol()))))
        def quote(dt):
            return dict(asof_utc=dt,captured_utc=dt,legs=[dict(contract_id="a",bid=2,ask=2.1,bid_size=10,ask_size=10),dict(contract_id="b",bid=1,ask=1.1,bid_size=10,ask_size=10)])
        for kind,dt in (("ENTRY",entry),("SETTLEMENT",exit)):
            (feed/f"{eid}-SPY-{kind}.json").write_text(json.dumps(dict(provider="TEST_FIXTURE",event_id=eid,ticker="SPY",stage=kind,quote=quote(dt))))
            t=time(dt)
            with patch("collector_v28.now",return_value=t),patch("shadow_v27.now",return_value=t),patch("prospective_v26.now",return_value=t):
                result=collect(self.root);self.assertEqual(result["emitted"],1);self.assertEqual(result["intake"]["applied"],1)
        self.assertTrue((self.root/"shadow_v27/entry_receipts"/f"{eid}-SPY.json").is_file())
