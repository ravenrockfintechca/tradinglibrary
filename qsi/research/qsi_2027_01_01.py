"""QSI-341..345: research proxies, not production trading or paper replication."""
import math
import unittest


def finite(x):
    x = float(x)
    if not math.isfinite(x):
        raise ValueError('nonfinite input')
    return x


def cp_rollover_gap(maturing, new_issue, liquidity):
    m, n, l = map(finite, (maturing, new_issue, liquidity))
    if min(m, n, l) < 0:
        raise ValueError('negative amounts')
    return max(m - n - l, 0.0)


def tender_premium(offer, prior_dirty):
    o, p = map(finite, (offer, prior_dirty))
    if min(o, p) <= 0:
        raise ValueError('nonpositive price')
    return o / p - 1


def bond_short_intensity(short_face, outstanding):
    s, o = map(finite, (short_face, outstanding))
    if s < 0 or o <= 0:
        raise ValueError('invalid face amounts')
    return s / o


def trade_credit_change(ar_now, ar_prev, assets_prev):
    a, b, c = map(finite, (ar_now, ar_prev, assets_prev))
    if min(a, b) < 0 or c <= 0:
        raise ValueError('invalid balances')
    return (a - b) / c


def freight_access_basis(charter, ffa):
    c, f = map(finite, (charter, ffa))
    if min(c, f) <= 0:
        raise ValueError('nonpositive rates')
    return c - f


class ResearchTests(unittest.TestCase):
    def test_cp_gap(self): self.assertEqual(cp_rollover_gap(100, 60, 10), 30)
    def test_cp_full(self): self.assertEqual(cp_rollover_gap(100, 100, 0), 0)
    def test_cp_surplus(self): self.assertEqual(cp_rollover_gap(10, 20, 0), 0)
    def test_cp_negative(self): self.assertRaises(ValueError, cp_rollover_gap, -1, 0, 0)
    def test_cp_nan(self): self.assertRaises(ValueError, cp_rollover_gap, math.nan, 0, 0)
    def test_tender_positive(self): self.assertAlmostEqual(tender_premium(105, 100), .05)
    def test_tender_negative(self): self.assertAlmostEqual(tender_premium(95, 100), -.05)
    def test_tender_equal(self): self.assertEqual(tender_premium(100, 100), 0)
    def test_tender_zero(self): self.assertRaises(ValueError, tender_premium, 100, 0)
    def test_tender_inf(self): self.assertRaises(ValueError, tender_premium, math.inf, 100)
    def test_short_ratio(self): self.assertAlmostEqual(bond_short_intensity(3, 100), .03)
    def test_short_zero(self): self.assertEqual(bond_short_intensity(0, 100), 0)
    def test_short_repeat(self): self.assertEqual(bond_short_intensity(150, 100), 1.5)
    def test_short_negative(self): self.assertRaises(ValueError, bond_short_intensity, -1, 100)
    def test_short_invalid(self): self.assertRaises(ValueError, bond_short_intensity, 1, 0)
    def test_credit_up(self): self.assertAlmostEqual(trade_credit_change(30, 20, 100), .1)
    def test_credit_down(self): self.assertAlmostEqual(trade_credit_change(20, 30, 100), -.1)
    def test_credit_flat(self): self.assertEqual(trade_credit_change(20, 20, 100), 0)
    def test_credit_zero_assets(self): self.assertRaises(ValueError, trade_credit_change, 1, 1, 0)
    def test_credit_nan(self): self.assertRaises(ValueError, trade_credit_change, 1, math.nan, 1)
    def test_freight_positive(self): self.assertEqual(freight_access_basis(18000, 15000), 3000)
    def test_freight_negative(self): self.assertEqual(freight_access_basis(12000, 15000), -3000)
    def test_freight_flat(self): self.assertEqual(freight_access_basis(15000, 15000), 0)
    def test_freight_zero(self): self.assertRaises(ValueError, freight_access_basis, 0, 15000)
    def test_freight_inf(self): self.assertRaises(ValueError, freight_access_basis, 1, math.inf)


if __name__ == '__main__':
    unittest.main(verbosity=2)
