"""QSI-201..205: simplified research primitives, not trading or paper replication."""
import math
import unittest
from collections import Counter


def finite(*values):
    if not all(math.isfinite(v) for v in values):
        raise ValueError('nonfinite input')


def filing_change(current, previous):
    """One minus cosine similarity of preprocessed token counts."""
    a, b = Counter(current), Counter(previous)
    if not a or not b:
        raise ValueError('missing filing tokens')
    dot = sum(n * b[k] for k, n in a.items())
    den = math.sqrt(sum(n*n for n in a.values()) * sum(n*n for n in b.values()))
    return max(0.0, min(1.0, 1 - dot / den))


def tax_expense_surprise(current, prior_year, lagged_assets):
    """Seasonal tax expense difference, scaled by positive lagged assets."""
    finite(current, prior_year, lagged_assets)
    if lagged_assets <= 0:
        raise ValueError('nonpositive assets')
    return (current - prior_year) / lagged_assets


def swap_spread_bp(swap_rate, treasury_yield):
    """Same-tenor annualized decimal rates, not executable package PnL."""
    finite(swap_rate, treasury_yield)
    return 10000 * (swap_rate - treasury_yield)


def rating_gap(notch_a, notch_b):
    """Absolute difference of pre-mapped ordinal ratings (0..20, AAA..C)."""
    if any(type(x) is not int or not 0 <= x <= 20 for x in (notch_a, notch_b)):
        raise ValueError('invalid or missing rating notch')
    return abs(notch_a - notch_b)


def sunshine_anomaly(cloud_fraction, seasonal_cloud_mean):
    """Pre-trade cloud fractions in [0,1]; positive means clearer than normal."""
    finite(cloud_fraction, seasonal_cloud_mean)
    if not all(0 <= x <= 1 for x in (cloud_fraction, seasonal_cloud_mean)):
        raise ValueError('invalid cloud fraction')
    return seasonal_cloud_mean - cloud_fraction


class TestPrimitives(unittest.TestCase):
    def test_filing_same(self): self.assertAlmostEqual(filing_change(['a','a','b'], ['a','a','b']), 0)
    def test_filing_disjoint(self): self.assertEqual(filing_change(['a'], ['b']), 1)
    def test_filing_partial(self): self.assertAlmostEqual(filing_change(['a','b'], ['a']), 1-1/math.sqrt(2))
    def test_filing_missing(self): self.assertRaises(ValueError, filing_change, [], ['a'])
    def test_tax_positive(self): self.assertAlmostEqual(tax_expense_surprise(12, 8, 100), .04)
    def test_tax_negative(self): self.assertAlmostEqual(tax_expense_surprise(-2, 8, 100), -.1)
    def test_tax_zero_assets(self): self.assertRaises(ValueError, tax_expense_surprise, 1, 2, 0)
    def test_tax_nan(self): self.assertRaises(ValueError, tax_expense_surprise, math.nan, 2, 3)
    def test_swap_negative(self): self.assertAlmostEqual(swap_spread_bp(.04, .045), -50)
    def test_swap_positive(self): self.assertAlmostEqual(swap_spread_bp(.05, .045), 50)
    def test_swap_zero(self): self.assertEqual(swap_spread_bp(-.01, -.01), 0)
    def test_swap_inf(self): self.assertRaises(ValueError, swap_spread_bp, math.inf, .01)
    def test_rating_equal(self): self.assertEqual(rating_gap(3, 3), 0)
    def test_rating_symmetric(self): self.assertEqual(rating_gap(5, 2), rating_gap(2, 5))
    def test_rating_boundary(self): self.assertEqual(rating_gap(0, 20), 20)
    def test_rating_missing(self): self.assertRaises(ValueError, rating_gap, None, 3)
    def test_sun_clear(self): self.assertAlmostEqual(sunshine_anomaly(.2, .6), .4)
    def test_sun_cloudy(self): self.assertAlmostEqual(sunshine_anomaly(.8, .6), -.2)
    def test_sun_invalid(self): self.assertRaises(ValueError, sunshine_anomaly, 1.1, .6)
    def test_sun_nan(self): self.assertRaises(ValueError, sunshine_anomaly, math.nan, .6)


if __name__ == '__main__':
    unittest.main(verbosity=2)
