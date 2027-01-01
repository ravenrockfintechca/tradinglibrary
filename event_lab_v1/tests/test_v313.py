import unittest
from unittest.mock import patch
from audit_runtime_v313 import background_ok
from sync_notebooks import launchd_invocation,LABEL
class Unattended(unittest.TestCase):
    def test_terminal_not_background(self):
        with patch("sync_notebooks.sys.platform","darwin"),patch("sync_notebooks.os.getppid",return_value=99),patch.dict("sync_notebooks.os.environ",{"XPC_SERVICE_NAME":LABEL}):
            self.assertFalse(launchd_invocation())
    def test_exact_service_only(self):
        with patch("sync_notebooks.sys.platform","darwin"),patch("sync_notebooks.os.getppid",return_value=1),patch.dict("sync_notebooks.os.environ",{"XPC_SERVICE_NAME":LABEL}):
            self.assertTrue(launchd_invocation())
        with patch("sync_notebooks.sys.platform","darwin"),patch("sync_notebooks.os.getppid",return_value=1),patch.dict("sync_notebooks.os.environ",{"XPC_SERVICE_NAME":"other"}):
            self.assertFalse(launchd_invocation())
    def test_independent_fresh_auth_and_gate(self):
        import datetime as dt
        stamp=lambda t:dt.datetime.fromtimestamp(t,dt.timezone.utc).isoformat()
        b=dict(status="SYNCED",commit="code",invocation=dict(kind="LAUNCHD",label=LABEL,ppid=1,started_at=stamp(100),finished_at=stamp(120)),remote_auth=dict(status="PASS",commit="data",checked_at=stamp(110)),data_gate=dict(status="PASS",code_release="code",checked_rows=64,failed=0))
        j={"loaded":True,"last exit code":"0"}
        self.assertTrue(background_ok(b,"code","data",j,130))
        self.assertFalse(background_ok(b,"new","data",j,130))
        self.assertFalse(background_ok(b,"code","data",j,9000))
        self.assertFalse(background_ok(b,"code","data",{**j,"last exit code":"2"},130))
        b["remote_auth"]["checked_at"]=stamp(90)
        self.assertFalse(background_ok(b,"code","data",j,130))
