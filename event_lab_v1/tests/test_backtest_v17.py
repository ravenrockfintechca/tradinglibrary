import unittest
import pandas as pd
from backtest_v17 import plan,term_pair,stats,eligible_macro,block_id
class V17(unittest.TestCase):
    def setUp(self):
        self.day=pd.Timestamp("2024-01-10")
        self.exp=self.day+pd.Timedelta(days=7)
        self.chain=pd.DataFrame([dict(expiry=self.exp,type=s,strike=k,contract_id=f"{s}{k}",bid=2,ask=2.1,bid_size=2,ask_size=2,implied_volatility=.25) for s in ("put","call") for k in (99.,100.,101.)])
    def test_fixed_wings(self):
        for side,wing in [("put",99.),("call",101.)]:
            p,r=plan(self.chain,self.day,self.day+pd.Timedelta(days=2),100,side,14)
            self.assertIsNone(r);self.assertEqual(p[0],[(side+"100.0",1),(side+str(wing),-1)])
            self.assertEqual(p[1],100)
    def test_expiry_strict(self):
        self.assertEqual(plan(self.chain,self.day,self.exp,100,"call",14)[1],"NO_EXPIRY")
    def test_iv_matched(self):
        post=self.chain.copy();post["implied_volatility"]=.20
        post.loc[post.strike==101,"implied_volatility"]=.8
        r=term_pair(self.chain,post,self.day-pd.Timedelta(days=1),self.day,100,3,7)
        self.assertAlmostEqual(r["iv_change"],-.05)
        self.assertEqual(r["strike"],100)
    def test_no_restrike(self):
        self.assertIsNone(term_pair(self.chain,self.chain[self.chain.strike!=100],self.day-pd.Timedelta(days=1),self.day,100,3,7))
    def test_cluster_gate(self):
        x=[dict(event="2024-01-01",pnl=100,risk=100)]*100
        self.assertFalse(stats(x)["qualifies"])
        self.assertEqual(stats(x)["event_dates"],1)
        self.assertEqual(block_id("2024-02-29"),block_id("2024-01-03"))
    def test_macro_gate(self):
        days=pd.date_range(self.day,periods=3)
        m=pd.DataFrame(dict(date=days,family=["CPI"]*3,z=[1.,2.,3.],actual_check=["BLS_ACTUAL_MATCH","BLS_ACTUAL_MATCH","SNAPSHOT_DATE_MATCH_ONLY"]))
        cal=pd.DataFrame(dict(date=[*days,days[1]],family=["CPI","CPI","CPI","FOMC"]))
        self.assertEqual(len(eligible_macro(m,cal)),1)
if __name__=="__main__":unittest.main()
