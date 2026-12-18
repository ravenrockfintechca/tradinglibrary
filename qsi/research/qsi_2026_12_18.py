"""QSI 271-275: research primitives, not trading signals or paper replication."""
import math
import unittest


def finite(x):
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        raise ValueError("numeric input required")
    try:
        x = float(x)
    except OverflowError as exc:
        raise ValueError("out of range") from exc
    if not math.isfinite(x):
        raise ValueError("finite input required")
    return x


def leveraged_rebalance(nav, leverage, underlying_return, close_cash_flow=0):
    """Signed notional trade, ideal linear exposure, cash flow at close."""
    a, l, r, f = map(finite, (nav, leverage, underlying_return, close_cash_flow))
    if a <= 0 or r < -1 or a * (1 + l*r) <= 0 or a * (1 + l*r) + f <= 0:
        raise ValueError("invalid or insolvent fund state")
    return finite(l * ((l-1)*a*r + f))


def tax_loss_intensity(loss_carryforward, total_assets):
    """Gross disclosed loss carryforward, not the deferred tax asset."""
    n, a = map(finite, (loss_carryforward, total_assets))
    if n < 0 or a <= 0:
        raise ValueError("invalid tax loss or assets")
    return finite(n/a)


def lobbying_intensity(expense, equity_value):
    """Proposed lagged spending-to-market-value proxy."""
    e, v = map(finite, (expense, equity_value))
    if e < 0 or v <= 0:
        raise ValueError("invalid spending or equity value")
    return finite(e/v)


def fx_correlation_dispersion(pair_correlations):
    """Population SD of distinct pair correlations, supplied externally."""
    if not isinstance(pair_correlations, (list, tuple)) or len(pair_correlations) < 3:
        raise ValueError("at least three pairs required")
    v = [finite(x) for x in pair_correlations]
    if any(abs(x) > 1 for x in v):
        raise ValueError("correlations outside [-1, 1]")
    m = math.fsum(v)/len(v)
    return math.sqrt(math.fsum((x-m)**2 for x in v)/len(v))


def forecast_cold_tail(forecast_temp, training_forecasts):
    """Empirical lower-tail CDF, matched season and forecast horizon."""
    t = finite(forecast_temp)
    if not isinstance(training_forecasts, (list, tuple)) or not training_forecasts:
        raise ValueError("nonempty training sample required")
    v = [finite(x) for x in training_forecasts]
    return sum(x <= t for x in v)/len(v)


class ResearchTests(unittest.TestCase):
    def test_etf_long(self): self.assertAlmostEqual(leveraged_rebalance(100, 2, .03), 6)
    def test_etf_inverse(self): self.assertAlmostEqual(leveraged_rebalance(100, -2, .03), 18)
    def test_etf_flow(self): self.assertAlmostEqual(leveraged_rebalance(100, 2, .03, -3), 0)
    def test_etf_unlevered(self): self.assertEqual(leveraged_rebalance(100, 1, .03), 0)
    def test_etf_insolvent(self):
        with self.assertRaises(ValueError): leveraged_rebalance(100, 3, -.5)
    def test_tax_positive(self): self.assertAlmostEqual(tax_loss_intensity(30, 100), .3)
    def test_tax_zero(self): self.assertEqual(tax_loss_intensity(0, 100), 0)
    def test_tax_above_assets(self): self.assertEqual(tax_loss_intensity(200, 100), 2)
    def test_tax_negative(self):
        with self.assertRaises(ValueError): tax_loss_intensity(-1, 100)
    def test_tax_nan(self):
        with self.assertRaises(ValueError): tax_loss_intensity(1, float('nan'))
    def test_lobby_positive(self): self.assertAlmostEqual(lobbying_intensity(2, 100), .02)
    def test_lobby_zero(self): self.assertEqual(lobbying_intensity(0, 100), 0)
    def test_lobby_scale(self): self.assertEqual(lobbying_intensity(2, 100), lobbying_intensity(20, 1000))
    def test_lobby_invalid(self):
        with self.assertRaises(ValueError): lobbying_intensity(2, 0)
    def test_lobby_negative(self):
        with self.assertRaises(ValueError): lobbying_intensity(-2, 100)
    def test_fx_equal(self): self.assertAlmostEqual(fx_correlation_dispersion([.5, .5, .5]), 0)
    def test_fx_sd(self): self.assertAlmostEqual(fx_correlation_dispersion([-.5, 0, .5]), math.sqrt(1/6))
    def test_fx_permute(self): self.assertEqual(fx_correlation_dispersion([-.5, 0, .5]), fx_correlation_dispersion([.5, -.5, 0]))
    def test_fx_range(self):
        with self.assertRaises(ValueError): fx_correlation_dispersion([0, 0, 1.1])
    def test_fx_short(self):
        with self.assertRaises(ValueError): fx_correlation_dispersion([0, 0])
    def test_cold_tail(self): self.assertEqual(forecast_cold_tail(-5, list(range(-5, 5))), .1)
    def test_cold_below(self): self.assertEqual(forecast_cold_tail(-10, [0, 1, 2]), 0)
    def test_cold_above(self): self.assertEqual(forecast_cold_tail(10, [0, 1, 2]), 1)
    def test_cold_ties(self): self.assertEqual(forecast_cold_tail(0, [0, 0, 1, 2]), .5)
    def test_cold_empty(self):
        with self.assertRaises(ValueError): forecast_cold_tail(0, [])


if __name__ == '__main__':
    unittest.main()
