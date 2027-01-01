import unittest
from qualify_v25 import *
from accept_copilot_v25 import check_answer
class SurfaceTests(unittest.TestCase):
    def test_date_cluster(self):
        self.assertEqual(clusters([("a",1),("a",3),("b",0)]).tolist(),[2,0])
    def test_bootstrap_deterministic(self):
        x=np.array([1.,2.,3.]);self.assertEqual(ci(x),ci(x))
    def test_sparse(self):
        f=fit_surface([],"CPI");self.assertEqual(f["chosen"],[1,3]);self.assertFalse(f["strict"])
    def test_no_entry(self):
        self.assertEqual(action_value({}, {},1,3),0.)
    def test_missing_exit(self):
        self.assertEqual(action_value({}, {i:{"day":str(i),"debit":10.} for i in range(5)},1,3),-1.)
    def test_model_challenge(self):
        e=dict(trades=43,pnl=1858.23,sha256="a"*64,qualification="RESEARCH_ONLY")
        import json
        self.assertTrue(check_answer(json.dumps(e),e))
        self.assertFalse(check_answer(json.dumps({**e,"pnl":0}),e))
        self.assertFalse(check_answer("looks good",e))
