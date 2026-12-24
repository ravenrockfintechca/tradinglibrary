import math
import statistics
import unittest


def finite(x):
    if isinstance(x, bool):
        raise ValueError('boolean input')
    x = float(x)
    if not math.isfinite(x):
        raise ValueError('nonfinite input')
    return x


def aggregate_short_score(ratios, history):
    r = list(map(finite, ratios))
    h = list(map(finite, history))
    if not r or len(h) < 2 or min(r + h) < 0 or max(r + h) > 1:
        raise ValueError('invalid short-interest ratios')
    sd = statistics.stdev(h)
    if sd <= 0:
        raise ValueError('constant history')
    return finite(-(statistics.mean(r) - statistics.mean(h)) / sd)


def fund_tax_overhang(unrealized_net_gain, nav):
    g, n = map(finite, (unrealized_net_gain, nav))
    if n <= 0:
        raise ValueError('nonpositive NAV')
    return finite(g / n)


def nominal_skew_gap(implied_skew, physical_skew_forecast):
    a, b = map(finite, (implied_skew, physical_skew_forecast))
    return finite(a - b)


def delivery_hedge_band(forward_dv01, conversion_factors):
    d = list(map(finite, forward_dv01))
    c = list(map(finite, conversion_factors))
    if len(d) != len(c) or not d or min(d + c) <= 0:
        raise ValueError('invalid delivery basket')
    v = [finite(a / b) for a, b in zip(d, c)]
    return min(v), max(v)


def maturity_vol_slope(near_vol, far_vol, near_years, far_years):
    n, f, t, u = map(finite, (near_vol, far_vol, near_years, far_years))
    if min(n, f, t) <= 0 or u <= t:
        raise ValueError('invalid volatility or maturity')
    return finite((math.log(f) - math.log(n)) / (u - t))


class Tests(unittest.TestCase):
    def test_short_high(self): self.assertAlmostEqual(aggregate_short_score([.03], [.01, .02]), -2.1213203435596424)
    def test_short_low(self): self.assertGreater(aggregate_short_score([.01], [.02, .03]), 0)
    def test_short_zero(self): self.assertAlmostEqual(aggregate_short_score([.02], [.01, .03]), 0)
    def test_short_constant(self): self.assertRaises(ValueError, aggregate_short_score, [.02], [.01, .01])
    def test_short_invalid(self): self.assertRaises(ValueError, aggregate_short_score, [-.1], [.01, .02])
    def test_tax_gain(self): self.assertEqual(fund_tax_overhang(20, 100), .2)
    def test_tax_loss(self): self.assertEqual(fund_tax_overhang(-20, 100), -.2)
    def test_tax_zero(self): self.assertEqual(fund_tax_overhang(0, 100), 0)
    def test_tax_nav(self): self.assertRaises(ValueError, fund_tax_overhang, 1, 0)
    def test_tax_nan(self): self.assertRaises(ValueError, fund_tax_overhang, math.nan, 100)
    def test_skew_positive(self): self.assertAlmostEqual(nominal_skew_gap(.4, -.2), .6)
    def test_skew_negative(self): self.assertAlmostEqual(nominal_skew_gap(-.4, .2), -.6)
    def test_skew_zero(self): self.assertEqual(nominal_skew_gap(-1, -1), 0)
    def test_skew_inf(self): self.assertRaises(ValueError, nominal_skew_gap, math.inf, 1)
    def test_skew_bool(self): self.assertRaises(ValueError, nominal_skew_gap, True, 1)
    def test_delivery_band(self): self.assertEqual(delivery_hedge_band([60, 100], [.75, .8]), (80, 125))
    def test_delivery_single(self): self.assertEqual(delivery_hedge_band([50], [.5]), (100, 100))
    def test_delivery_lengths(self): self.assertRaises(ValueError, delivery_hedge_band, [60], [.75, .8])
    def test_delivery_zero(self): self.assertRaises(ValueError, delivery_hedge_band, [60], [0])
    def test_delivery_empty(self): self.assertRaises(ValueError, delivery_hedge_band, [], [])
    def test_slope_negative(self): self.assertAlmostEqual(maturity_vol_slope(.4, .2, .25, .75), -2*math.log(2))
    def test_slope_positive(self): self.assertGreater(maturity_vol_slope(.2, .4, .25, .75), 0)
    def test_slope_flat(self): self.assertEqual(maturity_vol_slope(.2, .2, .25, .75), 0)
    def test_slope_expiry(self): self.assertRaises(ValueError, maturity_vol_slope, .2, .2, .75, .25)
    def test_slope_zero(self): self.assertRaises(ValueError, maturity_vol_slope, 0, .2, .25, .75)


if __name__ == '__main__':
    unittest.main(verbosity=2)
