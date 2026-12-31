import tempfile,unittest
from pathlib import Path
from multiasset_v30 import sec_index
from carry_v30 import scheduled,evaluate,H
from alpha_v30 import status
from dashboard_server import dispatch
from shadow_v27 import atomic
class V30(unittest.TestCase):
    def test_sec_date_formats(self):
        rows,bad=sec_index("CIK|Company Name|Form Type|Date Filed|File Name\n1|Example|8-K|20261230|edgar/data/1/0000000001-26-000001.txt\n2|Other|8-K|2026-12-30|edgar/data/2/0000000002-26-000001.txt",{1:["ABC"]})
        self.assertEqual(len(rows),1);self.assertEqual(rows[0]["filed"],"2026-12-30");self.assertEqual(bad,0)
    def test_funding_lag_cost_and_split(self):
        self.assertEqual(scheduled(8*H+9),8*H)
        with self.assertRaises(ValueError):scheduled(8*H+1001)
        rates=[dict(time=0,rate=.0002,mark=100),dict(time=8*H,rate=.0001,mark=100)]
        prices={H:100,9*H:100}
        x=evaluate(rates,prices,prices,0,0,10*H)
        self.assertEqual(len(x),1);self.assertEqual(x[0]["entry"],H);self.assertAlmostEqual(x[0]["net_pnl"],-.19)
        self.assertEqual(evaluate(rates,prices,prices,0,2*H,10*H),[])
    def test_qualification_and_paging(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);root=p/"multiasset_v30";root.mkdir()
            atomic(root/"universe.json",{"rows":[{"ticker":"ABC","name":"Example","exchange":"NYSE"}]})
            atomic(root/"equity_events.json",[])
            self.assertEqual(dispatch(p,p,"/api/equity-search",{"query":"abc"})["total"],1)
            self.assertEqual(dispatch(p,p,"/api/equity-search",{"query":"not present"})["total"],0)
            self.assertEqual(status(p)["certified_count"],0)
