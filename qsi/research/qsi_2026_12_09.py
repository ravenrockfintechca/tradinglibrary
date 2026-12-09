"""QSI 226–230: research primitives, not trading or full replication."""
import math
import statistics
import unittest


def finite(*x):
    if not all(math.isfinite(v) for v in x):
        raise ValueError('nonfinite input')


def gold_platinum_log_ratio(gold, platinum):
    finite(gold, platinum)
    if min(gold, platinum) <= 0:
        raise ValueError('nonpositive price')
    return math.log(gold) - math.log(platinum)


def oil_shock_response(shocks, betas):
    s, b = tuple(shocks), tuple(betas)
    finite(*s, *b)
    if len(s) != 3 or len(b) != 3:
        raise ValueError('three aligned identified shocks required')
    return math.fsum(x*y for x, y in zip(s, b))


def corporate_real_estate_share(real_estate, capital):
    finite(real_estate, capital)
    if capital <= 0 or not 0 <= real_estate <= capital:
        raise ValueError('invalid capital amounts')
    return real_estate / capital


def small_large_spread_gap(small_spreads, large_spreads):
    s, l = tuple(small_spreads), tuple(large_spreads)
    finite(*s, *l)
    if not s or not l or min(s+l) < 0:
        raise ValueError('invalid spread sample')
    return statistics.median(s) - statistics.median(l)


def loan_event_car(actual, expected):
    a, e = tuple(actual), tuple(expected)
    finite(*a, *e)
    if not a or len(a) != len(e):
        raise ValueError('aligned event window required')
    return math.fsum(x-y for x, y in zip(a, e))


class Tests(unittest.TestCase):
    def test_gp_equal(self): self.assertEqual(gold_platinum_log_ratio(10, 10), 0)
    def test_gp_scale(self): self.assertAlmostEqual(gold_platinum_log_ratio(2000, 1000), math.log(2))
    def test_gp_zero(self): self.assertRaises(ValueError, gold_platinum_log_ratio, 10, 0)
    def test_gp_nan(self): self.assertRaises(ValueError, gold_platinum_log_ratio, math.nan, 1)
    def test_oil_zero(self): self.assertEqual(oil_shock_response([0,0,0], [1,2,3]), 0)
    def test_oil_sign(self): self.assertAlmostEqual(oil_shock_response([1,-2,3], [0.1,0.2,-0.3]), -1.2)
    def test_oil_shape(self): self.assertRaises(ValueError, oil_shock_response, [1], [1])
    def test_oil_inf(self): self.assertRaises(ValueError, oil_shock_response, [1,2,3], [1,2,math.inf])
    def test_re_zero(self): self.assertEqual(corporate_real_estate_share(0, 10), 0)
    def test_re_ratio(self): self.assertEqual(corporate_real_estate_share(4, 10), 0.4)
    def test_re_over(self): self.assertRaises(ValueError, corporate_real_estate_share, 11, 10)
    def test_re_den(self): self.assertRaises(ValueError, corporate_real_estate_share, 0, 0)
    def test_gap(self): self.assertEqual(small_large_spread_gap([10,20,30], [2,4,6]), 16)
    def test_gap_negative(self): self.assertEqual(small_large_spread_gap([2], [5]), -3)
    def test_gap_empty(self): self.assertRaises(ValueError, small_large_spread_gap, [], [2])
    def test_gap_invalid(self): self.assertRaises(ValueError, small_large_spread_gap, [-1], [2])
    def test_car(self): self.assertAlmostEqual(loan_event_car([0.02,-0.01], [0.005,0.001]), 0.004)
    def test_car_zero(self): self.assertEqual(loan_event_car([0.01], [0.01]), 0)
    def test_car_shape(self): self.assertRaises(ValueError, loan_event_car, [0.1], [])
    def test_car_nan(self): self.assertRaises(ValueError, loan_event_car, [math.nan], [0])


if __name__ == '__main__':
    unittest.main(verbosity=2)
