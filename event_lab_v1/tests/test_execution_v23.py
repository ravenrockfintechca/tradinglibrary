import unittest,itertools
from types import SimpleNamespace
from execution_v23 import quote_pair,certainty_equivalent
from qualify_v23 import paths_for,purge,fit
class Execution(unittest.TestCase):
    def test_cost_depth(self):
        a=SimpleNamespace(bid=2.,ask=2.2,bid_size=10,ask_size=10)
        b=SimpleNamespace(bid=1.,ask=1.1,bid_size=10,ask_size=10)
        raw=quote_pair(a,b,True,1,False);stress=quote_pair(a,b,True,1,True)
        self.assertAlmostEqual(raw['cash'],-121.3)
        self.assertLess(stress['cash'],raw['cash'])
        self.assertGreater(quote_pair(a,b,True,10)['extra']/10,stress['extra'])
        self.assertIsNone(quote_pair(a,b,True,11))
    def test_ce(self):
        self.assertAlmostEqual(certainty_equivalent([.2,.2]),.2)
        self.assertLess(certainty_equivalent([-1,1]),0)
    def test_paths(self):
        f=list(itertools.combinations(range(6),2));p=paths_for(f,6)
        self.assertEqual(len(p),5)
        self.assertEqual(len({(g,i) for x in p for g,i in x.items()}),30)
        for x in p:
            self.assertEqual(len(set(x.values())),6)
            self.assertTrue(all(g in f[i] for g,i in x.items()))
    def test_purge(self):
        a=("2020-01-01","SPY","DEBIT");b=("2020-01-05","SPY","DEBIT");c=("2020-01-15","SPY","DEBIT");d=("2020-02-01","SPY","DEBIT")
        opp={a:{"exit":"2020-01-06"},b:{"exit":"2020-01-08"},c:{"exit":"2020-01-18"},d:{"exit":"2020-02-04"}}
        self.assertEqual(purge([a,c,d],opp,[[b]]),[d])
    def test_min_train(self):self.assertIsNone(fit([],{},"DEBIT"))
