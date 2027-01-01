import unittest,tempfile
from pathlib import Path
from unittest.mock import patch
import numpy as np,pandas as pd
from lifecycle_v34 import candidates,interval,research,run,load_run,DEFAULT_GRID
from strategy_ide_v33 import TEMPLATE
S={"title":"Baseline","ticker":"SPY","source":TEMPLATE,"params":{"fast":20,"slow":100},"cost_bps":5}
class LifecycleTests(unittest.TestCase):
    def test_grid_bounded(self):
        self.assertEqual(len(candidates(S,DEFAULT_GRID)),9)
        for grid in ({'fast':list(range(8)),'slow':list(range(8))},{'unknown':[1]},{'fast':[float('nan')]},{}):
            with self.assertRaises(ValueError):candidates(S,grid)
    def test_one_day_delay_and_friction(self):
        v=np.arange(1.,310);a=np.ones(len(v),dtype=int);ix=np.arange(260,270)
        r,b,m=interval(v,a,ix,.001)
        self.assertAlmostEqual(r[0],-.001)
        self.assertAlmostEqual(1+m["total_return"],(1-.001)**2*(1+m["benchmark_return"]))
        self.assertEqual(m["position_changes"],2)
    def test_fold_train_does_not_see_future(self):
        dates=pd.bdate_range('2014-01-01','2025-12-31')
        v=100+np.arange(len(dates))*.01+np.sin(np.arange(len(dates))*.1)*8
        d=pd.DataFrame({"date":dates,"adjusted_close":v})
        grid={"fast":[10,20],"slow":[100]}
        with patch("lifecycle_v34.prices",return_value=(d,{"pin":"fixture"},"adjusted_close")):
            a=research(Path("."),S,grid)
        d2=d.copy();d2.loc[d2.date>='2023-01-01',"adjusted_close"]*=2
        with patch("lifecycle_v34.prices",return_value=(d2,{"pin":"fixture2"},"adjusted_close")):
            b=research(Path("."),S,grid)
        self.assertEqual(a["folds"],b["folds"])
        self.assertEqual(a["historical_test"]["params"],b["historical_test"]["params"])
        self.assertEqual(a["qualification"]["status"],"NOT_CERTIFIED")
        for f in a["folds"]+[a["historical_test"]]:
            self.assertLess(f["train_end"],f["test_start"]);self.assertEqual(f["gap_bars"],5)
    def test_evidence_integrity(self):
        with tempfile.TemporaryDirectory() as t,patch("lifecycle_v34.research",return_value={"protocol":"V34-wf-v1"}):
            state=Path(t);r=run(state,S,DEFAULT_GRID);self.assertEqual(load_run(state,r["run_id"])["protocol"],"V34-wf-v1")
            (state/"strategy-ide-v33/runs"/(r["run_id"]+".json")).write_text("{}")
            with self.assertRaises(ValueError):load_run(state,r["run_id"])
    def test_paper_gate_fails_closed(self):
        from lifecycle_v34 import paper_rehearsal
        with tempfile.TemporaryDirectory() as t,patch("lifecycle_v34.load_run",return_value={}),patch("broker_v32.paper_probe") as broker:
            root=Path(t)
            for n in ("data-sync-v311.json","accept-data-v311.json"):(root/n).write_text("{}")
            with self.assertRaises(ValueError):paper_rehearsal(root,"fake","tws-paper","DU1234",True,"fake")
            broker.assert_not_called()
