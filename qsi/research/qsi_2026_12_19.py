"""Research primitives only; no trading, network calls or market backtest."""
import math
import unittest
from datetime import date


def finite(x):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
        raise ValueError("finite numeric input required")
    return float(x)


def earnings_schedule_shift(expected, scheduled):
    """Positive calendar days = later than pre-disclosure expectation."""
    if not isinstance(expected, str) or not isinstance(scheduled, str):
        raise ValueError("ISO date strings required")
    return (date.fromisoformat(scheduled) - date.fromisoformat(expected)).days


def missed_call_moneyness(continuation_dirty, call_dirty):
    """Issuer liability PV minus call payment, same settlement date and units."""
    v, k = map(finite, (continuation_dirty, call_dirty))
    if min(v, k) <= 0:
        raise ValueError("positive values required")
    return v - k


def unrounded_consensus_gap(eps_cents):
    """Equal-weight unrounded minus all forecasts, in dollars; integer cents."""
    if not eps_cents or any(type(x) is not int for x in eps_cents):
        raise ValueError("nonempty integer-cent forecasts required")
    precise = [x for x in eps_cents if x % 5 != 0]
    if not precise:
        raise ValueError("no unrounded forecasts")
    return finite((math.fsum(precise)/len(precise) - math.fsum(eps_cents)/len(eps_cents))/100)


def product_fluidity_proxy(own, rival_previous, rival_current):
    """Cosine between nonnegative own word vector and absolute rival change."""
    if not own or len(own) != len(rival_previous) or len(own) != len(rival_current):
        raise ValueError("aligned nonempty vectors required")
    a, b, c = ([finite(x) for x in v] for v in (own, rival_previous, rival_current))
    if min(a+b+c) < 0:
        raise ValueError("nonnegative counts required")
    d = [abs(y-x) for x, y in zip(b, c)]
    na, nd = math.hypot(*a), math.hypot(*d)
    if not na or not nd or not math.isfinite(na) or not math.isfinite(nd):
        raise ValueError("undefined cosine")
    return min(1.0, max(0.0, math.fsum((x/na)*(y/nd) for x, y in zip(a, d))))


def geographic_peer_return(returns, weights):
    """Weighted return of prefiltered, lagged, cross-sector local peers."""
    if not returns or len(returns) != len(weights):
        raise ValueError("aligned nonempty vectors required")
    r, w = ([finite(x) for x in v] for v in (returns, weights))
    if min(w) < 0 or max(w) <= 0 or min(r) < -1:
        raise ValueError("invalid weights or simple returns")
    scale = max(w)
    w = [x/scale for x in w]
    total = math.fsum(w)
    return finite(math.fsum(x*(y/total) for x, y in zip(r, w)))


class TestPrimitives(unittest.TestCase):
    def test_schedule_late(self): self.assertEqual(earnings_schedule_shift('2026-01-30','2026-02-02'),3)
    def test_schedule_early(self): self.assertEqual(earnings_schedule_shift('2026-02-02','2026-01-30'),-3)
    def test_schedule_same(self): self.assertEqual(earnings_schedule_shift('2026-02-02','2026-02-02'),0)
    def test_schedule_leap(self): self.assertEqual(earnings_schedule_shift('2024-02-28','2024-03-01'),2)
    def test_schedule_invalid(self):
        with self.assertRaises(ValueError): earnings_schedule_shift('2026-02-30','2026-03-01')
    def test_call_positive(self): self.assertEqual(missed_call_moneyness(103,101),2)
    def test_call_negative(self): self.assertEqual(missed_call_moneyness(98,101),-3)
    def test_call_equal(self): self.assertEqual(missed_call_moneyness(101,101),0)
    def test_call_nan(self):
        with self.assertRaises(ValueError): missed_call_moneyness(float('nan'),100)
    def test_call_invalid(self):
        with self.assertRaises(ValueError): missed_call_moneyness(100,0)
    def test_eps_gap(self): self.assertAlmostEqual(unrounded_consensus_gap([100,102,104]),0.01)
    def test_eps_negative(self): self.assertAlmostEqual(unrounded_consensus_gap([-100,-102]),-0.01)
    def test_eps_all_precise(self): self.assertEqual(unrounded_consensus_gap([101,102]),0)
    def test_eps_all_rounded(self):
        with self.assertRaises(ValueError): unrounded_consensus_gap([100,105])
    def test_eps_fractional(self):
        with self.assertRaises(ValueError): unrounded_consensus_gap([101.2,102])
    def test_fluidity_parallel(self): self.assertAlmostEqual(product_fluidity_proxy([1,0],[0,0],[2,0]),1)
    def test_fluidity_orthogonal(self): self.assertEqual(product_fluidity_proxy([1,0],[0,0],[0,2]),0)
    def test_fluidity_absolute(self): self.assertAlmostEqual(product_fluidity_proxy([1,1],[2,0],[0,2]),1)
    def test_fluidity_zero(self):
        with self.assertRaises(ValueError): product_fluidity_proxy([1,1],[2,0],[2,0])
    def test_fluidity_mismatch(self):
        with self.assertRaises(ValueError): product_fluidity_proxy([1],[2,0],[2,0])
    def test_geo_weighted(self): self.assertAlmostEqual(geographic_peer_return([.02,-.01],[3,1]),.0125)
    def test_geo_equal(self): self.assertAlmostEqual(geographic_peer_return([.02,-.02],[1,1]),0)
    def test_geo_zero_weight(self): self.assertAlmostEqual(geographic_peer_return([.1,.2],[0,1]),.2)
    def test_geo_negative_weight(self):
        with self.assertRaises(ValueError): geographic_peer_return([.1,.2],[-1,2])
    def test_geo_mismatch(self):
        with self.assertRaises(ValueError): geographic_peer_return([.1],[1,2])


if __name__ == '__main__':
    unittest.main()
