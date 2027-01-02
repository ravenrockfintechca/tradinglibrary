"""Research proxies only; no market data, orders or deployment."""
import math
import unittest


def finite(*values):
    v = tuple(float(x) for x in values)
    if not all(map(math.isfinite, v)):
        raise ValueError('nonfinite input')
    return v


def pe_discount(price, adjusted_nav):
    p, n = finite(price, adjusted_nav)
    if p < 0 or n <= 0:
        raise ValueError('invalid price or NAV')
    return finite(1 - p/n)[0]


def aircraft_redeployability(weights, operator_counts):
    w, c = finite(*weights), finite(*operator_counts)
    if not w or len(w) != len(c) or min(w+c) < 0 or not all(x.is_integer() for x in c) or max(w) <= 0:
        raise ValueError('invalid basket')
    w = [x/max(w) for x in w]
    total = math.fsum(w)
    return finite(math.fsum(a/total*b for a,b in zip(w,c)))[0]


def disclosure_cost_did(treated_pre, treated_post, control_pre, control_post):
    a,b,c,d = finite(treated_pre, treated_post, control_pre, control_post)
    if min(a,b,c,d) < 0:
        raise ValueError('negative cost')
    return finite((b-a)-(d-c))[0]


def loan_floor_cashflow(notional, reference, floor, spread, year_fraction):
    n,r,f,s,t = finite(notional, reference, floor, spread, year_fraction)
    if min(n,t) < 0:
        raise ValueError('invalid notional or accrual')
    return finite(n*max(f-r,0)*t)[0], finite(n*(max(r,f)+s)*t)[0]


def reserve_fx_residual(prior_usd, current_usd, fx_return):
    a,b,r = finite(prior_usd, current_usd, fx_return)
    if min(a,b) < 0 or r <= -1:
        raise ValueError('invalid balances or FX return')
    return finite(b-a*(1+r))[0]


class Tests(unittest.TestCase):
    def test_pe_discount(self): self.assertAlmostEqual(pe_discount(80,100), .2)
    def test_pe_premium(self): self.assertAlmostEqual(pe_discount(120,100), -.2)
    def test_pe_zero(self): self.assertEqual(pe_discount(0,100), 1)
    def test_pe_invalid(self): self.assertRaises(ValueError, pe_discount, 1,0)
    def test_pe_nan(self): self.assertRaises(ValueError, pe_discount, math.nan,100)
    def test_air_weighted(self): self.assertAlmostEqual(aircraft_redeployability([3,1],[20,4]),16)
    def test_air_scale(self): self.assertEqual(aircraft_redeployability([30,10],[20,4]),16)
    def test_air_zero(self): self.assertRaises(ValueError, aircraft_redeployability,[0],[1])
    def test_air_alignment(self): self.assertRaises(ValueError, aircraft_redeployability,[1,2],[3])
    def test_air_count(self): self.assertRaises(ValueError, aircraft_redeployability,[1],[2.5])
    def test_fd_negative(self): self.assertEqual(disclosure_cost_did(10,6,8,7),-3)
    def test_fd_positive(self): self.assertEqual(disclosure_cost_did(10,9,8,5),2)
    def test_fd_zero(self): self.assertEqual(disclosure_cost_did(10,8,8,6),0)
    def test_fd_negative_cost(self): self.assertRaises(ValueError, disclosure_cost_did,-1,2,3,4)
    def test_fd_infinite(self): self.assertRaises(ValueError, disclosure_cost_did,1,2,3,math.inf)
    def test_loan_binding(self): self.assertAlmostEqual(loan_floor_cashflow(100,.01,.02,.03,.5)[0],.5)
    def test_loan_coupon(self): self.assertAlmostEqual(loan_floor_cashflow(100,.01,.02,.03,.5)[1],2.5)
    def test_loan_not_binding(self): self.assertEqual(loan_floor_cashflow(100,.03,.02,.03,.5)[0],0)
    def test_loan_negative_reference(self): self.assertAlmostEqual(loan_floor_cashflow(100,-.01,.01,.03,.5)[0],1)
    def test_loan_invalid(self): self.assertRaises(ValueError, loan_floor_cashflow,100,.01,.02,.03,-1)
    def test_reserve_fx_only(self): self.assertAlmostEqual(reserve_fx_residual(100,110,.1),0)
    def test_reserve_positive(self): self.assertAlmostEqual(reserve_fx_residual(100,115,.1),5)
    def test_reserve_negative(self): self.assertAlmostEqual(reserve_fx_residual(100,85,-.1),-5)
    def test_reserve_invalid(self): self.assertRaises(ValueError,reserve_fx_residual,100,0,-1)
    def test_reserve_nonfinite(self): self.assertRaises(ValueError,reserve_fx_residual,math.inf,100,0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
