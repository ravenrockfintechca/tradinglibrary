"""QSI-336..340: research proxies, not trading or paper replication."""
import math
import statistics
import unittest


def finite(x):
    x = float(x)
    if not math.isfinite(x):
        raise ValueError('nonfinite input')
    return x


def esg_dispersion(percentiles):
    p = list(map(finite, percentiles))
    if len(p) < 2 or any(not 0 <= x <= 1 for x in p):
        raise ValueError('invalid provider percentiles')
    return statistics.pstdev(p)


def lendable_supply_drop(baseline, current):
    b, c = map(finite, (baseline, current))
    if b <= 0 or c < 0:
        raise ValueError('invalid supply')
    return finite(1 - c / b)


def loan_sale_discount(sale_price, par=100):
    p, f = map(finite, (sale_price, par))
    if p < 0 or f <= 0:
        raise ValueError('invalid price or par')
    return finite(1 - p / f)


def dealer_dependency_hhi(volumes):
    v = list(map(finite, volumes))
    if not v or min(v) < 0 or max(v) <= 0:
        raise ValueError('invalid volumes')
    scaled = [x / max(v) for x in v]
    total = math.fsum(scaled)
    return math.fsum((x / total) ** 2 for x in scaled)


def wage_floor_exposure(hours, wages, new_floors, equity_value):
    h, w, f = [list(map(finite, x)) for x in (hours, wages, new_floors)]
    m = finite(equity_value)
    if not h or not len(h) == len(w) == len(f) or min(h+w+f) < 0 or m <= 0:
        raise ValueError('invalid wage cohorts or equity value')
    return finite(math.fsum(finite(a * max(c-b, 0)) for a,b,c in zip(h,w,f)) / m)


class ResearchTests(unittest.TestCase):
    def test_esg_equal(self): self.assertEqual(esg_dispersion([.5,.5]),0)
    def test_esg_extreme(self): self.assertEqual(esg_dispersion([0,1]),.5)
    def test_esg_order(self): self.assertEqual(esg_dispersion([.2,.8]),esg_dispersion([.8,.2]))
    def test_esg_short(self): self.assertRaises(ValueError,esg_dispersion,[.5])
    def test_esg_nan(self): self.assertRaises(ValueError,esg_dispersion,[0,float('nan')])
    def test_supply_drop(self): self.assertAlmostEqual(lendable_supply_drop(100,70),.3)
    def test_supply_rise(self): self.assertAlmostEqual(lendable_supply_drop(100,120),-.2)
    def test_supply_zero(self): self.assertEqual(lendable_supply_drop(100,0),1)
    def test_supply_base(self): self.assertRaises(ValueError,lendable_supply_drop,0,1)
    def test_supply_negative(self): self.assertRaises(ValueError,lendable_supply_drop,100,-1)
    def test_loan_par(self): self.assertEqual(loan_sale_discount(100),0)
    def test_loan_discount(self): self.assertAlmostEqual(loan_sale_discount(85),.15)
    def test_loan_premium(self): self.assertAlmostEqual(loan_sale_discount(105),-.05)
    def test_loan_par_zero(self): self.assertRaises(ValueError,loan_sale_discount,10,0)
    def test_loan_inf(self): self.assertRaises(ValueError,loan_sale_discount,float('inf'))
    def test_hhi_single(self): self.assertEqual(dealer_dependency_hhi([10]),1)
    def test_hhi_equal(self): self.assertAlmostEqual(dealer_dependency_hhi([1,1,1,1]),.25)
    def test_hhi_scale(self): self.assertEqual(dealer_dependency_hhi([2,8]),dealer_dependency_hhi([20,80]))
    def test_hhi_zero(self): self.assertRaises(ValueError,dealer_dependency_hhi,[0,0])
    def test_hhi_negative(self): self.assertRaises(ValueError,dealer_dependency_hhi,[1,-1])
    def test_wage_cost(self): self.assertAlmostEqual(wage_floor_exposure([100,200],[10,15],[12,12],10000),.02)
    def test_wage_no_cost(self): self.assertEqual(wage_floor_exposure([100],[15],[12],10000),0)
    def test_wage_multi(self): self.assertAlmostEqual(wage_floor_exposure([100,200],[10,11],[12,13],10000),.06)
    def test_wage_mismatch(self): self.assertRaises(ValueError,wage_floor_exposure,[1,2],[1],[2],100)
    def test_wage_zero_cap(self): self.assertRaises(ValueError,wage_floor_exposure,[1],[1],[2],0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
