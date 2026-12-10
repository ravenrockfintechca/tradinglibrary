"""QSI-231..235: research primitives, not trading signals."""
import math
import unittest


def finite(*xs):
    if not all(math.isfinite(x) for x in xs):
        raise ValueError('nonfinite input')


def ww_score(cf, dividend, debt, log_assets, industry_growth, firm_growth):
    finite(cf, dividend, debt, log_assets, industry_growth, firm_growth)
    if dividend not in (0, 1) or debt < 0:
        raise ValueError('invalid inputs')
    return math.fsum((-0.091*cf, -0.062*dividend, 0.021*debt,
                      -0.044*log_assets, 0.102*industry_growth, -0.035*firm_growth))


def durable_service_spread(durable_return, service_return):
    finite(durable_return, service_return)
    return durable_return - service_return


def redemption_asymmetry(beta_bad, beta_good):
    finite(beta_bad, beta_good)
    return beta_bad - beta_good


def partial_fx_beta(returns, market, fx):
    y, m, x = tuple(returns), tuple(market), tuple(fx)
    finite(*y, *m, *x)
    if not len(y) == len(m) == len(x) or len(y) < 4:
        raise ValueError('aligned observations required')
    def center(a):
        mean = math.fsum(a)/len(a)
        return [v-mean for v in a]
    def dot(a, b):
        return math.fsum(v*w for v, w in zip(a, b))
    y, m, x = map(center, (y, m, x))
    mm, xx = dot(m, m), dot(x, x)
    if mm <= 0 or xx <= 0:
        raise ValueError('zero variance')
    mx = dot(m, x)
    residual = [v-mx/mm*w for v, w in zip(x, m)]
    den = dot(residual, residual)
    if den <= 1e-12*xx:
        raise ValueError('collinear predictors')
    return dot(y, residual)/den


def real_activity_flag(z_cfo, z_production, z_discretionary):
    finite(z_cfo, z_production, z_discretionary)
    return math.fsum((-z_cfo, z_production, -z_discretionary))/3


class Tests(unittest.TestCase):
    def test_01(self): self.assertAlmostEqual(ww_score(0,0,0,0,0,0), 0)
    def test_02(self): self.assertAlmostEqual(ww_score(0,1,0,0,0,0), -.062)
    def test_03(self): self.assertAlmostEqual(ww_score(0,0,1,0,0,0), .021)
    def test_04(self): self.assertRaises(ValueError, ww_score, 0,2,0,0,0,0)
    def test_05(self): self.assertAlmostEqual(durable_service_spread(.08,.03), .05)
    def test_06(self): self.assertAlmostEqual(durable_service_spread(-.1,.1), -.2)
    def test_07(self): self.assertEqual(durable_service_spread(.1,.1), 0)
    def test_08(self): self.assertRaises(ValueError, durable_service_spread, math.nan,0)
    def test_09(self): self.assertAlmostEqual(redemption_asymmetry(.8,.2), .6)
    def test_10(self): self.assertAlmostEqual(redemption_asymmetry(.2,.8), -.6)
    def test_11(self): self.assertEqual(redemption_asymmetry(.3,.3), 0)
    def test_12(self): self.assertRaises(ValueError, redemption_asymmetry, math.inf,0)
    def test_13(self): self.assertAlmostEqual(partial_fx_beta([1,5,4,8],[0,1,0,1],[0,1,3,4]), 1)
    def test_14(self): self.assertAlmostEqual(partial_fx_beta([0,1,-3,-2],[0,1,0,1],[0,1,3,4]), -1)
    def test_15(self): self.assertRaises(ValueError, partial_fx_beta, [1,2,3,4],[1,2,3,4],[2,4,6,8])
    def test_16(self): self.assertRaises(ValueError, partial_fx_beta, [1,2],[1,2],[2,3])
    def test_17(self): self.assertAlmostEqual(real_activity_flag(-1,2,-3), 2)
    def test_18(self): self.assertAlmostEqual(real_activity_flag(1,-2,3), -2)
    def test_19(self): self.assertEqual(real_activity_flag(0,0,0), 0)
    def test_20(self): self.assertRaises(ValueError, real_activity_flag, 0,math.nan,0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
