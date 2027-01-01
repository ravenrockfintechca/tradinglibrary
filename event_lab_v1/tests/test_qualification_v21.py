import unittest,tempfile,json
from pathlib import Path
import numpy as np
from qualification_v21 import posterior,gate,pbo,mintrl,sequential,date_means
from shadow_ledger_v21 import make,verify,replay,append_forward,ZERO,canonical
class Qualification(unittest.TestCase):
    def rows(self):
        return [dict(event=f"2020-01-{i+1:02}",y=.2,cohort="a",family="x",ticker=t,high_vol=.8) for i in range(25) for t in ("SPY","QQQ")]
    def test_event_clustering(self):
        r=self.rows();self.assertEqual(len(date_means(r)),25);self.assertEqual(len(date_means(r+r)),25)
    def test_shrinkage(self):
        r=self.rows();d=posterior(r,r[0],False);self.assertTrue(0<d["mean"]<.2);self.assertEqual(d["local_dates"],25)
    def test_warmup(self):self.assertIsNone(posterior(self.rows()[:5],self.rows()[0]))
    def test_gate(self):
        self.assertFalse(gate({"family_dates":19,"local_dates":10,"lcb":.1,"family_es10":0}))
        self.assertTrue(gate({"family_dates":20,"local_dates":10,"lcb":.1,"family_es10":0}))
    def test_pbo(self):
        a=np.arange(36);d=pbo({"a":a,"b":-a,"duplicate":a,"zero":a*0},6)
        self.assertEqual(d["splits"],20);self.assertEqual(d["pbo"],0);self.assertEqual(d["duplicate_modes"],["duplicate"])
    def test_mintrl(self):
        self.assertIsNone(mintrl([-1,-2,0,1]));self.assertGreater(mintrl([1,0,.5,-.1]),1)
    def test_eprocess(self):
        self.assertEqual(sequential([0]*10,120)["final_e"],1);self.assertIsNotNone(sequential([1]*100,120)["first_cross"])
    def test_ledger(self):
        p={"type":"HISTORY_SIGNAL","id":"a"};q={"type":"HISTORY_SETTLEMENT","id":"a","pnl":1}
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/"a";r=replay(f,[p,q]);self.assertEqual(r["settled"],1)
            lines=f.read_text().splitlines();lines[1]=lines[1].replace('"pnl":1','"pnl":2')
            with self.assertRaises(ValueError):verify(lines,"HISTORY")
            with self.assertRaises(ValueError):verify([canonical(make(ZERO,q))],"HISTORY")
    def test_forward_backdate(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):append_forward(Path(d)/"f",{"type":"FORWARD_SIGNAL","id":"a","model_sha256":"a"*64,"source_sha256":"b"*64,"planned_entry_utc":"2000-01-01T00:00:00+00:00","planned_exit_utc":"2000-01-02T00:00:00+00:00","contracts":"x"})
