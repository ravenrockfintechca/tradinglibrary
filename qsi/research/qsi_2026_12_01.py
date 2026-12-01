import math
import unittest


def finite(*xs):
    if not all(math.isfinite(x) for x in xs):
        raise ValueError('nonfinite input')


def net_payout_yield(dividends, repurchases, issuance, market_cap):
    finite(dividends, repurchases, issuance, market_cap)
    if min(dividends, repurchases, issuance) < 0 or market_cap <= 0:
        raise ValueError('invalid cash flow or market cap')
    return (dividends + repurchases - issuance) / market_cap


def equity_issue_share(equity, debt):
    finite(equity, debt)
    if min(equity, debt) < 0 or equity + debt <= 0:
        raise ValueError('invalid gross issuance')
    return equity / (equity + debt)


def dollar_carry_signal(spots, forwards):
    s, f = tuple(spots), tuple(forwards)
    finite(*s, *f)
    if not s or len(s) != len(f) or min(s + f) <= 0:
        raise ValueError('invalid paired FX quotes')
    return math.fsum(math.log(a) - math.log(b) for a, b in zip(s, f)) / len(s)


def announcement_weight(is_scheduled, event_weight, normal_weight):
    finite(event_weight, normal_weight)
    if type(is_scheduled) is not bool or not all(0 <= x <= 1 for x in (event_weight, normal_weight)):
        raise ValueError('invalid event flag or weight')
    return event_weight if is_scheduled else normal_weight


def fx_vol_insurance_cost(implied_vol, expected_realized_vol):
    finite(implied_vol, expected_realized_vol)
    if min(implied_vol, expected_realized_vol) < 0:
        raise ValueError('volatility cannot be negative')
    return implied_vol - expected_realized_vol


class Tests(unittest.TestCase):
    def test_payout_positive(self): self.assertAlmostEqual(net_payout_yield(3, 5, 2, 100), .06)
    def test_payout_negative(self): self.assertAlmostEqual(net_payout_yield(0, 1, 4, 100), -.03)
    def test_payout_zero_cap(self): self.assertRaises(ValueError, net_payout_yield, 1, 2, 3, 0)
    def test_payout_nan(self): self.assertRaises(ValueError, net_payout_yield, math.nan, 2, 3, 100)
    def test_issue_share(self): self.assertAlmostEqual(equity_issue_share(20, 80), .2)
    def test_issue_all_debt(self): self.assertEqual(equity_issue_share(0, 80), 0)
    def test_issue_zero(self): self.assertRaises(ValueError, equity_issue_share, 0, 0)
    def test_issue_negative(self): self.assertRaises(ValueError, equity_issue_share, -1, 2)
    def test_dollar_positive(self): self.assertAlmostEqual(dollar_carry_signal([1.1, 2.2], [1, 2]), math.log(1.1))
    def test_dollar_negative(self): self.assertLess(dollar_carry_signal([1], [1.1]), 0)
    def test_dollar_length(self): self.assertRaises(ValueError, dollar_carry_signal, [1, 2], [1])
    def test_dollar_zero(self): self.assertRaises(ValueError, dollar_carry_signal, [0], [1])
    def test_event(self): self.assertEqual(announcement_weight(True, .8, .2), .8)
    def test_normal(self): self.assertEqual(announcement_weight(False, .8, .2), .2)
    def test_event_bad_flag(self): self.assertRaises(ValueError, announcement_weight, 1, .8, .2)
    def test_event_bad_weight(self): self.assertRaises(ValueError, announcement_weight, True, 1.1, .2)
    def test_vol_positive(self): self.assertAlmostEqual(fx_vol_insurance_cost(.15, .1), .05)
    def test_vol_negative(self): self.assertAlmostEqual(fx_vol_insurance_cost(.1, .15), -.05)
    def test_vol_negative_input(self): self.assertRaises(ValueError, fx_vol_insurance_cost, -.1, .2)
    def test_vol_inf(self): self.assertRaises(ValueError, fx_vol_insurance_cost, math.inf, .2)


if __name__ == '__main__':
    unittest.main(verbosity=2)
