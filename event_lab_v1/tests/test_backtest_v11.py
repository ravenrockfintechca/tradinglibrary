import tempfile
import unittest
from pathlib import Path
import numpy as np
import pandas as pd
from backtest_v11 import forward_prices, macro_backtest, option_backtest, option_chain, filing_rows, summarize, run

class BacktestTests(unittest.TestCase):
    def test_next_session_only(self):
        p=pd.Series([100,101,103],index=pd.to_datetime(["2024-01-05","2024-01-08","2024-01-09"]))
        ent,ex,a,b=forward_prices(p,"2024-01-05")
        self.assertEqual((str(ent.date()),str(ex.date()),a,b),("2024-01-08","2024-01-09",101,103))

    def test_macro_walk_forward(self):
        dates=pd.date_range("2020-01-01",periods=6,freq="14D")
        e=pd.DataFrame({"date":dates,"rate":[1,2,3,4,5,6],"reaction":[1,2.1,2.9,12,5,6]})
        idx=pd.bdate_range("2019-12-01","2020-05-01")
        p=pd.Series(np.arange(len(idx))+100,index=idx)
        rows=macro_backtest(e,p,min_train=3,threshold=2)
        self.assertTrue(rows)
        self.assertEqual(rows[0]["train_n"],3)
        self.assertGreater(rows[0]["entry"],rows[0]["event"])

    def test_straddle_debit_bid_and_same_contract(self):
        d=pd.bdate_range("2024-01-01",periods=8); expiry=d[-1]+pd.Timedelta(days=3)
        opts=pd.DataFrame([dict(date=t,expiry=expiry,strike=100,underlying_last=100,ts=t.tz_localize("UTC"),
                                  c_bid=1.9 if i!=4 else 3.9,c_ask=2 if i!=4 else 4,
                                  p_bid=1.9 if i!=4 else 3.9,p_ask=2 if i!=4 else 4)
                           for i,t in enumerate(d)])
        ev=pd.DataFrame({"date":[d[4],d[7]],"unscheduled":[0,0]})
        rows,meta=option_backtest(ev,opts,d,min_train=1)
        self.assertEqual(meta["completed_baselines"],2)
        self.assertEqual(len(rows),1)
        self.assertAlmostEqual(rows[0]["debit_usd"],401.3)
        self.assertAlmostEqual(rows[0]["pnl_usd"],-22.6)
        self.assertLess(rows[0]["signal"],rows[0]["entry"])

    def test_missing_exit_never_filled(self):
        d=pd.bdate_range("2024-01-01",periods=5)
        x=pd.DataFrame({"date":d[:2]})
        ev=pd.DataFrame({"date":[d[2]],"unscheduled":[0]})
        rows,meta=option_backtest(ev,x,d)
        self.assertEqual(rows,[])
        self.assertEqual(meta["completed_baselines"],0)

    def test_missing_inputs_gated(self):
        with tempfile.TemporaryDirectory() as d:
            report=run(d)
            self.assertTrue(all(x["status"]=="DATA_GATED" for x in report["strategies"].values()))
            self.assertIsNone(report["strategies"]["event_volatility"]["metrics"]["holdout"]["win_rate"])

    def test_no_future_filing(self):
        def fact(start,end,filed,val,accn):
            return dict(start=start,end=end,filed=filed,val=val,accn=accn,form="10-Q")
        vals=[fact("2022-01-01","2022-03-31","2022-05-01",100,"a"),
              fact("2022-04-01","2022-06-30","2022-08-01",100,"b"),
              fact("2023-01-01","2023-03-31","2023-05-01",110,"c"),
              fact("2023-04-01","2023-06-30","2023-08-01",120,"d"),
              fact("2022-04-01","2022-06-30","2024-01-01",200,"e")]
        facts={"facts":{"us-gaap":{"Revenues":{"units":{"USD":vals}}}}}
        r,tag=filing_rows(facts)
        self.assertEqual(len(r),1)
        self.assertAlmostEqual(r[0]["acceleration"],.1)
        self.assertEqual(str(r[0]["filed"].date()),"2023-08-01")

    def test_zero_trades_not_zero_return(self):
        self.assertIsNone(summarize([])["holdout"]["mean_net_return"])

if __name__=="__main__": unittest.main()
