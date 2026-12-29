"""Independent research proxies. No orders, data retrieval or production hooks."""
import math
import unittest


def finite(x):
    x = float(x)
    if not math.isfinite(x):
        raise ValueError('nonfinite input')
    return x


def basket_overlap(holdings, basket):
    h, b = [dict((k, finite(v)) for k, v in x.items()) for x in (holdings, basket)]
    if not h or not b or min(list(h.values()) + list(b.values())) < 0:
        raise ValueError('invalid weights')
    sh, sb = math.fsum(h.values()), math.fsum(b.values())
    if min(sh, sb) <= 0:
        raise ValueError('zero weights')
    return math.fsum(min(v/sh, b.get(k, 0)/sb) for k, v in h.items())


def tax_loss_pv(loss, current_rate, future_rate, discount, usable, cost):
    l, a, b, d, u, c = map(finite, (loss, current_rate, future_rate, discount, usable, cost))
    if min(l, c) < 0 or not all(0 <= x <= 1 for x in (a, b, d, u)):
        raise ValueError('invalid scenario')
    return finite(l*u*(a-d*b)-c)


def surrender_cash_gap(exposure, rate, liquid_cash):
    e, r, c = map(finite, (exposure, rate, liquid_cash))
    if min(e, c) < 0 or not 0 <= r <= 1:
        raise ValueError('invalid scenario')
    return finite(max(e*r-c, 0))


def index_lag_principal_gap(face, ref_a, base_a, ref_b, base_b):
    f, a, b, c, d = map(finite, (face, ref_a, base_a, ref_b, base_b))
    if f < 0 or min(a, b, c, d) <= 0:
        raise ValueError('invalid index inputs')
    return finite(f*(a/b-c/d))


def msr_prepay_loss(value, delta_pp, sensitivity):
    v, d, s = map(finite, (value, delta_pp, sensitivity))
    if min(v, d, s) < 0 or d*s > 1:
        raise ValueError('outside linear stress domain')
    return finite(v*d*s)


class ResearchTests(unittest.TestCase):
    def test_basket_same(self): self.assertAlmostEqual(basket_overlap({'a': 2}, {'a': 9}), 1)
    def test_basket_disjoint(self): self.assertEqual(basket_overlap({'a': 1}, {'b': 1}), 0)
    def test_basket_partial(self): self.assertAlmostEqual(basket_overlap({'a': 1, 'b': 3}, {'a': 1}), .25)
    def test_basket_zero(self): self.assertRaises(ValueError, basket_overlap, {'a': 0}, {'a': 1})
    def test_basket_negative(self): self.assertRaises(ValueError, basket_overlap, {'a': -1}, {'a': 1})
    def test_tax_positive(self): self.assertAlmostEqual(tax_loss_pv(1000, .3, .2, .9, 1, 10), 110)
    def test_tax_no_deferral(self): self.assertAlmostEqual(tax_loss_pv(1000, .2, .2, 1, 1, 10), -10)
    def test_tax_unused(self): self.assertEqual(tax_loss_pv(1000, .3, .2, .9, 0, 5), -5)
    def test_tax_rate(self): self.assertRaises(ValueError, tax_loss_pv, 1000, 2, .2, .9, 1, 0)
    def test_tax_nan(self): self.assertRaises(ValueError, tax_loss_pv, float('nan'), .3, .2, .9, 1, 0)
    def test_surrender_gap(self): self.assertEqual(surrender_cash_gap(100, .2, 5), 15)
    def test_surrender_covered(self): self.assertEqual(surrender_cash_gap(100, .2, 25), 0)
    def test_surrender_full(self): self.assertEqual(surrender_cash_gap(100, 1, 0), 100)
    def test_surrender_rate(self): self.assertRaises(ValueError, surrender_cash_gap, 100, 1.1, 0)
    def test_surrender_cash(self): self.assertRaises(ValueError, surrender_cash_gap, 100, .2, -1)
    def test_lag_positive(self): self.assertAlmostEqual(index_lag_principal_gap(100, 105, 100, 102, 100), 3)
    def test_lag_negative(self): self.assertAlmostEqual(index_lag_principal_gap(100, 102, 100, 105, 100), -3)
    def test_lag_equal(self): self.assertEqual(index_lag_principal_gap(100, 110, 100, 220, 200), 0)
    def test_lag_zero_base(self): self.assertRaises(ValueError, index_lag_principal_gap, 100, 105, 0, 102, 100)
    def test_lag_negative_face(self): self.assertRaises(ValueError, index_lag_principal_gap, -100, 105, 100, 102, 100)
    def test_msr_loss(self): self.assertAlmostEqual(msr_prepay_loss(100, 2, .04), 8)
    def test_msr_zero(self): self.assertEqual(msr_prepay_loss(100, 0, .04), 0)
    def test_msr_limit(self): self.assertEqual(msr_prepay_loss(100, 25, .04), 100)
    def test_msr_overflow_domain(self): self.assertRaises(ValueError, msr_prepay_loss, 100, 26, .04)
    def test_msr_negative(self): self.assertRaises(ValueError, msr_prepay_loss, 100, -1, .04)


if __name__ == '__main__':
    unittest.main()
