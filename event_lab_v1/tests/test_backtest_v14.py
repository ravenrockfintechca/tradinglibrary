import unittest
from datetime import datetime, timezone
from pathlib import Path
import tempfile
import numpy as np
from scipy.special import ndtr
from backtest_v14 import ssvi,cdf,theta_at,ETA_MAX,RHO_MAX
from daily_chain_v14 import eligible_date,collect,validate,NY
from schedule_v14 import spec
class V14(unittest.TestCase):
    def test_global_analytic_bounds(self):
        theta=np.geomspace(1e-8,1e3,100)
        for rho in [-RHO_MAX,0,RHO_MAX]:
            phi=ETA_MAX/np.sqrt(theta*(1+theta))
            self.assertTrue(np.all(theta*phi*(1+abs(rho))<4))
            self.assertTrue(np.all(theta*phi**2*(1+abs(rho))<4))
    def test_atm_and_calendar(self):
        k=np.linspace(-5,5,1001);t=[.001,.01,.1,1.]
        w=np.array([ssvi(k,x,ETA_MAX,-RHO_MAX) for x in t])
        self.assertTrue(np.all(np.diff(w,axis=0)>=-1e-12))
        self.assertAlmostEqual(float(ssvi(0,.1,.5,-.4)),.1)
        self.assertTrue(np.all(np.diff(theta_at(np.linspace(0,1,100),[.1,.2],[.01,.02]))>=0))
    def test_cdf_derivative(self):
        k=np.linspace(-1.,1.,1001);th=.04;eta=.5;rho=-.4
        q=cdf(k,th,eta,rho);self.assertTrue(np.all(np.diff(q)>=-1e-10))
        def call(x):
            w=ssvi(x,th,eta,rho);d2=-x/np.sqrt(w)-np.sqrt(w)/2
            return ndtr(d2+np.sqrt(w))-np.exp(x)*ndtr(d2)
        h=1e-5
        approx=1+(call(k+h)-call(k-h))/(2*h*np.exp(k))
        np.testing.assert_allclose(q,approx,atol=1e-7)
    def test_no_token(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(collect(Path(d),None)["status"],"TOKEN_REQUIRED")
    def test_eligible_date(self):
        # Tuesday 21:00 ET => Monday close older than 24h.
        self.assertEqual(str(eligible_date(datetime(2026,12,30,2,tzinfo=timezone.utc))),"2026-12-28")
    def test_snapshot(self):
        day=datetime(2026,12,28,16,tzinfo=NY);j={"s":"ok","optionSymbol":["SPY270104C00600000"],"strike":[600],"side":["call"],"expiration":[1],"bid":[1.],"ask":[1.1],"bidSize":[1],"askSize":[1],"iv":[.2],"updated":[day.timestamp()],"underlyingPrice":[600.]}
        self.assertEqual(validate(j,"SPY",day.date())["usable_quote_rows"],1)
        j["updated"]=[0]
        with self.assertRaises(ValueError):validate(j,"SPY",day.date())
    def test_job_isolated(self):
        s=spec("/tmp/.venv312/bin/python","/tmp/daily_chain_v14.py","/tmp/state")
        self.assertEqual(s["Label"],"ai.ztrader.eventlab.chain-v14")
        self.assertEqual(s["ProgramArguments"][0],"/tmp/.venv312/bin/python")
if __name__=="__main__":unittest.main()
