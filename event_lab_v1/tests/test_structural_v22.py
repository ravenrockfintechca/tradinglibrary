import unittest
from types import SimpleNamespace
import numpy as np
import pandas as pd
from structural_v22 import event_variance,empirical,robust,attributions,density_features
from qualify_v22 import holm,cell,alpha,block_p
class Structural(unittest.TestCase):
    def test_event_bracket(self):
        day=pd.Timestamp("2020-01-10");s=[{"expiry":pd.Timestamp(x)} for x in ("2020-01-09","2020-01-13","2020-01-17")]
        f={"ts":np.array([1,5,9]),"theta":np.array([.01,.035,.045])}
        self.assertAlmostEqual(event_variance(s,f,day,pd.DatetimeIndex([day])),.015)
        self.assertIsNone(event_variance(s,f,day,pd.DatetimeIndex([day,pd.Timestamp("2020-01-15")])))
    def test_empirical(self):
        idx=pd.bdate_range("2020-01-01",periods=35);spot=pd.Series(np.exp(np.arange(35)*.01),index=idx)
        e=empirical(spot,idx,idx[20],5)
        self.assertTrue(all(d+pd.Timedelta(days=5)<idx[20] for d,*_ in e))
        self.assertTrue(all(x[1]>0 for x in e))
    def test_holm(self):
        self.assertEqual(holm({"a":.01,"b":.02,"c":.5}),{"a":.03,"b":.04,"c":.5})
    def test_block_warmup(self):
        self.assertFalse(block_p([{"event":"2020-01-01","y":1}])["tested"])
    def test_cell(self):
        r={"structure":"CALENDAR","event_q_minus_p":.1,"q_minus_p_var":.1,"post_iv_premium":.03,"high_vol":.6}
        self.assertEqual(cell(r),(1,1))
        self.assertIsNone(alpha([],r))
    def test_robust(self):
        def r(cid,k,exp,bid,ask):return dict(contract_id=cid,strike=k,expiry=pd.Timestamp(exp),type="call",bid=bid,ask=ask,bid_size=1,ask_size=1)
        f=pd.DataFrame([r("l",100,"2020-02-01",2,2.2),r("s",100,"2020-01-15",1,1.1),r("lx",100.5,"2020-02-01",1.9,2),r("sx",100.5,"2020-01-15",.9,.95)])
        self.assertEqual(robust(f,[("l",1),("s",-1)],100,"CALENDAR"),[("lx",1),("sx",-1)])
    def test_greek_mixed_expiry(self):
        def r(cid,exp,bid,ask,iv):return dict(contract_id=cid,strike=100,expiry=pd.Timestamp(exp),type="call",bid=bid,ask=ask,implied_volatility=iv,bid_size=1,ask_size=1)
        a=pd.DataFrame([r("l","2020-02-01",2,2.2,.2),r("s","2020-01-15",1,1.1,.25)])
        b=pd.DataFrame([r("l","2020-02-01",2.5,2.6,.22),r("s","2020-01-15",1.1,1.2,.2)])
        z=attributions([("l",1),("s",-1)],a,b,100,101,pd.Timestamp("2020-01-02"),pd.Timestamp("2020-01-06"),.01,.01)
        self.assertAlmostEqual(z["net_pnl"],7.4)
        self.assertAlmostEqual(sum(z[k] for k in ("delta","gamma","vega","theta","rho","nonlinear_model_residual","market_model_residual","execution_drag")),z["net_pnl"])
