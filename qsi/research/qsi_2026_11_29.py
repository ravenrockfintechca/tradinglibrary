"""QSI-176..180: research primitives; synthetic tests, not trading signals."""
import math
import unittest


def finite(*xs):
    if not all(math.isfinite(x) for x in xs):
        raise ValueError('nonfinite input')


def inventory_scarcity(current, same_season_history):
    h = tuple(same_season_history)
    finite(current, *h)
    if not h or current < 0 or min(h) < 0:
        raise ValueError('invalid inventory')
    return (sum(x > current for x in h) + 0.5 * sum(x == current for x in h)) / len(h)


def equity_formation_return(returns):
    r = tuple(returns)
    finite(*r)
    if not r or min(r) < -1:
        raise ValueError('invalid simple returns')
    return math.prod(1 + x for x in r) - 1


def external_imbalance_proxy(assets, liabilities, gdp, foreign_currency_share):
    finite(assets, liabilities, gdp, foreign_currency_share)
    if min(assets, liabilities) < 0 or gdp <= 0 or not 0 <= foreign_currency_share <= 1:
        raise ValueError('invalid external balance sheet')
    return (liabilities - assets) / gdp * foreign_currency_share


def industry_lead_forecast(lagged_returns, coefficients, intercept=0.0):
    x, b = tuple(lagged_returns), tuple(coefficients)
    finite(*x, *b, intercept)
    if not x or len(x) != len(b):
        raise ValueError('dimension mismatch')
    return math.fsum([intercept, *(v * w for v, w in zip(x, b))])


def term_spread_probit(y10, y3m, intercept, slope):
    # Yields must be in the units used to train slope, e.g. percentage points.
    finite(y10, y3m, intercept, slope)
    z = intercept + slope * (y10 - y3m)
    return 0.5 * math.erfc(-z / math.sqrt(2))


class SyntheticTests(unittest.TestCase):
    def test_01(self): self.assertEqual(inventory_scarcity(1, [2, 3]), 1)
    def test_02(self): self.assertEqual(inventory_scarcity(2, [1, 2, 3]), .5)
    def test_03(self): self.assertEqual(inventory_scarcity(4, [1, 2]), 0)
    def test_04(self):
        with self.assertRaises(ValueError): inventory_scarcity(-1, [1])
    def test_05(self): self.assertAlmostEqual(equity_formation_return([.1, -.1]), -.01)
    def test_06(self): self.assertEqual(equity_formation_return([-1, .2]), -1)
    def test_07(self):
        with self.assertRaises(ValueError): equity_formation_return([])
    def test_08(self):
        with self.assertRaises(ValueError): equity_formation_return([-1.1])
    def test_09(self): self.assertAlmostEqual(external_imbalance_proxy(50, 100, 100, .6), .3)
    def test_10(self): self.assertAlmostEqual(external_imbalance_proxy(100, 50, 100, .6), -.3)
    def test_11(self):
        with self.assertRaises(ValueError): external_imbalance_proxy(1, 2, 0, .5)
    def test_12(self):
        with self.assertRaises(ValueError): external_imbalance_proxy(1, 2, 3, 1.1)
    def test_13(self): self.assertAlmostEqual(industry_lead_forecast([.1, -.2], [.5, .2], .01), .02)
    def test_14(self): self.assertEqual(industry_lead_forecast([0], [1], .02), .02)
    def test_15(self):
        with self.assertRaises(ValueError): industry_lead_forecast([1], [1, 2])
    def test_16(self):
        with self.assertRaises(ValueError): industry_lead_forecast([math.nan], [1])
    def test_17(self): self.assertEqual(term_spread_probit(3, 3, 0, -1), .5)
    def test_18(self): self.assertGreater(term_spread_probit(3, 4, 0, -1), .5)
    def test_19(self): self.assertLess(term_spread_probit(4, 3, 0, -1), .5)
    def test_20(self):
        with self.assertRaises(ValueError): term_spread_probit(math.inf, 3, 0, -1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
