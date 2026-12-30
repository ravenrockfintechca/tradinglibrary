import unittest
from qualify_v24 import *
class StopTests(unittest.TestCase):
    def path(self):
        return {i:dict(day=f"2023-01-{i+1:02d}",debit=100.,credit=110.,entry_extra=0.,exit_extra=0.,exit_depth=10,spread_dollars=5,delta_1pct=10,gamma_1pct=2,vega_1pp=5) for i in range(8)}
    def opp(self):
        return dict(key='k',structure='DEBIT',event='2023-01-01',ticker='SPY',family='FOMC',contracts='a|b')
    def test_next_session(self):
        p=self.path();r,_=trade(self.opp(),p,'STOPPING',dict(rank=1,policy={'1/UP':False},ce={}))
        self.assertEqual(r['hold'],2);self.assertLess(r['exit_decision'],r['exit'])
        self.assertLess(r['entry_decision'],r['entry'])
    def test_risk_gate(self):
        p=self.path();p[0]['vega_1pp']=100
        self.assertIsNone(trade(self.opp(),p,'RISK_EXIT',dict(rank=1,policy={},ce={}))[0])
    def test_liquid_exit(self):
        p=self.path();p[2]['exit_depth']=1
        r,_=trade(self.opp(),p,'RISK_EXIT',dict(rank=1,policy={'1/UP':True},ce={}))
        self.assertEqual(r['reason'],'RISK_OR_LIQUIDITY_EXIT');self.assertEqual(r['exit'],p[3]['day'])
    def test_missing_exit(self):
        p=self.path();p[4].pop('credit')
        r,_=trade(self.opp(),p,'E1_H3',dict(rank=1,policy={},ce={}))
        self.assertEqual(r['status'],'UNRESOLVED_EXIT');self.assertEqual(r['pnl'],-100)
    def test_no_trade(self):
        r,_=trade(self.opp(),self.path(),'CONDITIONAL_GATE',dict(rank=1,policy={},ce={'1':-.01}))
        self.assertIsNone(r)
    def test_prefix(self):
        p=self.path();o=self.opp();a=[(o,p)]
        self.assertEqual(eligible_history(a,2023,'DEBIT'),[])
        self.assertEqual(fit(eligible_history(a,2023,'DEBIT')),fit([]))
