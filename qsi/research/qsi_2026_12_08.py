"""Research primitives only; decimal returns/rates; no market data or orders."""
import math
import statistics
import unittest


def finite(*xs):
    if not all(math.isfinite(x) for x in xs):
        raise ValueError('nonfinite input')


def treasury_premium_bp(swapped_foreign_yield, treasury_yield):
    finite(swapped_foreign_yield, treasury_yield)
    return 10000 * (swapped_foreign_yield - treasury_yield)


def fx_relative_spread_bp(bid, ask):
    finite(bid, ask)
    if not 0 < bid <= ask:
        raise ValueError('invalid quote')
    return 10000 * (ask - bid) / ((ask + bid) / 2)


def investment_goods_factor(investment_return, consumption_return):
    finite(investment_return, consumption_return)
    return investment_return - consumption_return


def implied_vol_of_vol(iv_history):
    x = tuple(iv_history)
    finite(*x)
    if len(x) < 2 or min(x) < 0:
        raise ValueError('invalid IV history')
    return statistics.stdev(x)


def long_growth_optimism(forecast, peer_median):
    finite(forecast, peer_median)
    return forecast - peer_median


class Tests(unittest.TestCase):
    def test_treasury_positive(self): self.assertAlmostEqual(treasury_premium_bp(.042, .04), 20)
    def test_treasury_negative(self): self.assertAlmostEqual(treasury_premium_bp(.039, .04), -10)
    def test_treasury_zero(self): self.assertEqual(treasury_premium_bp(-.01, -.01), 0)
    def test_treasury_nan(self):
        with self.assertRaises(ValueError): treasury_premium_bp(math.nan, 0)
    def test_fx_normal(self): self.assertAlmostEqual(fx_relative_spread_bp(99, 101), 200)
    def test_fx_zero(self): self.assertEqual(fx_relative_spread_bp(1, 1), 0)
    def test_fx_crossed(self):
        with self.assertRaises(ValueError): fx_relative_spread_bp(2, 1)
    def test_fx_invalid(self):
        with self.assertRaises(ValueError): fx_relative_spread_bp(0, 1)
    def test_ist_positive(self): self.assertAlmostEqual(investment_goods_factor(.08, .03), .05)
    def test_ist_negative(self): self.assertAlmostEqual(investment_goods_factor(-.03, .01), -.04)
    def test_ist_zero(self): self.assertEqual(investment_goods_factor(.02, .02), 0)
    def test_ist_inf(self):
        with self.assertRaises(ValueError): investment_goods_factor(math.inf, 0)
    def test_vov_normal(self): self.assertAlmostEqual(implied_vol_of_vol([.1,.2,.3]), .1)
    def test_vov_constant(self): self.assertEqual(implied_vol_of_vol([.2,.2]), 0)
    def test_vov_short(self):
        with self.assertRaises(ValueError): implied_vol_of_vol([.2])
    def test_vov_negative(self):
        with self.assertRaises(ValueError): implied_vol_of_vol([-.1,.2])
    def test_growth_positive(self): self.assertAlmostEqual(long_growth_optimism(.15,.08), .07)
    def test_growth_negative(self): self.assertAlmostEqual(long_growth_optimism(-.02,.04), -.06)
    def test_growth_zero(self): self.assertEqual(long_growth_optimism(.1,.1), 0)
    def test_growth_nan(self):
        with self.assertRaises(ValueError): long_growth_optimism(0,math.nan)


if __name__ == '__main__':
    unittest.main(verbosity=2)
