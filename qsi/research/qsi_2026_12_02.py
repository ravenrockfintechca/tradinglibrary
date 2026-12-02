"""QSI-191..195 research proxies; no market data, trading or production integration."""
import math
import unittest


def finite(*xs):
    if not all(math.isfinite(x) for x in xs):
        raise ValueError('nonfinite input')


def housing_collateral_ratio(housing, human_wealth):
    finite(housing, human_wealth)
    if housing < 0 or human_wealth <= 0:
        raise ValueError('invalid wealth')
    return housing / human_wealth


def event_variance_residual(iv_short, t_short, iv_long, t_long, baseline_variance):
    """Annualized decimal IV, year fractions; total variance residual, not PnL."""
    finite(iv_short, t_short, iv_long, t_long, baseline_variance)
    if min(iv_short, iv_long, baseline_variance) < 0 or not 0 < t_short < t_long:
        raise ValueError('invalid variance or tenor')
    return iv_long**2*t_long - iv_short**2*t_short - baseline_variance*(t_long-t_short)


def fx_global_vol_beta(returns, innovations):
    r, x = tuple(returns), tuple(innovations)
    finite(*r, *x)
    if len(r) != len(x) or len(r) < 3:
        raise ValueError('need aligned observations')
    a, b = math.fsum(r)/len(r), math.fsum(x)/len(x)
    den = math.fsum((v-b)**2 for v in x)
    if den == 0:
        raise ValueError('zero innovation variance')
    return math.fsum((u-a)*(v-b) for u,v in zip(r,x))/den


def acquisition_payment_signal(cash, stock, mode, completed):
    """Strict historical categories, not a causal forecast; mixed deals neutral."""
    finite(cash, stock)
    if min(cash, stock) < 0 or cash+stock <= 0 or mode not in ('tender', 'merger', 'other') or type(completed) is not bool:
        raise ValueError('invalid consideration or deal state')
    if not completed:
        return 0
    return int(mode == 'tender' and stock == 0) - int(mode == 'merger' and cash == 0)


def industry_exit_share(cross_industry_moves, employed_origin):
    """Observed transition proxy, not Donangelo's exact occupation mobility measure."""
    finite(cross_industry_moves, employed_origin)
    if not 0 <= cross_industry_moves <= employed_origin or employed_origin <= 0:
        raise ValueError('invalid population')
    return cross_industry_moves/employed_origin


class Tests(unittest.TestCase):
    def test_housing_normal(self): self.assertEqual(housing_collateral_ratio(30, 60), .5)
    def test_housing_zero(self): self.assertEqual(housing_collateral_ratio(0, 60), 0)
    def test_housing_invalid(self):
        with self.assertRaises(ValueError): housing_collateral_ratio(30, 0)
    def test_housing_nan(self):
        with self.assertRaises(ValueError): housing_collateral_ratio(float('nan'), 10)
    def test_event_flat(self): self.assertAlmostEqual(event_variance_residual(.2,.1,.2,.2,.04),0)
    def test_event_positive(self): self.assertAlmostEqual(event_variance_residual(.2,.1,.3,.2,.04),.01)
    def test_event_negative(self): self.assertLess(event_variance_residual(.3,.1,.2,.2,.04),0)
    def test_event_order(self):
        with self.assertRaises(ValueError): event_variance_residual(.2,.2,.3,.1,.04)
    def test_beta_positive(self): self.assertAlmostEqual(fx_global_vol_beta([2,4,6],[1,2,3]),2)
    def test_beta_negative(self): self.assertAlmostEqual(fx_global_vol_beta([6,4,2],[1,2,3]),-2)
    def test_beta_flat(self):
        with self.assertRaises(ValueError): fx_global_vol_beta([1,2,3],[1,1,1])
    def test_beta_length(self):
        with self.assertRaises(ValueError): fx_global_vol_beta([1,2],[1,2,3])
    def test_deal_cash(self): self.assertEqual(acquisition_payment_signal(100,0,'tender',True),1)
    def test_deal_stock(self): self.assertEqual(acquisition_payment_signal(0,100,'merger',True),-1)
    def test_deal_neutral(self):
        self.assertEqual(acquisition_payment_signal(50,50,'merger',True),0)
        self.assertEqual(acquisition_payment_signal(100,0,'tender',False),0)
    def test_deal_invalid(self):
        with self.assertRaises(ValueError): acquisition_payment_signal(0,0,'merger',True)
    def test_exit_normal(self): self.assertEqual(industry_exit_share(15,100),.15)
    def test_exit_boundary(self): self.assertEqual(industry_exit_share(100,100),1)
    def test_exit_invalid(self):
        with self.assertRaises(ValueError): industry_exit_share(101,100)
    def test_exit_zero(self):
        with self.assertRaises(ValueError): industry_exit_share(0,0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
