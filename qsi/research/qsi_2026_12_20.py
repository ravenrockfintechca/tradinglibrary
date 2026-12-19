"""QSI-281..285: independent research primitives; no market data or trading."""
import math
import statistics
import unittest


def finite(x):
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        raise ValueError('numeric input required')
    x = float(x)
    if not math.isfinite(x):
        raise ValueError('finite input required')
    return x


def payment_delay_surprise(current, history):
    """Days past contractual due date; negative values mean early payment."""
    v = [finite(x) for x in history]
    if not v:
        raise ValueError('historical observations required')
    return finite(finite(current) - statistics.median(v))


def advance_receipts_change(current, previous, lagged_assets):
    c, p, a = map(finite, (current, previous, lagged_assets))
    if min(c, p) < 0 or a <= 0:
        raise ValueError('invalid balances or assets')
    return finite((c-p)/a)


def disagreement_conditioned_score(macro_beta, dispersion, training_median):
    """Research proxy: negative beta score only above historical median."""
    b, d, m = map(finite, (macro_beta, dispersion, training_median))
    if min(d, m) < 0:
        raise ValueError('nonnegative dispersion required')
    return -b if d > m else 0.0


def brand_capital_step(previous_stock, advertising, depreciation):
    k, a, d = map(finite, (previous_stock, advertising, depreciation))
    if min(k, a) < 0 or not 0 <= d <= 1:
        raise ValueError('invalid capital inputs')
    return finite((1-d)*k+a)


def fx_session_short_return(entry_bid, exit_ask, extra_cost=0):
    """Short home currency, quote units per home unit; unlevered notional P&L."""
    b, a, c = map(finite, (entry_bid, exit_ask, extra_cost))
    if min(b, a) <= 0 or c < 0:
        raise ValueError('invalid quotes or cost')
    return finite((b-a-c)/b)


class Tests(unittest.TestCase):
    def test_payment_positive(self): self.assertEqual(payment_delay_surprise(12,[2,4,6]),8)
    def test_payment_negative(self): self.assertEqual(payment_delay_surprise(-2,[0,2]),-3)
    def test_payment_zero(self): self.assertEqual(payment_delay_surprise(4,[2,4,6]),0)
    def test_payment_empty(self): self.assertRaises(ValueError,payment_delay_surprise,1,[])
    def test_payment_nan(self): self.assertRaises(ValueError,payment_delay_surprise,1,[math.nan])
    def test_receipts_positive(self): self.assertAlmostEqual(advance_receipts_change(15,10,100),.05)
    def test_receipts_negative(self): self.assertAlmostEqual(advance_receipts_change(5,10,100),-.05)
    def test_receipts_zero(self): self.assertEqual(advance_receipts_change(0,0,100),0)
    def test_receipts_balance(self): self.assertRaises(ValueError,advance_receipts_change,-1,0,100)
    def test_receipts_assets(self): self.assertRaises(ValueError,advance_receipts_change,1,0,0)
    def test_disagree_high(self): self.assertEqual(disagreement_conditioned_score(2,3,2),-2)
    def test_disagree_negative_beta(self): self.assertEqual(disagreement_conditioned_score(-2,3,2),2)
    def test_disagree_equal(self): self.assertEqual(disagreement_conditioned_score(2,2,2),0)
    def test_disagree_low(self): self.assertEqual(disagreement_conditioned_score(2,1,2),0)
    def test_disagree_invalid(self): self.assertRaises(ValueError,disagreement_conditioned_score,2,-1,2)
    def test_brand_stock(self): self.assertEqual(brand_capital_step(100,20,.1),110)
    def test_brand_full_depreciation(self): self.assertEqual(brand_capital_step(100,20,1),20)
    def test_brand_no_depreciation(self): self.assertEqual(brand_capital_step(100,20,0),120)
    def test_brand_invalid(self): self.assertRaises(ValueError,brand_capital_step,100,20,1.1)
    def test_brand_negative(self): self.assertRaises(ValueError,brand_capital_step,100,-1,.1)
    def test_fx_gain(self): self.assertAlmostEqual(fx_session_short_return(100,98,1),.01)
    def test_fx_loss(self): self.assertAlmostEqual(fx_session_short_return(100,101,1),-.02)
    def test_fx_flat(self): self.assertEqual(fx_session_short_return(100,100),0)
    def test_fx_invalid_quote(self): self.assertRaises(ValueError,fx_session_short_return,0,1)
    def test_fx_invalid_cost(self): self.assertRaises(ValueError,fx_session_short_return,100,99,-1)


if __name__ == '__main__':
    unittest.main()
