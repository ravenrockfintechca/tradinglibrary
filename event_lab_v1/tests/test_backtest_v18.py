import unittest
import numpy as np
import pandas as pd
from backtest_v18 import classify,response,choose,split,report_options,load_macro
class V18(unittest.TestCase):
    def test_shock_sign(self):
        self.assertEqual(classify(4,1),"INFORMATION_PROXY")
        self.assertEqual(classify(-4,-1),"INFORMATION_PROXY")
        self.assertEqual(classify(4,-1),"POLICY_PROXY")
        self.assertEqual(classify(-4,1),"POLICY_PROXY")
        self.assertIsNone(classify(.9,1));self.assertIsNone(classify(4,0))
    def test_return_units(self):
        d=pd.date_range("2024-01-01",periods=3)
        s=pd.Series([3.,3.01,3.05],index=d)
        self.assertAlmostEqual(response(s,*d,"DGS2"),4.)
        self.assertAlmostEqual(response(s,*d,"XAUUSD"),100*np.log(3.05/3.01))
    def test_missing_and_source_boundary(self):
        d=pd.date_range("2024-12-30",periods=3);s=pd.Series([100,101,102],index=d)
        self.assertIsNone(response(s,*d,"XAUUSD"))
        self.assertIsNone(response(s.iloc[:2],*d,"DTWEXBGS"))
    def test_split_exit(self):
        rows=[{"event":"2022-12-29","exit":"2023-01-03"},{"event":"2022-12-01","exit":"2022-12-05"}]
        self.assertEqual(len(split(rows,"2020-01-01","2022-12-31")),1)
    def test_CAL_and_DIAG_fixed(self):
        d=pd.Timestamp("2024-01-01")
        ss=[]
        for no,n in enumerate((10,25,40)):
            x=pd.DataFrame({"contract_id":[f"{n}_{k}" for k in (99,100,101)]},index=[99.,100.,101.])
            ss.append({"expiry":d+pd.Timedelta(days=n),"F":100.,"T":n/365,"c":x,"p":x})
        f={"theta":np.array([.25**2*10/365,.20**2*25/365,.20**2*40/365]),"eta":.1,"rho":0}
        a,err=choose(ss,f,d,d+pd.Timedelta(days=4),100,"call","CALENDAR")
        self.assertIsNone(err);self.assertEqual(a["legs"],[("25_100",1),("10_100",-1)]);self.assertTrue(a["gate"])
        b,err=choose(ss,f,d,d+pd.Timedelta(days=4),100,"call","DIAGONAL")
        self.assertEqual(b["legs"],[("25_100",1),("10_101",-1)])
        self.assertEqual(choose(ss,f,d,d+pd.Timedelta(days=10),100,"call","CALENDAR")[1],"NO_EXPIRY")
    def test_nested_gating(self):
        r=[{"event":"2024-01-01","variant":"CALENDAR","gate":False,"pnl":25,"risk":50},{"event":"2024-01-02","variant":"CALENDAR","gate":True,"pnl":-10,"risk":100}]
        a=report_options(r,[])
        self.assertEqual(a["CALENDAR_BASE"]["quote"]["n"],2)
        self.assertEqual(a["CALENDAR_SSVI_GATE"]["quote"]["sum"],-10)
if __name__=="__main__":unittest.main()
