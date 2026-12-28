"""QSI-321..325: research primitives, not trading systems."""
import math
import statistics
import unittest


def finite(x):
    x = float(x)
    if not math.isfinite(x):
        raise ValueError('nonfinite input')
    return x


def globalization_score(shipping_cost_percentile):
    p = finite(shipping_cost_percentile)
    if not 0 <= p <= 1:
        raise ValueError('invalid percentile')
    return 1 - p


def power_forward_premium(variance, third_moment, a, b, intercept=0):
    v, m, a, b, c = map(finite, (variance, third_moment, a, b, intercept))
    if v < 0 or (v == 0 and m != 0):
        raise ValueError('inconsistent moments')
    return finite(math.fsum((c, a*v, b*m)))


def fx_swap_net_shock(new_trad, new_reverse, mature_trad, mature_reverse, scale):
    a, b, c, d, s = map(finite, (new_trad, new_reverse, mature_trad, mature_reverse, scale))
    if min(a, b, c, d) < 0 or s <= 0:
        raise ValueError('invalid flows or scale')
    return finite(math.fsum((a, -b, -c, d))/s)


def fda_event_variance_excess(past_event_abnormal_returns, baseline_second_moment):
    r = list(map(finite, past_event_abnormal_returns))
    b = finite(baseline_second_moment)
    if len(r) < 2 or b < 0:
        raise ValueError('invalid training sample or baseline')
    return finite(statistics.mean(finite(x*x) for x in r)-b)


def adr_open_residual(home_ref, home_latest, fx_ref, fx_latest, adr_prev, adr_open):
    h, j, f, g, p, q = map(finite, (home_ref, home_latest, fx_ref, fx_latest, adr_prev, adr_open))
    if min(h, j, f, g, p, q) <= 0:
        raise ValueError('positive adjusted prices required')
    return finite(math.fsum((math.log(j)-math.log(h), math.log(f)-math.log(g), math.log(p)-math.log(q))))


class Tests(unittest.TestCase):
    def test_g_low(self): self.assertEqual(globalization_score(0), 1)
    def test_g_high(self): self.assertEqual(globalization_score(1), 0)
    def test_g_mid(self): self.assertEqual(globalization_score(.25), .75)
    def test_g_range(self): self.assertRaises(ValueError, globalization_score, 1.1)
    def test_g_nan(self): self.assertRaises(ValueError, globalization_score, math.nan)
    def test_p_negative(self): self.assertEqual(power_forward_premium(4, 0, -2, 1), -8)
    def test_p_skew(self): self.assertEqual(power_forward_premium(4, 10, -2, 1), 2)
    def test_p_intercept(self): self.assertEqual(power_forward_premium(0, 0, -2, 1, 3), 3)
    def test_p_variance(self): self.assertRaises(ValueError, power_forward_premium, -1, 0, 1, 1)
    def test_p_moments(self): self.assertRaises(ValueError, power_forward_premium, 0, 1, 1, 1)
    def test_fx_roll(self): self.assertEqual(fx_swap_net_shock(20, 0, 20, 0, 100), 0)
    def test_fx_trad(self): self.assertAlmostEqual(fx_swap_net_shock(20, 0, 5, 0, 100), .15)
    def test_fx_reverse(self): self.assertAlmostEqual(fx_swap_net_shock(0, 20, 0, 5, 100), -.15)
    def test_fx_scale(self): self.assertRaises(ValueError, fx_swap_net_shock, 0, 0, 0, 0, 0)
    def test_fx_bad_flow(self): self.assertRaises(ValueError, fx_swap_net_shock, -1, 0, 0, 0, 100)
    def test_fda_positive(self): self.assertAlmostEqual(fda_event_variance_excess([.1, -.1], .002), .008)
    def test_fda_negative(self): self.assertAlmostEqual(fda_event_variance_excess([0, 0], .002), -.002)
    def test_fda_mean(self): self.assertAlmostEqual(fda_event_variance_excess([.1, .1], 0), .01)
    def test_fda_short(self): self.assertRaises(ValueError, fda_event_variance_excess, [.1], 0)
    def test_fda_base(self): self.assertRaises(ValueError, fda_event_variance_excess, [0, 0], -1)
    def test_adr_equal(self): self.assertAlmostEqual(adr_open_residual(100, 110, 1, 1, 50, 55), 0)
    def test_adr_lag(self): self.assertAlmostEqual(adr_open_residual(100, 110, 1, 1, 50, 50), math.log(1.1))
    def test_adr_fx(self): self.assertAlmostEqual(adr_open_residual(100, 110, 1, 1.1, 50, 50), 0)
    def test_adr_negative(self): self.assertAlmostEqual(adr_open_residual(100, 100, 1, 1, 50, 55), -math.log(1.1))
    def test_adr_invalid(self): self.assertRaises(ValueError, adr_open_residual, 0, 1, 1, 1, 1, 1)


if __name__ == '__main__':
    unittest.main()
