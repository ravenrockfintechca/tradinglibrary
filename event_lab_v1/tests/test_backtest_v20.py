import unittest
import numpy as np
import pandas as pd
from adaptive_v20 import weights,loss_update,weighted_quantile,expected_shortfall,distribution,reject,dsr,sharpe,EXPERTS
from backtest_v20 import compete,STRUCTURES,REGIME,annual_models
class V20(unittest.TestCase):
    def test_weights(self):
        self.assertTrue(np.allclose(weights([0,0,0,0]),.25))
        w=weights([0,1,2,3]);self.assertAlmostEqual(w.sum(),1);self.assertGreater(w[0],w[-1])
    def test_bounded_loss(self):
        self.assertTrue(np.all(loss_update([100,-100,0,1],-100)<=4))
    def test_weighted_tail(self):
        x=np.array([-1.,0.,2.]);w=np.array([.05,.65,.30])
        self.assertEqual(weighted_quantile(x,w,.1),0.)
        self.assertAlmostEqual(expected_shortfall(x,w,.1),-.5)
    def test_distribution_warmup(self):
        h=[dict(event="2020-01-01",high_vol=.5,gate=True,residual=.2)]*100
        self.assertIsNone(distribution(h,{"high_vol":.5,"gate":True},.1))
    def test_gate_reasons(self):
        d={"effective_dates":20,"lcb":.1,"pwin":.6,"es10":-.5}
        self.assertEqual(reject(True,d),"PASS");self.assertEqual(reject(False,d),"STRUCTURE_GATE")
        self.assertEqual(reject(True,{**d,"lcb":0}),"NONPOSITIVE_LOWER_MEAN")
        self.assertEqual(reject(True,{**d,"es10":-.8}),"TAIL_RISK")
    def test_dsr(self):
        x=[.1,-.04,.13,.01,-.08,.14,.09,-.02,.07,.05]
        a=dsr(x,.2,6);b=dsr(x,.2,512)
        self.assertGreater(a["probability"],b["probability"])
        self.assertIsNone(dsr([0]*12,.1,6));self.assertAlmostEqual(a["monthly_score_sharpe"],sharpe(x))
    def fixture(self):
        rows=[]
        for name in STRUCTURES:
            for d in pd.date_range("2019-01-01",periods=16,freq="14D"):
                for t in ("SPY","QQQ"):
                    rows.append(self.row(name,t,d,d+pd.Timedelta(days=3),.05 if t=="SPY" else -.12))
            for date,exit,y in [("2020-01-10","2020-01-16",-.8),("2020-01-16","2020-01-20",.9),("2020-01-23","2020-01-27",.3)]:
                rows.append(self.row(name,"SPY",pd.Timestamp(date),pd.Timestamp(exit),y))
        return rows
    def row(self,name,t,d,exit,y):
        return dict(structure=name,ticker=t,event=str(d.date()),entry=str((d+pd.Timedelta(days=1)).date()),exit=str(exit.date()),family="FOMC",status="COMPLETED",risk=100.,pnl=y*100,y=y,gate=True,direction=1,shock_size=1.,is_ecb=0,premium=.03,short_iv=.2,vrp_edge=.02,high_vol=.5,change_recent=.1,dcc_yield=.1,dcc_usd=.1,dcc_gold=.1)
    def test_delay_and_future_invariance(self):
        a=self.fixture();p,_,_,_=compete(a)
        rows=[r for r in p if r["structure"]=="CALENDAR"]
        self.assertEqual(len(rows),3)
        # Exit on Jan16 cannot update the Jan16 signal.
        for k in EXPERTS:self.assertAlmostEqual(rows[0]["weight_"+k],rows[1]["weight_"+k])
        b=[{**r,"y":99.,"pnl":9900.} if r["event"]=="2020-01-23" else r for r in a]
        q,_,_,_=compete(b)
        for u,v in zip(p,q):
            self.assertAlmostEqual(u["online"],v["online"])
            for k in EXPERTS:self.assertAlmostEqual(u["weight_"+k],v["weight_"+k])
    def test_annual_embargo(self):
        a=self.fixture();a.append(self.row("CALENDAR","SPY",pd.Timestamp("2019-12-20"),pd.Timestamp("2019-12-27"),100.))
        _,f=annual_models(a)
        self.assertEqual(f["2020"]["CALENDAR"]["training_n"],32)
if __name__=="__main__":unittest.main()
