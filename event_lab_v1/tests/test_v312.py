import tempfile,unittest
from pathlib import Path
from unittest.mock import Mock
import data_sync_v311 as d
class RemoteProbe(unittest.TestCase):
    def test_fallback_cached_and_forced(self):
        with tempfile.TemporaryDirectory() as t:
            state=Path(t);c=dict(remote="git@github.com:owner/private.git",branch="data/event-lab-v31-2026-12-31",commit="1"*40)
            expected=(c["commit"]+"\trefs/heads/"+c["branch"]+"\n").encode()
            p=Mock(side_effect=[ValueError("SSH unavailable"),expected])
            c2,r=d.probe_remote(state,c,probe=p)
            self.assertEqual(r["status"],"PASS");self.assertEqual(c2["remote"],"https://github.com/owner/private.git")
            self.assertEqual(p.call_count,2)
            p.reset_mock();d.probe_remote(state,c2,probe=p);p.assert_not_called()
            p.side_effect=[b"2"*40+b"\trefs/heads/"+c["branch"].encode()+b"\n"]
            _,r=d.probe_remote(state,c2,force=True,probe=p);self.assertEqual(r["status"],"PIN_MISMATCH")
    def test_no_auth_does_not_modify_local_data(self):
        with tempfile.TemporaryDirectory() as t:
            state=Path(t);c=dict(remote="git@github.com:owner/private.git",branch="data/event-lab-v31-2026-12-31",commit="1"*40)
            d.atomic(state/d.STATUS,{"status":"VERIFIED"})
            p=Mock(side_effect=ValueError("blocked"));_,r=d.probe_remote(state,c,probe=p)
            self.assertEqual(r["status"],"AUTH_OR_NETWORK_BLOCKED");self.assertIn("VERIFIED",(state/d.STATUS).read_text())
