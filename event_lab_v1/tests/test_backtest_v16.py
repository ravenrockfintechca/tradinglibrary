import unittest,tempfile
from pathlib import Path
from types import SimpleNamespace
import numpy as np
from macro_surprise_v16 import parse_num,bls_first
from backtest_v16 import bs,qlog,physical_var,attribution,summary,cashflow
class V16(unittest.TestCase):
    def test_exact_units(self):
        self.assertEqual(parse_num("143K","K"),143)
        self.assertEqual(parse_num("-0.1%","%"),-.1)
        self.assertIsNone(parse_num("<0.25%","%"))
        self.assertIsNone(parse_num("1.5M","K"))
    def test_bls_first(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"cpi.htm";p.write_text("<html>Consumer Price Index for All Urban Consumers (CPI-U) decreased 0.1 percent on a seasonally adjusted basis</html>")
            self.assertEqual(bls_first(p,"CPI"),-.1)
            p.write_text("<html>Total nonfarm payroll employment increased by 142,000 in August</html>")
            self.assertEqual(bls_first(p,"NFP"),142)
    def test_log_contract_flat_vol(self):
        q,q1=qlog(.04,1e-6,0.)
        self.assertAlmostEqual(q,.04,places=4)
        self.assertGreaterEqual(q,q1)
    def test_put_call_parity(self):
        self.assertAlmostEqual(bs(100,102,.1,.04,.2,"call")-bs(100,102,.1,.04,.2,"put"),100-102*np.exp(-.004))
    def test_physical_var(self):
        x=np.random.default_rng(16).normal(0,.012,1250);idx=list(range(0,1250,25))
        a=physical_var(x,idx,3,1);b=physical_var(x,idx,3,1)
        self.assertEqual(a,b);self.assertTrue(all(v>0 for v in a))
    def test_greeks_reconcile(self):
        a=SimpleNamespace(strike=100,type="call",bid=2.,ask=2.1,implied_volatility=.25)
        b=SimpleNamespace(strike=100,type="call",bid=2.5,ask=2.6,implied_volatility=.22)
        r=attribution([(a,b,1)],None,None,100,102,.02,.015,.04,.041)
        ks=["delta","gamma","vega","theta","rho","nonlinear_model_residual","market_model_residual","execution_drag"]
        self.assertAlmostEqual(sum(r[k] for k in ks),r["net_pnl"])
        self.assertAlmostEqual(r["net_pnl"],38.7)
        self.assertAlmostEqual(sum(r[k] for k in ("exact_spot","exact_iv","exact_time","exact_rate","market_model_residual","execution_drag")),r["net_pnl"])
        r=attribution([(a,b,-1)],None,None,100,102,.02,.015,.04,.041)
        self.assertAlmostEqual(sum(r[k] for k in ks),r["net_pnl"])
    def test_clusters(self):
        self.assertFalse(summary([{"event":"x","risk":100,"pnl":10}]*50)["qualifies"])
if __name__=="__main__":unittest.main()
