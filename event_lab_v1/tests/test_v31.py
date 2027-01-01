import tempfile,unittest,datetime
from pathlib import Path
from fundamentals_v31 import connect,ingest,pit
from chains_v31 import aggregate,TRANSFER,ZERO
from row_bundle_v31 import required
from dashboard_server import dispatch
from model_probe_v31 import discover
def fact(end,start,filed,val,acc="0000000001-24-000001"):
    return dict(end=end,start=start,filed=filed,val=val,accn=acc,form="10-K")
class V31(unittest.TestCase):
    def test_pit_strict_date_and_revision(self):
        with tempfile.TemporaryDirectory() as d:
            db=connect(Path(d))
            a=fact("2023-12-31","2023-01-01","2024-03-01",120)
            b=fact("2022-12-31","2022-01-01","2023-03-01",100)
            c=fact("2023-12-31","2023-01-01","2025-03-01",200,"0000000001-25-000001")
            x={"cik":1,"facts":{"us-gaap":{"Revenues":{"units":{"USD":[a,b,c]}},"NetIncomeLoss":{"units":{"USD":[{**a,"val":12}]}},"NetCashProvidedByUsedInOperatingActivities":{"units":{"USD":[{**a,"val":20}]}},"Assets":{"units":{"USD":[{k:v for k,v in {**a,"val":100}.items() if k!="start"}]}}}}}
            ingest(db,x,1,"a"*64)
            self.assertIsNone(pit(db,1,"2024-03-01"))
            self.assertAlmostEqual(pit(db,1,"2024-03-02")["growth"],.2)
            self.assertEqual(pit(db,1,"2025-03-02")["evidence"]["revenue"]["value"],200)
            db.close()
    def test_chain_mint_burn_and_watch(self):
        contract="0x"+"a"*40;target="0x"+"b"*40;other="0x"+"c"*40
        def log(i,a,b,v):return dict(blockNumber="0x1",transactionHash="0x"+str(i)*64,logIndex="0x0",address=contract,topics=[TRANSFER,"0x"+"0"*24+a[2:],"0x"+"0"*24+b[2:]],data="0x"+format(v,"064x"))
        x=aggregate([log(1,ZERO,target,1000000),log(2,target,other,500000),log(3,target,target,100000)],contract,1,1,{target})
        self.assertEqual(x["counts"],dict(mint=1,transfer=1,burn=0,self=1));self.assertAlmostEqual(x["watchlist_net_units"][target],.5)
        with self.assertRaises(ValueError):aggregate([log(1,ZERO,target,1)]*2,contract,1,1,set())
    def test_row_required(self):
        self.assertGreater(len(required()),0)
        self.assertTrue(all(n.endswith(".csv") for n in required()))
    def test_no_remote_model(self):
        with self.assertRaises(ValueError):discover("http://example.com:1234/v1")
    def test_v31_empty(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);x=dispatch(p,p,"/api/v31",{})
            self.assertEqual(x["fundamentals"]["matched"],0)
