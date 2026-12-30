import unittest, tempfile
from pathlib import Path
import numpy as np
import pandas as pd
from backtest_v13 import convex_cdf,event_variance,prior_rate,bls_dates,macro_proxy,ecb_events
from schedule_v13 import spec,LABEL
class V13(unittest.TestCase):
    def test_convex(self):
        k=np.arange(90.,111.,2); price=np.maximum(100-k,0)+1
        fit=convex_cdf(k,price,price,1.)
        self.assertIsNotNone(fit);self.assertAlmostEqual(fit["interior_mass"],1.)
    def test_invalid_quotes(self):
        k=np.arange(90.,111.,2); price=np.arange(len(k),dtype=float)
        self.assertIsNone(convex_cdf(k,price,price,1.))
    def test_event_residual(self):
        a,b,c=({"T":t,"w":np.array([w,w,w])} for t,w in [(0.01,.001),(.02,.004),(.03,.005)])
        self.assertAlmostEqual(event_variance(a,b,c)[0],.002)
        c["w"][0]=0
        self.assertIsNone(event_variance(a,b,c))
    def test_prior_rate(self):
        d=pd.Timestamp("2025-02-02"); s=pd.Series([.04,.08],index=[d-pd.Timedelta(days=1),d])
        self.assertEqual(prior_rate(s,d),.04)
    def test_bls(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"nfp.html";p.write_text("empsit_01032025.htm empsit_01032025.htm")
            self.assertEqual(len(bls_dates(p,"NFP")),1)
    def test_ecb_day_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"ecb.xlsx";pd.DataFrame({"date":["11/09/2025","30/10/2025"]}).to_excel(p,sheet_name="Monetary Event Window",index=False)
            self.assertEqual(ecb_events(p).date.iloc[0],pd.Timestamp("2025-09-11"))
    def test_macro_entry(self):
        d=pd.bdate_range("2020-01-01",periods=70);prices=pd.Series(100*np.exp(np.cumsum(np.r_[np.tile([.001,-.001],30),.1,np.zeros(9)])),index=d)
        cal=pd.DataFrame({"date":d[:61],"family":"CPI"})
        r=macro_proxy(cal,prices)
        self.assertEqual(r[-1]["entry"],str(d[61].date()))
    def test_schedule(self):
        d=spec("/tmp/.venv312/bin/python","/tmp/backtest_v13.py","/tmp/state")
        self.assertEqual(d["Label"],LABEL);self.assertEqual(d["ProgramArguments"][0],"/tmp/.venv312/bin/python")
        self.assertNotEqual(LABEL,"ai.ztrader.eventlab.sync")
if __name__=="__main__":unittest.main()
