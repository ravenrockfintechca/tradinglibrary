"""QSI-286..290: research-only primitives; no market data or trading."""
import math
import unittest


def finite(x):
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        raise ValueError('numeric input required')
    x = float(x)
    if not math.isfinite(x):
        raise ValueError('finite input required')
    return x


def patent_event_flag(days_since_public, window_days=365):
    """Defendant infringement allegations only; caller verifies event identity."""
    d, w = map(finite, (days_since_public, window_days))
    if not d.is_integer() or not w.is_integer() or w <= 0:
        raise ValueError('integer days and positive window required')
    return int(0 <= d < w)


def ceo_vesting_share(vesting_value, opening_equity_value):
    """Value scheduled to vest / opening CEO equity value, same valuation basis."""
    v, e = map(finite, (vesting_value, opening_equity_value))
    if e <= 0 or not 0 <= v <= e:
        raise ValueError('invalid opening equity or vesting value')
    return v / e


def wasde_variance_premium(near_total_var, far_total_var, background_var, expected_event_var):
    """One report in the maturity interval; all inputs are integrated variances."""
    n, f, b, r = map(finite, (near_total_var, far_total_var, background_var, expected_event_var))
    if min(n, f, b, r) < 0 or f < n or f - n < b:
        raise ValueError('negative variance or inconsistent event extraction')
    return (f - n - b) - r


def capital_share_beta(returns, share_growth):
    """OLS slope with intercept on aligned historical observations."""
    if len(returns) != len(share_growth) or len(returns) < 3:
        raise ValueError('at least three aligned observations required')
    y, x = [list(map(finite, a)) for a in (returns, share_growth)]
    xm, ym = math.fsum(x)/len(x), math.fsum(y)/len(y)
    den = math.fsum((v-xm)**2 for v in x)
    if den <= 0:
        raise ValueError('zero factor variance')
    return finite(math.fsum((a-xm)*(b-ym) for a,b in zip(x,y))/den)


def backlog_change(current, previous, lagged_assets):
    """Comparable disclosed order backlog change scaled by lagged assets."""
    c, p, a = map(finite, (current, previous, lagged_assets))
    if min(c,p) < 0 or a <= 0:
        raise ValueError('invalid backlog or assets')
    return finite((c-p)/a)


class Tests(unittest.TestCase):
    def test_patent_start(self): self.assertEqual(patent_event_flag(0), 1)
    def test_patent_last(self): self.assertEqual(patent_event_flag(364), 1)
    def test_patent_end(self): self.assertEqual(patent_event_flag(365), 0)
    def test_patent_future(self): self.assertEqual(patent_event_flag(-1), 0)
    def test_patent_invalid(self):
        with self.assertRaises(ValueError): patent_event_flag(1.5)
    def test_vesting_normal(self): self.assertAlmostEqual(ceo_vesting_share(2,10), .2)
    def test_vesting_zero(self): self.assertEqual(ceo_vesting_share(0,10), 0)
    def test_vesting_all(self): self.assertEqual(ceo_vesting_share(10,10), 1)
    def test_vesting_invalid(self):
        with self.assertRaises(ValueError): ceo_vesting_share(11,10)
    def test_vesting_nan(self):
        with self.assertRaises(ValueError): ceo_vesting_share(float('nan'),10)
    def test_wasde_positive(self): self.assertAlmostEqual(wasde_variance_premium(.01,.03,.005,.01), .005)
    def test_wasde_negative(self): self.assertAlmostEqual(wasde_variance_premium(.01,.03,.005,.02), -.005)
    def test_wasde_zero(self): self.assertEqual(wasde_variance_premium(0,0,0,0), 0)
    def test_wasde_inconsistent(self):
        with self.assertRaises(ValueError): wasde_variance_premium(.02,.03,.02,.001)
    def test_wasde_nonfinite(self):
        with self.assertRaises(ValueError): wasde_variance_premium(0,float('inf'),0,0)
    def test_beta_positive(self): self.assertAlmostEqual(capital_share_beta([3,5,7],[1,2,3]),2)
    def test_beta_negative(self): self.assertAlmostEqual(capital_share_beta([7,5,3],[1,2,3]),-2)
    def test_beta_flat_returns(self): self.assertEqual(capital_share_beta([1,1,1],[1,2,3]),0)
    def test_beta_zero_var(self):
        with self.assertRaises(ValueError): capital_share_beta([1,2,3],[2,2,2])
    def test_beta_mismatch(self):
        with self.assertRaises(ValueError): capital_share_beta([1,2,3],[1,2])
    def test_backlog_up(self): self.assertAlmostEqual(backlog_change(20,10,100),.1)
    def test_backlog_down(self): self.assertAlmostEqual(backlog_change(10,20,100),-.1)
    def test_backlog_zero(self): self.assertEqual(backlog_change(0,0,100),0)
    def test_backlog_invalid(self):
        with self.assertRaises(ValueError): backlog_change(-1,0,100)
    def test_backlog_assets(self):
        with self.assertRaises(ValueError): backlog_change(1,0,0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
