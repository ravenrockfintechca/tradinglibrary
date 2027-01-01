import unittest
from pathlib import Path
import tempfile, subprocess, json
from event_lab import event_variance, expected_payoff, macro_residual, revision_score, catalog, candidate, select_daily, sync, validate_asof

class LabTests(unittest.TestCase):
    def test_event_variance(self):
        self.assertAlmostEqual(event_variance(.20, .01, .30, .02, .0004), .001)
        with self.assertRaises(ValueError): event_variance(.2,.02,.3,.01,0)
        with self.assertRaises(ValueError): event_variance(.5,.01,.1,.02,0)
    def test_payoff(self):
        self.assertAlmostEqual(expected_payoff([.25,.75],[4,-1],.1),.15)
        with self.assertRaises(ValueError): expected_payoff([.2,.7],[4,-1],.1)
    def test_macro(self):
        self.assertAlmostEqual(macro_residual(.01,.004,.003),2)
        with self.assertRaises(ValueError): macro_residual(.01,.004,0)
    def test_revision(self):
        self.assertAlmostEqual(revision_score(110,100,1000),.01)
        with self.assertRaises(ValueError): revision_score(110,100,0)
    def test_catalog(self):
        rows=catalog([{'name':'legacy','path':'a.py'}], {'entries':[{'id':'QSI-056','name':'x','deployment':'DRAFT_NO_SALE','sharpe_net':None}]}, 'a'*40,'b'*40)
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[1]['source_sha'],'b'*40)
        self.assertFalse(rows[1]['executable'])
        self.assertIsNone(rows[1]['sharpe_net'])
        with self.assertRaises(ValueError): catalog([],{'entries':[{'id':'a'},{'id':'a'}]},'a'*40,'b'*40)
    def test_candidate(self):
        self.assertEqual(candidate(.2,False,True,True,True)['status'],'DATA_GATED')
        self.assertEqual(candidate(.2,True,True,True,False)['status'],'DATA_GATED')
        self.assertEqual(candidate(-.2,True,True,True,True)['status'],'NO_TRADE')
        self.assertEqual(candidate(.2,True,True,True,True)['status'],'PAPER_REVIEW')
    def test_pit(self):
        validate_asof('2026-12-30T09:00:00+09:00','2026-12-30T10:00:00+09:00')
        with self.assertRaises(ValueError): validate_asof('2026-12-30T11:00:00+09:00','2026-12-30T10:00:00+09:00')
        with self.assertRaises(ValueError): validate_asof('2026-12-30T09:00:00','2026-12-30T10:00:00+09:00')
    def test_branch(self):
        self.assertEqual(select_daily(['qsi/daily-2026-12-29','qsi/daily-2026-12-30','qsi/daily-9999-99-99','qsi/research-import-2026-11-09'],'2026-12-30'),'qsi/daily-2026-12-30')
    def test_sync_local_git(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); remote=root/'remote'; remote.mkdir()
            def git(*args): subprocess.run(['git','-C',str(remote),*args],check=True,capture_output=True)
            git('init','-b','main'); git('config','user.name','test'); git('config','user.email','test@example.test')
            (remote/'strategy_index.yaml').write_text('strategies:\n  - name: old\n    path: a.py\n')
            git('add','.'); git('commit','-m','main'); git('checkout','-b','qsi/daily-2026-12-30')
            (remote/'qsi').mkdir(); (remote/'qsi'/'index.json').write_text('{"entries":[{"id":"QSI-056","name":"sample","deployment":"DRAFT_NO_SALE"}]}')
            git('add','.'); git('commit','-m','daily')
            out=root/'state'; result=sync(str(remote),out,'2026-12-30')
            self.assertEqual(result['count'],2)
            self.assertEqual(json.loads((out/'catalog.json').read_text())['count'],2)
            self.assertFalse((out/'a.py').exists())
            self.assertEqual(sync(str(remote),out,'2026-12-30')['count'],2)
if __name__=='__main__': unittest.main()
