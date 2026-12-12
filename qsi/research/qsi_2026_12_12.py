"""QSI-241..245 research proxies; no data access, orders or full replication."""
import math
import statistics as st
import unittest


def finite(x):
    if type(x) not in (int, float) or not math.isfinite(x):
        raise ValueError('finite number required')
    return float(x)


def vector(xs, minimum):
    if type(xs) not in (list, tuple) or not minimum <= len(xs) <= 10000:
        raise ValueError('invalid vector length')
    return [finite(x) for x in xs]


def bond_reversal_gamma(changes):
    """Negative sample covariance of adjacent log-price changes."""
    x = vector(changes, 3)
    return finite(-st.covariance(x[:-1], x[1:]))


def labor_beta(returns, labor_growth):
    """Univariate exposure proxy, not a two-factor pricing regression."""
    r, g = vector(returns, 3), vector(labor_growth, 3)
    if len(r) != len(g) or st.variance(g) <= 0:
        raise ValueError('unaligned or constant factor')
    return finite(st.covariance(r, g) / st.variance(g))


def policy_path_residual(long_surprise, target_surprise, loading):
    """Residual proxy with pre-estimated loading; all surprises in bp."""
    return finite(finite(long_surprise) - finite(loading) * finite(target_surprise))


def survey_term_premium(zero_yield, expected_short_rates, weights):
    """Percentage-point proxy, matched maturity and rate convention."""
    y = finite(zero_yield)
    r, w = vector(expected_short_rates, 1), vector(weights, 1)
    if len(r) != len(w) or min(w) < 0 or not math.isclose(math.fsum(w), 1.0, abs_tol=1e-10, rel_tol=0):
        raise ValueError('invalid weights')
    return finite(y - math.fsum(a*b for a,b in zip(r,w)))


def taylor_gap(pi_home, gap_home, pi_foreign, gap_foreign, inflation_loading=1.5, gap_loading=0.5):
    """Common-target, common-neutral-rate proxy in percentage points."""
    a,b,c,d,k,m = map(finite,(pi_home,gap_home,pi_foreign,gap_foreign,inflation_loading,gap_loading))
    return finite(k*(a-c)+m*(b-d))


class Tests(unittest.TestCase):
    def test_01(self): self.assertAlmostEqual(bond_reversal_gamma([1,-1,1]),2)
    def test_02(self): self.assertAlmostEqual(bond_reversal_gamma([1,1,1]),0)
    def test_03(self): self.assertRaises(ValueError,bond_reversal_gamma,[1,2])
    def test_04(self): self.assertRaises(ValueError,bond_reversal_gamma,[1,float('nan'),2])
    def test_05(self): self.assertAlmostEqual(labor_beta([2,4,6],[1,2,3]),2)
    def test_06(self): self.assertAlmostEqual(labor_beta([6,4,2],[1,2,3]),-2)
    def test_07(self): self.assertRaises(ValueError,labor_beta,[1,2,3],[1,1,1])
    def test_08(self): self.assertRaises(ValueError,labor_beta,[1,2,3],[1,2,3,4])
    def test_09(self): self.assertEqual(policy_path_residual(12,5,2),2)
    def test_10(self): self.assertEqual(policy_path_residual(0,5,2),-10)
    def test_11(self): self.assertRaises(ValueError,policy_path_residual,True,1,1)
    def test_12(self): self.assertRaises(ValueError,policy_path_residual,1,1,float('inf'))
    def test_13(self): self.assertAlmostEqual(survey_term_premium(4,[2,3],[0.5,0.5]),1.5)
    def test_14(self): self.assertAlmostEqual(survey_term_premium(1,[2],[1]),-1)
    def test_15(self): self.assertRaises(ValueError,survey_term_premium,4,[2,3],[1,1])
    def test_16(self): self.assertRaises(ValueError,survey_term_premium,4,[2,3],[-1,2])
    def test_17(self): self.assertAlmostEqual(taylor_gap(3,1,2,-1),2.5)
    def test_18(self): self.assertEqual(taylor_gap(2,0,2,0),0)
    def test_19(self): self.assertAlmostEqual(taylor_gap(2,-1,3,1),-2.5)
    def test_20(self): self.assertRaises(ValueError,taylor_gap,3,1,2,'1')


if __name__ == '__main__':
    unittest.main()
