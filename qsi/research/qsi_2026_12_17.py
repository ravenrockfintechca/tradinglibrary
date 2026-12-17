"""QSI-266..270: synthetic research primitives, not trading or paper replication."""
import math
import unittest


def finite(x):
    if type(x) not in (int, float) or not math.isfinite(x):
        raise ValueError('finite numeric input required')
    return float(x)


def positive(x):
    x = finite(x)
    if x <= 0:
        raise ValueError('positive input required')
    return x


def residual_coskewness(residuals, market):
    if len(residuals) != len(market) or len(market) < 3:
        raise ValueError('aligned samples required')
    e, m = [list(map(finite, v)) for v in (residuals, market)]
    n = len(m)
    em, mm = math.fsum(e)/n, math.fsum(m)/n
    e, m = [x-em for x in e], [x-mm for x in m]
    se = math.sqrt(math.fsum(x*x for x in e)/n)
    vm = math.fsum(x*x for x in m)/n
    return finite(math.fsum(x*y*y for x,y in zip(e,m))/n/positive(se)/positive(vm))


def rd_market_yield(rd_expense, equity_value):
    rd = finite(rd_expense)
    if rd < 0:
        raise ValueError('negative R&D')
    return finite(rd/positive(equity_value))


def dealer_axe_imbalance(buy_notional, sell_notional):
    b, s = map(finite, (buy_notional, sell_notional))
    if min(b,s) < 0:
        raise ValueError('negative interest')
    return finite((b-s)/positive(b+s))


def segment_excess_value(firm_value, segment_sales, peer_multiples):
    if len(segment_sales) != len(peer_multiples) or not segment_sales:
        raise ValueError('aligned segments required')
    imputed = math.fsum(positive(s)*positive(m) for s,m in zip(segment_sales,peer_multiples))
    return finite(math.log(positive(firm_value))-math.log(positive(imputed)))


def bdi_log_growth(current, lagged):
    return finite(math.log(positive(current))-math.log(positive(lagged)))


class Tests(unittest.TestCase):
    def test_coskew_positive(self): self.assertAlmostEqual(residual_coskewness([1,-2,1],[-1,0,1]), 1/math.sqrt(2))
    def test_coskew_negative(self): self.assertAlmostEqual(residual_coskewness([-1,2,-1],[-1,0,1]), -1/math.sqrt(2))
    def test_coskew_zero(self): self.assertAlmostEqual(residual_coskewness([-1,0,1],[-1,0,1]), 0)
    def test_coskew_constant(self): self.assertRaises(ValueError,residual_coskewness,[1,1,1],[1,2,3])
    def test_coskew_alignment(self): self.assertRaises(ValueError,residual_coskewness,[1,2],[1,2,3])
    def test_rd_normal(self): self.assertAlmostEqual(rd_market_yield(25,100), .25)
    def test_rd_zero(self): self.assertEqual(rd_market_yield(0,100),0)
    def test_rd_negative(self): self.assertRaises(ValueError,rd_market_yield,-1,100)
    def test_rd_denominator(self): self.assertRaises(ValueError,rd_market_yield,1,0)
    def test_rd_nan(self): self.assertRaises(ValueError,rd_market_yield,float('nan'),100)
    def test_axe_buy(self): self.assertEqual(dealer_axe_imbalance(3,1),.5)
    def test_axe_sell(self): self.assertEqual(dealer_axe_imbalance(1,3),-.5)
    def test_axe_balanced(self): self.assertEqual(dealer_axe_imbalance(1,1),0)
    def test_axe_empty(self): self.assertRaises(ValueError,dealer_axe_imbalance,0,0)
    def test_axe_negative(self): self.assertRaises(ValueError,dealer_axe_imbalance,-1,3)
    def test_segment_discount(self): self.assertAlmostEqual(segment_excess_value(80,[20,30],[2,2]),math.log(.8))
    def test_segment_par(self): self.assertAlmostEqual(segment_excess_value(100,[20,30],[2,2]),0)
    def test_segment_premium(self): self.assertAlmostEqual(segment_excess_value(120,[20,30],[2,2]),math.log(1.2))
    def test_segment_mismatch(self): self.assertRaises(ValueError,segment_excess_value,100,[20,30],[2])
    def test_segment_negative(self): self.assertRaises(ValueError,segment_excess_value,100,[20,-30],[2,2])
    def test_bdi_up(self): self.assertAlmostEqual(bdi_log_growth(110,100),math.log(1.1))
    def test_bdi_down(self): self.assertAlmostEqual(bdi_log_growth(90,100),math.log(.9))
    def test_bdi_flat(self): self.assertEqual(bdi_log_growth(100,100),0)
    def test_bdi_zero(self): self.assertRaises(ValueError,bdi_log_growth,100,0)
    def test_bdi_inf(self): self.assertRaises(ValueError,bdi_log_growth,float('inf'),100)


if __name__ == '__main__':
    unittest.main()
