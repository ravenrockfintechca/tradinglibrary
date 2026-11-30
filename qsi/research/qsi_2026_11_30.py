"""Five provisional QSI research primitives; no data fetch or trading."""
import math
import unittest


def finite(*xs):
    if not all(math.isfinite(x) for x in xs):
        raise ValueError('nonfinite input')


def bab_excess_return(low, high, beta_low, beta_high):
    finite(low, high, beta_low, beta_high)
    if beta_low <= 0 or beta_high <= beta_low:
        raise ValueError('require 0 < low beta < high beta')
    return low / beta_low - high / beta_high


def inflation_beta(returns, innovations):
    r, x = tuple(returns), tuple(innovations)
    finite(*r, *x)
    if len(r) != len(x) or len(x) < 3:
        raise ValueError('paired observations required')
    a, b = math.fsum(r)/len(r), math.fsum(x)/len(x)
    d = math.fsum((v-b)**2 for v in x)
    if d == 0:
        raise ValueError('zero innovation variance')
    return math.fsum((u-a)*(v-b) for u,v in zip(r,x))/d


def governance_index(flags):
    f = tuple(flags)
    if len(f) != 24 or any(type(v) is not int or v not in (0,1) for v in f):
        raise ValueError('24 coded binary provisions required')
    return sum(f)


def winter_equity_weight(month, winter=1.0, summer=0.0):
    finite(winter, summer)
    if type(month) is not int or not 1 <= month <= 12 or not 0 <= summer <= winter <= 1:
        raise ValueError('invalid month or weights')
    return winter if month in (11,12,1,2,3,4) else summer


def sovereign_spread_bp(yield_decimal, benchmark_decimal):
    finite(yield_decimal, benchmark_decimal)
    return 10000*(yield_decimal-benchmark_decimal)


class Tests(unittest.TestCase):
    def test_bab_value(self): self.assertAlmostEqual(bab_excess_return(.03,.04,.5,2),.04)
    def test_bab_zero(self): self.assertAlmostEqual(bab_excess_return(.02,.04,.5,1),0)
    def test_bab_order(self): self.assertRaises(ValueError,bab_excess_return,.01,.02,1,.5)
    def test_bab_nonfinite(self): self.assertRaises(ValueError,bab_excess_return,math.nan,.02,.5,1)
    def test_inflation_positive(self): self.assertAlmostEqual(inflation_beta([2,4,6],[1,2,3]),2)
    def test_inflation_negative(self): self.assertAlmostEqual(inflation_beta([3,2,1],[1,2,3]),-1)
    def test_inflation_constant(self): self.assertRaises(ValueError,inflation_beta,[1,2,3],[1,1,1])
    def test_inflation_length(self): self.assertRaises(ValueError,inflation_beta,[1,2,3],[1,2])
    def test_governance_zero(self): self.assertEqual(governance_index([0]*24),0)
    def test_governance_max(self): self.assertEqual(governance_index([1]*24),24)
    def test_governance_missing(self): self.assertRaises(ValueError,governance_index,[0]*23)
    def test_governance_invalid(self): self.assertRaises(ValueError,governance_index,[0]*23+[2])
    def test_winter_months(self): self.assertEqual([winter_equity_weight(m) for m in range(1,13)],[1]*4+[0]*6+[1]*2)
    def test_winter_weights(self): self.assertEqual(winter_equity_weight(6,.8,.2),.2)
    def test_winter_invalid_month(self): self.assertRaises(ValueError,winter_equity_weight,13)
    def test_winter_invalid_weight(self): self.assertRaises(ValueError,winter_equity_weight,1,.2,.8)
    def test_spread_positive(self): self.assertAlmostEqual(sovereign_spread_bp(.06,.04),200)
    def test_spread_negative(self): self.assertAlmostEqual(sovereign_spread_bp(.02,.03),-100)
    def test_spread_zero(self): self.assertEqual(sovereign_spread_bp(.03,.03),0)
    def test_spread_nonfinite(self): self.assertRaises(ValueError,sovereign_spread_bp,math.inf,.03)


if __name__ == '__main__':
    unittest.main(verbosity=2)
