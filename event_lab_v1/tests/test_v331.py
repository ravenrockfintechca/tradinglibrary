import hashlib,json,tempfile,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
import data_sync_v311 as sync
from data_gate_v331 import accepted,current_data,effective_gate
from macro_bridge_v29 import import_bundle
class VintageGate(unittest.TestCase):
    def setUp(self):
        self.ds=dict(status="VERIFIED",code_release="code",data_commit="data",fingerprint="fp",macro_verified=245,macro_required=245,archive_verified=33,archive_required=33,rows_reconciled=32,rows_required=32,macro_vault=sync.VAULT)
        self.g=dict(status="PASS",code_release="code",data_commit="data",fingerprint="fp",checked_rows=64,summary=0,failed=0)
    def test_old_pass_does_not_mask_block(self):
        self.assertTrue(accepted(self.ds,self.g,"code"))
        for d in ({**self.ds,"status":"BLOCKED","macro_verified":244},{**self.ds,"fingerprint":"other"},{**self.ds,"macro_verified":244},{**self.ds,"code_release":"other"},{**self.ds,"data_commit":"other"}):
            self.assertFalse(accepted(d,self.g,"code"))
            self.assertEqual(effective_gate(d,self.g,"code")["status"],"BLOCKED")
            self.assertEqual(effective_gate(d,self.g,"code")["previous_status"],"PASS")
    def test_current_fingerprint_fail_closed(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);(p/sync.VAULT).mkdir()
            with patch("data_sync_v311.fingerprint",return_value="else"):
                self.assertEqual(current_data(p,self.ds,"code")["status"],"BLOCKED")
            with patch("data_sync_v311.fingerprint",return_value="fp"):
                self.assertEqual(current_data(p,self.ds,"code")["status"],"VERIFIED")
    def test_live_update_and_supplement_do_not_change_frozen(self):
        with tempfile.TemporaryDirectory() as t:
            state=Path(t);a="raw/v13/rates.csv";b="raw/v13/ECB.xlsx"
            pins={a:("url",hashlib.sha256(b"frozen").hexdigest()),b:("url",hashlib.sha256(b"archive").hexdigest())}
            for n,content in [(a,b"frozen"),(b,b"new daily")]:
                p=state/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(content)
            with patch("data_sync_v311.macro_plan",return_value=pins),patch("data_sync_v311.required",return_value={}),patch("data_sync_v311.plan",return_value=[]),patch("macro_bridge_v29.macro_plan",return_value=pins):
                root=sync.seed_vault(state)
                self.assertEqual((root/a).read_bytes(),b"frozen");self.assertFalse((root/b).exists())
                self.assertNotEqual((state/a).stat().st_ino,(root/a).stat().st_ino)
                z=state/"test.zip"
                with zipfile.ZipFile(z,"w") as f:f.writestr(b,b"archive")
                import_bundle(root,z,repair=True)
                fp=sync.fingerprint(state)
                (state/a).write_bytes(b"changed")
                self.assertEqual(sync.fingerprint(state),fp)
                self.assertEqual((state/b).read_bytes(),b"new daily")
                (root/b).write_bytes(b"tamper")
                self.assertNotEqual(sync.fingerprint(state),fp)
    def test_supplement_only_no_legacy_fetch(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);c=dict(remote="https://github.com/ravenrockfintechca/ztraderresearch.git",branch="data/event-lab-v31-2026-12-31",commit="a"*40)
            rel="raw/v13/rates.csv";bad={"status":"BLOCKED","macro_problems":[{"path":rel,"status":"MISSING"}],"rows_reconciled":32};good={"status":"VERIFIED","macro_problems":[],"rows_reconciled":32}
            root=p/sync.VAULT;root.mkdir()
            with patch("data_sync_v311.seed_vault",return_value=root),patch("data_sync_v311.status_from",side_effect=[bad,good]),patch("data_sync_v311.import_bundle") as imp:
                r=sync.run(p,c,"code",fetch=lambda *a:self.fail("unneeded old bundle fetch"),supplement=lambda c,p:p/"supplement.zip")
                self.assertEqual(r["status"],"VERIFIED")
                self.assertEqual(r["recovery_macro_problems"],bad["macro_problems"])
                self.assertEqual(imp.call_args.args[0],root)
