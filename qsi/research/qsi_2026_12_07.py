"""QSI-216..220 research primitives. Synthetic tests only."""
import math
import unittest


def finite(*values):
    if not all(math.isfinite(v) for v in values):
        raise ValueError('nonfinite input')


def dividend_month_signal(month, historical_months):
    h = tuple(historical_months)
    if not h or any(type(m) is not int or not 1 <= m <= 12 for m in (month, *h)):
        raise ValueError('invalid months')
    return int(month in h)


def fed_funds_long_pnl(entry_price, settled_average_pct):
    finite(entry_price, settled_average_pct)
    return 4167 * (100 - settled_average_pct - entry_price)


def pin(alpha, mu, epsilon_buy, epsilon_sell):
    finite(alpha, mu, epsilon_buy, epsilon_sell)
    if not 0 <= alpha <= 1 or min(mu, epsilon_buy, epsilon_sell) < 0:
        raise ValueError('invalid parameters')
    informed = alpha * mu
    total = informed + epsilon_buy + epsilon_sell
    if total <= 0 or not math.isfinite(total):
        raise ValueError('invalid total intensity')
    return informed / total


def accounting_comparability(returns, ai, bi, aj, bj):
    r = tuple(returns)
    finite(*r, ai, bi, aj, bj)
    if not r:
        raise ValueError('missing common returns')
    return -math.fsum(abs((ai-aj)+(bi-bj)*x) for x in r)/len(r)


def covenant_yield_value_bp(protected_yield, matched_yield):
    finite(protected_yield, matched_yield)
    return 10000 * (matched_yield - protected_yield)


class Tests(unittest.TestCase):
    def test_div_yes(self): self.assertEqual(dividend_month_signal(3,[3,6,9,12]),1)
    def test_div_no(self): self.assertEqual(dividend_month_signal(2,[3,6,9,12]),0)
    def test_div_empty(self): self.assertRaises(ValueError,dividend_month_signal,3,[])
    def test_div_bad(self): self.assertRaises(ValueError,dividend_month_signal,13,[3])
    def test_fed_gain(self): self.assertAlmostEqual(fed_funds_long_pnl(95,4.9),416.7)
    def test_fed_loss(self): self.assertAlmostEqual(fed_funds_long_pnl(95,5.1),-416.7)
    def test_fed_flat(self): self.assertEqual(fed_funds_long_pnl(95,5),0)
    def test_fed_nan(self): self.assertRaises(ValueError,fed_funds_long_pnl,math.nan,5)
    def test_pin_value(self): self.assertAlmostEqual(pin(.2,100,40,40),.2)
    def test_pin_zero(self): self.assertEqual(pin(0,100,40,40),0)
    def test_pin_empty(self): self.assertRaises(ValueError,pin,0,0,0,0)
    def test_pin_bad(self): self.assertRaises(ValueError,pin,1.2,100,40,40)
    def test_comp_same(self): self.assertEqual(accounting_comparability([.1,-.1],0,1,0,1),0)
    def test_comp_gap(self): self.assertAlmostEqual(accounting_comparability([.1,-.1],0,1,0,2),-.1)
    def test_comp_empty(self): self.assertRaises(ValueError,accounting_comparability,[],0,1,0,2)
    def test_comp_bad(self): self.assertRaises(ValueError,accounting_comparability,[math.inf],0,1,0,2)
    def test_cov_positive(self): self.assertAlmostEqual(covenant_yield_value_bp(.05,.052),20)
    def test_cov_negative(self): self.assertAlmostEqual(covenant_yield_value_bp(.052,.05),-20)
    def test_cov_flat(self): self.assertEqual(covenant_yield_value_bp(.05,.05),0)
    def test_cov_bad(self): self.assertRaises(ValueError,covenant_yield_value_bp,math.nan,.05)


if __name__ == '__main__':
    unittest.main(verbosity=2)
