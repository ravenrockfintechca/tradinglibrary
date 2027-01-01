import hashlib, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import pandas as pd
from backtest_v12 import blob_check,normalize_contracts,replay,refresh_one,option_summary
from schedule_v12 import spec,LABEL

class V12Tests(unittest.TestCase):
    def test_pinned_blob(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"file";p.write_bytes(b"abc")
            s={"bytes":3,"git_blob_sha1":hashlib.sha1(b"blob 3\0abc").hexdigest()}
            self.assertTrue(blob_check(p,s));p.write_bytes(b"abd");self.assertFalse(blob_check(p,s))
    def test_no_adjusted_contract(self):
        d=pd.DataFrame([{"date":"2020-01-02","expiration":"2020-01-10","strike":100.0,"type":"call","symbol":"SPY","contract_id":"SPY200110C00100000"},{"date":"2020-01-02","expiration":"2020-01-10","strike":100.0,"type":"call","symbol":"SPY","contract_id":"SPY1200110C00100000"}])
        self.assertEqual(len(normalize_contracts(d)),1)
    def data(self):
        days=pd.bdate_range("2020-01-06",periods=9)
        expiry=pd.Timestamp("2020-01-17")
        rows=[]
        for day in days:
            for kind,i in [("call","c"),("put","p")]:
                rows.append(dict(date=day,expiry=expiry,strike=100.,type=kind,contract_id=i,bid=1.9,ask=2.,bid_size=1,ask_size=1))
        e=pd.DataFrame({"date":[days[2],days[6]],"unscheduled":[0,0]})
        return e,pd.DataFrame(rows),pd.Series(100.,index=days),days
    def test_negative_history_blocks_gate_and_real_cost(self):
        e,d,p,days=self.data()
        b,g,a=replay(e,d,p,min_train=1)
        self.assertEqual(len(b),2);self.assertEqual(len(g),0)
        self.assertAlmostEqual(b[0]["pnl_usd"],-22.6)
        self.assertEqual(b[0]["signal"],str(days[0].date()))
    def test_missing_exit_counted_not_hypothetically_filled(self):
        e,d,p,days=self.data(); d=d[d.date!=days[2]]
        b,g,a=replay(e,d,p,min_train=1)
        self.assertEqual(a[0]["status"],"UNRESOLVED_EXIT")
        self.assertEqual(len(b),1)
    def test_atomic_refresh_keeps_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"data.csv";p.write_text("good")
            def fake(url,staged,agent): staged.write_text("bad")
            def invalid(path): raise ValueError("invalid")
            with patch("backtest_v12.fetch",fake):
                with self.assertRaises(ValueError):refresh_one("x",p,invalid)
            self.assertEqual(p.read_text(),"good")
    def test_schedule_is_independent(self):
        d=spec("/usr/bin/python3","/tmp/backtest_v12.py","/tmp/ev")
        self.assertEqual(d["Label"],LABEL)
        self.assertTrue(d["RunAtLoad"]);self.assertIn("--probe-dolt",d["ProgramArguments"])
        self.assertNotEqual(d["Label"],"ai.ztrader.eventlab.sync")
    def test_zero_trade_not_zero_pnl(self):
        self.assertIsNone(option_summary([])["holdout"]["pnl_usd_one_straddle_sum"])

if __name__=="__main__":unittest.main()
