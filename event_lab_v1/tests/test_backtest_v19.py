import unittest
import numpy as np
import pandas as pd
from regime_v19 import hmm_fit,annual_model,BOCPD,dcc_corr,physical
from backtest_v19 import fit_ridge,predict,select_train,annual_decisions,FEATURE_SETS,MODES,metrics
class V19(unittest.TestCase):
    def test_hmm_probability(self):
        x=np.random.default_rng(19).normal(size=(210,5));f=hmm_fit(x,3)
        self.assertTrue(np.allclose(f["posterior"].sum(1),1))
        self.assertTrue(np.allclose(f["A"].sum(1),1));self.assertLessEqual(f["var"][0,0],f["var"][1,0])
    def test_filter_no_future(self):
        rng=np.random.default_rng(1);cols=["SPY","QQQ","IWM","DGS2","DGS10","SLOPE_2S10S","DTWEXBGS","XAUUSD"]
        train=pd.DataFrame(rng.normal(size=(220,8))*.01,columns=cols,index=pd.date_range("2022-01-01",periods=220))
        test=pd.DataFrame(rng.normal(size=(5,8))*.01,columns=cols,index=pd.date_range("2023-01-01",periods=5))
        a=annual_model(train,test.iloc[:2]);b=annual_model(train,test)
        for aa,bb in zip(a,b):
            for k in ("high_vol","change_recent","dcc_yield","dcc_gold"):self.assertAlmostEqual(aa[k],bb[k])
    def test_bocpd(self):
        b=BOCPD(limit=12)
        for x in [0.1]*20+[8.]*10:
            v=b.step(x);self.assertAlmostEqual(b.p.sum(),1);self.assertTrue(0<=v<=1);self.assertLessEqual(len(b.p),13)
        self.assertTrue(np.all(b.b>0))
    def test_dcc(self):
        q=np.array([[4.,1.],[1.,9.]])
        r=dcc_corr(q);self.assertAlmostEqual(r[0,1],1/6);self.assertTrue(np.allclose(np.diag(r),1))
    def test_physical(self):
        s={"p":np.array([.5,.5]),"A":np.eye(2),"daily":{"SPY":np.array([.0001,.0003])}}
        self.assertAlmostEqual(physical(s,"SPY",5),.001)
    def test_embargo(self):
        r=[{"exit":"2022-12-23"},{"exit":"2022-12-25"},{"exit":"2023-01-02"}]
        self.assertEqual(len(select_train(r,2023)),1)
    def test_ridge_and_minimum(self):
        r=[{"event":f"2022-01-{i//2+1:02}","pnl":float(i),"x":float(i)} for i in range(30)]
        self.assertIsNone(fit_ridge(r[:29],["x"]));f=fit_ridge(r,["x"])
        self.assertGreater(predict(f,{"x":20},["x"]),predict(f,{"x":1},["x"]))
    def test_adjustment(self):
        x=[{"event":"2024-01-01","pnl":5.,"risk":20.}]*30
        v=metrics(x);self.assertFalse(v["qualifies"]);self.assertIn("eight_variant_adjusted_ci",v)
        self.assertEqual(len(MODES),8)
if __name__=="__main__":unittest.main()
