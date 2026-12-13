"""QSI-246..250. Research-only proxies; no market data or trading."""
import math
import unittest


def finite(x):
    if type(x) not in (int, float) or not math.isfinite(x):
        raise ValueError('finite real required')
    return float(x)


def positive(x):
    x = finite(x)
    if x <= 0:
        raise ValueError('positive required')
    return x


def demand_pressure(net_demand, residual_covariance, risk_loading):
    """One option's price pressure, covariance row in consistent hedge units."""
    if not 1 <= len(net_demand) == len(residual_covariance) <= 10000:
        raise ValueError('invalid vector lengths')
    k = positive(risk_loading)
    return finite(k * math.fsum(finite(q)*finite(c) for q,c in zip(net_demand,residual_covariance)))


def put_exercise_gap(spot, strike, continuation):
    """Intrinsic minus externally estimated continuation value, per unit."""
    s,k,c = positive(spot),positive(strike),finite(continuation)
    if c < 0 or c > k:
        raise ValueError('invalid continuation for nonnegative-rate put model')
    return finite(max(k-s,0.0)-c)


def cross_venue_edge(buy_ask, sell_bid, buy_fee, sell_fee, other_cost):
    """Net proportional edge, prices and other cost in same quote unit."""
    a,b = positive(buy_ask),positive(sell_bid)
    f,g,c = map(finite,(buy_fee,sell_fee,other_cost))
    if not (0 <= f < 1 and 0 <= g < 1 and c >= 0):
        raise ValueError('invalid costs')
    cost = positive(a*(1+f))
    return finite((b*(1-g)-c)/cost-1)


def amm_jump_lvr(reserve_x, reserve_y, new_price):
    """Fee-free constant-product pool; one external price jump, quote units."""
    x,y,p = map(positive,(reserve_x,reserve_y,new_price))
    ratio = positive(p*x/y)
    return finite(y*(math.sqrt(ratio)-1)**2)


def peg_band_edge(bid, ask, redeem_net, mint_cost):
    """Signed executable deviation from accessible all-in issuer band."""
    b,a,r,m = map(positive,(bid,ask,redeem_net,mint_cost))
    if b > a or r > m:
        raise ValueError('crossed quote or invalid band')
    if b > m:
        return finite(b-m)
    if a < r:
        return finite(a-r)
    return 0.0


class ResearchTests(unittest.TestCase):
    def test_demand_value(self): self.assertAlmostEqual(demand_pressure([2,-1],[.5,.2],2),1.6)
    def test_demand_zero(self): self.assertEqual(demand_pressure([0],[1],1),0)
    def test_demand_length(self): self.assertRaises(ValueError,demand_pressure,[1],[],1)
    def test_demand_nan(self): self.assertRaises(ValueError,demand_pressure,[float('nan')],[1],1)
    def test_put_positive(self): self.assertEqual(put_exercise_gap(80,100,18),2)
    def test_put_negative(self): self.assertEqual(put_exercise_gap(110,100,2),-2)
    def test_put_bad(self): self.assertRaises(ValueError,put_exercise_gap,80,100,-1)
    def test_put_bool(self): self.assertRaises(ValueError,put_exercise_gap,True,100,1)
    def test_cross_value(self): self.assertAlmostEqual(cross_venue_edge(100,110,0,0,2),.08)
    def test_cross_negative(self): self.assertLess(cross_venue_edge(100,100,.01,.01,0),0)
    def test_cross_fee(self): self.assertRaises(ValueError,cross_venue_edge,100,101,-.1,0,0)
    def test_cross_zero(self): self.assertRaises(ValueError,cross_venue_edge,0,101,0,0,0)
    def test_lvr_jump(self): self.assertAlmostEqual(amm_jump_lvr(10,1000,121),10)
    def test_lvr_flat(self): self.assertEqual(amm_jump_lvr(10,1000,100),0)
    def test_lvr_down(self): self.assertAlmostEqual(amm_jump_lvr(10,1000,81),10)
    def test_lvr_bad(self): self.assertRaises(ValueError,amm_jump_lvr,0,1000,100)
    def test_peg_premium(self): self.assertAlmostEqual(peg_band_edge(1.03,1.04,.99,1.01),.02)
    def test_peg_discount(self): self.assertAlmostEqual(peg_band_edge(.95,.96,.99,1.01),-.03)
    def test_peg_inside(self): self.assertEqual(peg_band_edge(.99,1.01,.99,1.01),0)
    def test_peg_crossed(self): self.assertRaises(ValueError,peg_band_edge,1.02,1.01,.99,1.01)


if __name__ == '__main__':
    unittest.main()
