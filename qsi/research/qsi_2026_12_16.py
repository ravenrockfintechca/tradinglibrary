"""QSI-261..265: offline research primitives, not trading systems."""
import math
import unittest
from decimal import Decimal


def finite(x):
    if type(x) not in (int, float) or not math.isfinite(x):
        raise ValueError("finite real required")
    return float(x)


def positive(x):
    x = finite(x)
    if x <= 0:
        raise ValueError("positive value required")
    return x


def svi_density_g(k, w, dw, ddw):
    """Local butterfly diagnostic; k=log(K/F), w=total variance."""
    k, w, dw, ddw = finite(k), positive(w), finite(dw), finite(ddw)
    return finite((1-k*dw/(2*w))**2-dw**2/4*(1/w+0.25)+ddw/2)


def benford_distance(counts):
    """Total variation distance for digit counts 1..9, not wash share."""
    if len(counts) != 9 or any(type(x) is not int or x < 0 for x in counts):
        raise ValueError("nine nonnegative integer counts required")
    n = sum(counts)
    if n == 0:
        raise ValueError("empty sample")
    return math.fsum(abs(c/n-math.log10(1+1/d)) for d,c in enumerate(counts,1))/2


def mvrv_z(market_cap, realized_cap, market_cap_sd):
    """Use strictly historical or as-of market-cap standard deviation."""
    return finite((positive(market_cap)-positive(realized_cap))/positive(market_cap_sd))


def fx_triangle_edge(ab_bid, bc_bid, ac_ask, fees=(0,0,0)):
    """A->B->C->A; each quote is units of quote currency per base."""
    a,b,c = map(positive,(ab_bid,bc_bid,ac_ask))
    if len(fees) != 3 or any(not 0 <= finite(f) < 1 for f in fees):
        raise ValueError("three fractional fees in [0,1) required")
    return finite(math.expm1(math.fsum([math.log(a),math.log(b),-math.log(c),*(math.log1p(-f) for f in fees)])))


def sofr_convexity_residual(imm_price, ois_forward_decimal, model_bias_decimal):
    """Rate residual in bp; matched accrual and day-count assumed."""
    p,f,b = map(finite,(imm_price,ois_forward_decimal,model_bias_decimal))
    if p <= 0:
        raise ValueError("positive IMM price required")
    # Decimal string conversion limits cancellation near the par IMM quote.
    return finite(float((Decimal(100)-Decimal(str(p)))*100-(Decimal(str(f))+Decimal(str(b)))*10000))


class Tests(unittest.TestCase):
    def test_svi_flat(self): self.assertEqual(svi_density_g(0,.04,0,0),1)
    def test_svi_negative(self): self.assertLess(svi_density_g(0,.04,1,0),0)
    def test_svi_curvature(self): self.assertAlmostEqual(svi_density_g(0,.04,0,.2),1.1)
    def test_svi_bad_w(self): self.assertRaises(ValueError,svi_density_g,0,0,0,0)
    def test_svi_nan(self): self.assertRaises(ValueError,svi_density_g,0,.04,float('nan'),0)
    def test_benford_near(self): self.assertLess(benford_distance([3010,1761,1249,969,792,669,580,512,458]),.001)
    def test_benford_concentrated(self): self.assertAlmostEqual(benford_distance([100]+[0]*8),1-math.log10(2))
    def test_benford_empty(self): self.assertRaises(ValueError,benford_distance,[0]*9)
    def test_benford_negative(self): self.assertRaises(ValueError,benford_distance,[-1]+[1]*8)
    def test_benford_len(self): self.assertRaises(ValueError,benford_distance,[1]*8)
    def test_mvrv_zero(self): self.assertEqual(mvrv_z(100,100,10),0)
    def test_mvrv_positive(self): self.assertEqual(mvrv_z(120,100,10),2)
    def test_mvrv_negative(self): self.assertEqual(mvrv_z(80,100,10),-2)
    def test_mvrv_bad_sd(self): self.assertRaises(ValueError,mvrv_z,100,90,0)
    def test_mvrv_bad_cap(self): self.assertRaises(ValueError,mvrv_z,100,-90,10)
    def test_fx_parity(self): self.assertAlmostEqual(fx_triangle_edge(2,3,6),0)
    def test_fx_positive(self): self.assertAlmostEqual(fx_triangle_edge(2,3,5),.2)
    def test_fx_fees(self): self.assertAlmostEqual(fx_triangle_edge(2,3,6,(.01,.01,.01)),.99**3-1)
    def test_fx_bad_fee(self): self.assertRaises(ValueError,fx_triangle_edge,2,3,6,(0,0,1))
    def test_fx_bad_quote(self): self.assertRaises(ValueError,fx_triangle_edge,2,3,0)
    def test_sofr_positive(self): self.assertAlmostEqual(sofr_convexity_residual(95.5,.04,.001),40)
    def test_sofr_zero(self): self.assertAlmostEqual(sofr_convexity_residual(95.9,.04,.001),0)
    def test_sofr_negative(self): self.assertAlmostEqual(sofr_convexity_residual(96,.04,.001),-10)
    def test_sofr_negative_rate(self): self.assertAlmostEqual(sofr_convexity_residual(100.5,-.006,.001),0)
    def test_sofr_bad_price(self): self.assertRaises(ValueError,sofr_convexity_residual,0,.04,.001)


if __name__ == '__main__':
    unittest.main()
