"""Five standalone research proxies; no market data or trading."""
import math
import statistics
import unittest


def finite(x):
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        raise ValueError('numeric input required')
    x = float(x)
    if not math.isfinite(x):
        raise ValueError('finite input required')
    return x


def cds_curve_residual(observed_bp, fitted_bp):
    a, b = map(finite, (observed_bp, fitted_bp))
    if min(a, b) < 0:
        raise ValueError('nonnegative spreads required')
    return finite(a-b)


def cashflow_volatility(scaled_cashflows):
    v = [finite(x) for x in scaled_cashflows]
    if len(v) < 2:
        raise ValueError('at least two observations required')
    return finite(statistics.stdev(v))


def replacement_score(pre_alpha, replaced):
    a = finite(pre_alpha)
    if type(replaced) is not bool:
        raise ValueError('boolean replacement flag required')
    return -a if replaced else 0.0


def thematic_rename_score(old_name, new_name, theme_tokens):
    import re
    if not isinstance(old_name, str) or not isinstance(new_name, str):
        raise ValueError('names must be strings')
    def tokens(s):
        return set(re.findall(r'[a-z0-9]+', s.lower()))
    old, new = tokens(old_name), tokens(new_name)
    themes = set()
    for t in theme_tokens:
        if not isinstance(t, str) or len(tokens(t)) != 1:
            raise ValueError('single theme tokens required')
        themes.update(tokens(t))
    if not old or not new or not themes:
        raise ValueError('nonempty names and theme vocabulary required')
    return len(new & themes)-len(old & themes)


def opaque_insider_score(net_purchase, market_cap, fog, cutoff):
    n, m, f, c = map(finite, (net_purchase, market_cap, fog, cutoff))
    if m <= 0 or min(f, c) < 0:
        raise ValueError('invalid capitalization or readability')
    return finite(n/m) if f > c else 0.0


class Tests(unittest.TestCase):
    def test_cds_positive(self): self.assertEqual(cds_curve_residual(120, 100), 20)
    def test_cds_negative(self): self.assertEqual(cds_curve_residual(80, 100), -20)
    def test_cds_zero(self): self.assertEqual(cds_curve_residual(100, 100), 0)
    def test_cds_invalid(self):
        with self.assertRaises(ValueError): cds_curve_residual(-1, 100)
    def test_cds_nan(self):
        with self.assertRaises(ValueError): cds_curve_residual(math.nan, 100)
    def test_cf_sample(self): self.assertAlmostEqual(cashflow_volatility([.01,.03,.05]), .02)
    def test_cf_constant(self): self.assertEqual(cashflow_volatility([.03,.03]), 0)
    def test_cf_negative(self): self.assertAlmostEqual(cashflow_volatility([-1,0,1]), 1)
    def test_cf_short(self):
        with self.assertRaises(ValueError): cashflow_volatility([1])
    def test_cf_inf(self):
        with self.assertRaises(ValueError): cashflow_volatility([1,math.inf])
    def test_manager_poor(self): self.assertEqual(replacement_score(-.02, True), .02)
    def test_manager_good(self): self.assertEqual(replacement_score(.02, True), -.02)
    def test_manager_none(self): self.assertEqual(replacement_score(-.02, False), 0)
    def test_manager_invalid(self):
        with self.assertRaises(ValueError): replacement_score(.02, 1)
    def test_manager_nan(self):
        with self.assertRaises(ValueError): replacement_score(math.nan, True)
    def test_rename_add(self): self.assertEqual(thematic_rename_score('Acme','Acme AI',['ai']), 1)
    def test_rename_remove(self): self.assertEqual(thematic_rename_score('Acme AI','Acme',['ai']), -1)
    def test_rename_boundary(self): self.assertEqual(thematic_rename_score('Acme','Acme Retail',['ai']), 0)
    def test_rename_case(self): self.assertEqual(thematic_rename_score('Acme AI','ACME ai',['AI']), 0)
    def test_rename_invalid(self):
        with self.assertRaises(ValueError): thematic_rename_score('Acme','Acme AI',[])
    def test_opaque_positive(self): self.assertEqual(opaque_insider_score(2,100,20,15), .02)
    def test_opaque_negative(self): self.assertEqual(opaque_insider_score(-2,100,20,15), -.02)
    def test_opaque_threshold(self): self.assertEqual(opaque_insider_score(2,100,15,15), 0)
    def test_opaque_cap(self):
        with self.assertRaises(ValueError): opaque_insider_score(2,0,20,15)
    def test_opaque_nan(self):
        with self.assertRaises(ValueError): opaque_insider_score(2,100,math.nan,15)


if __name__ == '__main__':
    unittest.main()
