"""Research proxies only; inputs must be point-in-time. No trading or network."""
import math
import unittest


def finite(x):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
        raise ValueError('finite real number required')
    return float(x)


def waste_growth(w_now, pop_now, w_prev, pop_prev):
    a, b, c, d = map(finite, (w_now, pop_now, w_prev, pop_prev))
    if min(a, b, c, d) <= 0:
        raise ValueError('positive waste and population required')
    return finite(math.log(a)-math.log(b)-math.log(c)+math.log(d))


def quanto_gap(usd_bp, eur_bp):
    a, b = map(finite, (usd_bp, eur_bp))
    if min(a,b) < 0:
        raise ValueError('nonnegative spreads required')
    return finite(a-b)


def restatement_exposure(accrual_z, shared_auditor, peer_event):
    z = finite(accrual_z)
    if type(shared_auditor) is not bool or type(peer_event) is not bool:
        raise ValueError('boolean flags required')
    return finite(max(z,0)*(1+int(shared_auditor))) if peer_event else 0.0


def window_dressing_gap(holdings_rank, return_rank):
    a, b = map(finite, (holdings_rank, return_rank))
    if not (0 <= a <= 1 and 0 <= b <= 1):
        raise ValueError('percentiles outside [0,1]')
    return a-b


def repatriation_relief(eligible_foreign_earnings, old_rate, new_rate, market_cap):
    e, o, n, m = map(finite, (eligible_foreign_earnings, old_rate, new_rate, market_cap))
    if e < 0 or m <= 0 or not (0 <= o <= 1 and 0 <= n <= 1):
        raise ValueError('invalid earnings, rates or market cap')
    return finite(e/m*(o-n))


class Tests(unittest.TestCase):
    def test_waste_growth(self): self.assertAlmostEqual(waste_growth(110, 10, 100, 10), math.log(1.1))
    def test_waste_population(self): self.assertAlmostEqual(waste_growth(110, 11, 100, 10), 0)
    def test_waste_decline(self): self.assertLess(waste_growth(90, 10, 100, 10), 0)
    def test_waste_zero(self): self.assertRaises(ValueError, waste_growth, 0, 1, 1, 1)
    def test_waste_nan(self): self.assertRaises(ValueError, waste_growth, 1, 1, math.nan, 1)
    def test_quanto_positive(self): self.assertEqual(quanto_gap(150, 100), 50)
    def test_quanto_negative(self): self.assertEqual(quanto_gap(80, 100), -20)
    def test_quanto_zero(self): self.assertEqual(quanto_gap(100, 100), 0)
    def test_quanto_invalid(self): self.assertRaises(ValueError, quanto_gap, -1, 100)
    def test_quanto_inf(self): self.assertRaises(ValueError, quanto_gap, math.inf, 1)
    def test_restatement_shared(self): self.assertEqual(restatement_exposure(2, True, True), 4)
    def test_restatement_other(self): self.assertEqual(restatement_exposure(2, False, True), 2)
    def test_restatement_inactive(self): self.assertEqual(restatement_exposure(2, True, False), 0)
    def test_restatement_low(self): self.assertEqual(restatement_exposure(-1, True, True), 0)
    def test_restatement_flag(self): self.assertRaises(ValueError, restatement_exposure, 2, 1, True)
    def test_window_positive(self): self.assertAlmostEqual(window_dressing_gap(.8,.2), .6)
    def test_window_negative(self): self.assertAlmostEqual(window_dressing_gap(.2,.8), -.6)
    def test_window_equal(self): self.assertEqual(window_dressing_gap(.5,.5), 0)
    def test_window_invalid(self): self.assertRaises(ValueError, window_dressing_gap, 1.1,.5)
    def test_window_bool(self): self.assertRaises(ValueError, window_dressing_gap, True,.5)
    def test_relief(self): self.assertAlmostEqual(repatriation_relief(20,.35,.05,100), .06)
    def test_relief_increase(self): self.assertLess(repatriation_relief(20,.05,.35,100), 0)
    def test_relief_zero(self): self.assertEqual(repatriation_relief(0,.35,.05,100), 0)
    def test_relief_cap(self): self.assertRaises(ValueError, repatriation_relief, 20,.35,.05,0)
    def test_relief_rate(self): self.assertRaises(ValueError, repatriation_relief, 20,1.1,.05,100)


if __name__ == '__main__':
    unittest.main()
