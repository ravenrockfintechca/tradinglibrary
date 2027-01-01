import unittest
from unittest.mock import patch,AsyncMock
from broker_v32 import probe
class BrokerTests(unittest.TestCase):
    def test_forbid_live_or_external_port(self):
        for x in ("7496","gateway-live","http://remote:4002",None):
            with self.assertRaises(ValueError):probe(x)
    def test_status_from_handshake_not_socket(self):
        with patch("broker_v32.handshake",new=AsyncMock(return_value={"status":"CONNECTION_BLOCKED"})) as h:
            r=probe("gateway-paper")
            self.assertFalse(r["orders_enabled"]);self.assertEqual(r["status"],"CONNECTION_BLOCKED");h.assert_awaited_once_with(4002)

class DraftTests(unittest.TestCase):
    def test_verified_draft_only(self):
        import tempfile
        from pathlib import Path
        from dashboard_server import dispatch
        from cockpit_core import Params
        from dataclasses import asdict
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);sid="25/DEBIT/BASE_H3"
            payload={"strategy":sid,"params":asdict(Params())}
            r={"strategy":{"id":sid},"metrics":{"n":1}}
            with patch("dashboard_server.route",return_value=(r,None,{"status":"CHECKED"})):
                x=dispatch(p,p,"/api/strategy-draft",payload)
                self.assertEqual(x["status"],"SAVED_RESEARCH_DRAFT")
                self.assertTrue((p/"cockpit/presets"/x["id"]).is_file())
            with patch("dashboard_server.route",return_value=(r,None,{"status":"ARCHIVED_REPORT_MATCH"})):
                with self.assertRaises(ValueError):dispatch(p,p,"/api/strategy-draft",payload)
            with self.assertRaises(ValueError):dispatch(p,p,"/api/strategy-draft",{**payload,"code":"print(1)"})
