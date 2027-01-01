import unittest,tempfile,json
from pathlib import Path
from cockpit_core import REGISTRY,Params
from historical_v27 import summary,PINS
from shadow_v27 import run
class V27(unittest.TestCase):
    def test_all_archives(self):
        ids=[s.id for s in REGISTRY.values() if s.version in PINS]
        self.assertEqual(len(ids),32)
        for sid in ids:
            r=summary(sid);self.assertEqual(r["verification"]["status"],"ARCHIVED_REPORT_MATCH");self.assertEqual(r["trades"],[])
        self.assertAlmostEqual(summary("22/DEBIT/ROBUST")["result"]["metrics"]["net_pnl"],2140.2)
    def test_no_params(self):
        with self.assertRaises(ValueError):summary("22/DEBIT/ROBUST",Params(extra_cost_per_leg_side=1))
    def test_no_feed(self):
        with tempfile.TemporaryDirectory() as d:
            r=run(Path(d));self.assertEqual(r["status"],"WAITING_FOR_FEED");self.assertEqual(r["forward"]["registered"],0);self.assertEqual(r["certified"],0)
    def test_bad_source(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); inbox=root/"shadow_v27/inbox";inbox.mkdir(parents=True)
            (inbox/"bad.json").write_text(json.dumps(dict(type="REGISTER",protocol_sha256="bad")))
            r=run(root);self.assertEqual(r["status"],"BLOCKED_INPUT");self.assertEqual(r["applied"],0)
    def test_full_lifecycle(self):
        from unittest.mock import patch
        from prospective_v26 import digest,protocol,time
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);i=root/"shadow_v27/inbox";i.mkdir(parents=True)
            eid="2027-01-08";event=eid+"T13:30:00+00:00";entry="2027-01-11T21:00:00+00:00";exit="2027-01-14T21:00:00+00:00"
            def emit(name,typ,**data):
                (i/(name+".json")).write_text(json.dumps(dict(type=typ,event_id=eid,protocol_sha256=digest(protocol()),**data)))
            def tick(t):
                with patch("shadow_v27.now",return_value=time(t)),patch("prospective_v26.now",return_value=time(t)):
                    return run(root)
            emit("reg","REGISTER",family="CPI",event_utc=event,entry_utc=entry,exit_utc=exit,source_status="OWNER_VALIDATED_CALENDAR")
            self.assertEqual(tick("2027-01-07T12:00:00+00:00")["applied"],1)
            for t in ("SPY","QQQ","IWM"):
                emit(t,"DECISION",ticker=t,decision="SHADOW" if t=="SPY" else "NO_ENTRY",contracts=["a","b"] if t=="SPY" else [],asof_utc=eid+"T21:00:00+00:00",source_status="OWNER_VALIDATED_FROZEN_SELECTOR")
            self.assertEqual(tick(eid+"T21:01:00+00:00")["applied"],3)
            def quote(when):
                return dict(asof_utc=when,captured_utc=when,legs=[dict(contract_id="a",bid=2,ask=2.1,bid_size=10,ask_size=10),dict(contract_id="b",bid=1,ask=1.1,bid_size=10,ask_size=10)])
            emit("entry","ENTRY",ticker="SPY",quote=quote(entry),source_status="OWNER_VALIDATED_QUOTE_CAPTURE")
            self.assertEqual(tick("2027-01-11T21:01:00+00:00")["applied"],1)
            emit("exit","SETTLEMENT",ticker="SPY",entry=quote(entry),exit=quote(exit),source_status="OWNER_VALIDATED_QUOTE_CAPTURE")
            r=tick("2027-01-14T21:01:00+00:00")
            self.assertEqual(r["applied"],1);self.assertEqual(r["forward"]["results"]["CALENDAR"]["closed_prefix"],1)
            self.assertEqual(tick("2027-01-14T21:02:00+00:00")["applied"],0)
