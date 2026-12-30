import unittest, tempfile,json
from pathlib import Path
from datetime import datetime,timezone
from types import SimpleNamespace
import numpy as np
import pandas as pd
from backtest_v15 import garch_fit,tail_fit,evt_sample,forecast,score,payoff,price,metrics
from daily_chain_v15 import collect,quota_window,days_to_check,NY
class V15(unittest.TestCase):
    def test_garch_stationarity(self):
        x=np.random.default_rng(8).normal(0,.01,1250);f=garch_fit(x)
        self.assertLess(f["alpha"]+f["beta"],1);self.assertGreater(f["next"],0)
    def test_evt_finite(self):
        z=np.random.default_rng(8).standard_t(5,1250);t=tail_fit(z);x=evt_sample(t,np.random.default_rng(8),10000)
        self.assertTrue(np.isfinite(x).all());self.assertLessEqual(abs(x).max(),10)
    def test_forecast_reproducible(self):
        x=np.random.default_rng(8).normal(0,.01,1250);p=list(range(0,1000,30))
        a,_=forecast(x,p,2,1,10);b,_=forecast(x,p,2,1,10)
        for k in a:np.testing.assert_array_equal(a[k],b[k])
    def test_crps(self):
        self.assertAlmostEqual(score(np.array([0.,2.]),1.)["crps"],.5)
    def test_spread_payoff(self):
        legs=[("a","call",100,1),("b","call",105,-1)]
        np.testing.assert_array_equal(payoff(legs,np.array([90,102,110])),[0,200,500])
    def test_bid_ask(self):
        chain=pd.DataFrame([{"contract_id":"a","bid":1.9,"ask":2.,"bid_size":2,"ask_size":2},{"contract_id":"b","bid":.9,"ask":1.,"bid_size":2,"ask_size":2}])
        legs=[("a","call",100,1),("b","call",105,-1)]
        self.assertAlmostEqual(price(legs,chain,True),111.3)
        self.assertAlmostEqual(price(legs,chain,False),88.7)
    def test_cluster_gate(self):
        r=[{"event":"x","pnl":20,"debit":100} for _ in range(30)]
        self.assertFalse(metrics(r)["qualifies"]);self.assertEqual(metrics(r)["event_clusters"],1)
    def test_no_token(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(collect(Path(d),None)["status"],"TOKEN_REQUIRED")
    def test_confirmation(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(collect(Path(d),"test")["status"],"FREE_PLAN_CONFIRMATION_REQUIRED")
    def test_mock_capture_and_quota(self):
        now=datetime(2026,12,30,3,tzinfo=timezone.utc);day=days_to_check(now)[0];calls=[]
        class Resp:
            headers={"X-Api-Ratelimit-Remaining":"99","X-Api-Ratelimit-Limit":"100","X-Api-Ratelimit-Consumed":"1"}
            def __init__(self,ticker):
                self.j={"s":"ok","optionSymbol":[ticker+"270104C00600000"],"strike":[600],"side":["call"],"expiration":[1],"bid":[1.],"ask":[1.1],"bidSize":[1],"askSize":[1],"iv":[.2],"updated":[datetime(day.year,day.month,day.day,16,tzinfo=NY).timestamp()],"underlyingPrice":[600.]}
            def __enter__(self):return self
            def __exit__(self,*a):pass
            def read(self,n):return json.dumps(self.j).encode()
        def opener(req,timeout):
            ticker=req.full_url.split("/")[-2];calls.append(ticker);return Resp(ticker)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/"marketdata_free_confirmed").touch()
            a=collect(root,"dummy",now,opener);self.assertEqual(a["status"],"LATEST_CANDIDATES_COMPLETE")
            collect(root,"dummy",now,opener);self.assertEqual(len(calls),3)
if __name__=="__main__":unittest.main()
