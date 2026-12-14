"""QSI-251..255: synthetic research only; no network or trading."""
import math
import unittest


def num(x):
    if type(x) not in (int, float) or not math.isfinite(x):
        raise ValueError('finite number required')
    return float(x)


def positive(x):
    x = num(x)
    if x <= 0:
        raise ValueError('positive number required')
    return x


def box_rate(k1, k2, premium, years):
    width = positive(num(k2) - num(k1))
    return (math.log(width) - math.log(positive(premium))) / positive(years)


def implied_bond_spread(strike, discount, put, years):
    k, d, p, t = positive(strike), positive(discount), num(put), positive(years)
    bond = k * d
    if not math.isfinite(bond) or not 0 <= p < bond:
        raise ValueError('put outside implied bond domain')
    return -math.log1p(-p / bond) / t


def dated_crypto_carry(spot_ask, future_bid, years, cost_per_unit=0):
    s, f, t, c = positive(spot_ask), positive(future_bid), positive(years), num(cost_per_unit)
    if c < 0 or f <= c:
        raise ValueError('invalid cost')
    return ((f - c) / s - 1) / t


def health_factor(collateral, thresholds, debt):
    if not collateral or len(collateral) != len(thresholds):
        raise ValueError('length mismatch')
    pairs = [(num(v), num(w)) for v, w in zip(collateral, thresholds)]
    if any(v < 0 or not 0 <= w <= 1 for v, w in pairs):
        raise ValueError('invalid collateral or threshold')
    return math.fsum(v * w for v, w in pairs) / positive(debt)


def network_value_residual(cap, active, intercept, exponent):
    return math.log(positive(cap)) - num(intercept) - positive(exponent) * math.log(positive(active))


class Tests(unittest.TestCase):
    def test_box_positive(self): self.assertAlmostEqual(box_rate(100, 110, 10*math.exp(-.04), 1), .04)
    def test_box_negative(self): self.assertLess(box_rate(100, 110, 11, 1), 0)
    def test_box_strike(self): self.assertRaises(ValueError, box_rate, 110, 100, 9, 1)
    def test_box_expiry(self): self.assertRaises(ValueError, box_rate, 100, 110, 9, 0)
    def test_bond_zero(self): self.assertEqual(implied_bond_spread(100, .95, 0, 1), 0)
    def test_bond_value(self): self.assertAlmostEqual(implied_bond_spread(100, .95, 9.5, 1), -math.log(.9))
    def test_bond_bound(self): self.assertRaises(ValueError, implied_bond_spread, 100, .95, 95, 1)
    def test_bond_negative(self): self.assertRaises(ValueError, implied_bond_spread, 100, .95, -1, 1)
    def test_carry(self): self.assertAlmostEqual(dated_crypto_carry(100, 105, .5, 1), .08)
    def test_backwardation(self): self.assertLess(dated_crypto_carry(100, 95, 1), 0)
    def test_carry_cost(self): self.assertRaises(ValueError, dated_crypto_carry, 100, 105, 1, -1)
    def test_carry_nan(self): self.assertRaises(ValueError, dated_crypto_carry, float('nan'), 105, 1)
    def test_health(self): self.assertAlmostEqual(health_factor([100, 50], [.8, .6], 100), 1.1)
    def test_health_breach(self): self.assertLess(health_factor([100], [.8], 90), 1)
    def test_health_debt(self): self.assertRaises(ValueError, health_factor, [100], [.8], 0)
    def test_health_threshold(self): self.assertRaises(ValueError, health_factor, [100], [1.1], 80)
    def test_network_zero(self): self.assertAlmostEqual(network_value_residual(400, 20, 0, 2), 0)
    def test_network_positive(self): self.assertAlmostEqual(network_value_residual(800, 20, 0, 2), math.log(2))
    def test_network_active(self): self.assertRaises(ValueError, network_value_residual, 400, 0, 0, 2)
    def test_network_bool(self): self.assertRaises(ValueError, network_value_residual, True, 20, 0, 2)


if __name__ == '__main__':
    unittest.main()
