"""QSI-206..210: research proxies, no trading or market-data access."""
import math
import unittest


def finite(*xs):
    if not all(math.isfinite(x) for x in xs):
        raise ValueError("nonfinite input")


def cash_conversion_cycle(inventory, receivables, payables, sales, cogs, days=365):
    finite(inventory, receivables, payables, sales, cogs, days)
    if min(inventory, receivables, payables) < 0 or min(sales, cogs, days) <= 0:
        raise ValueError("invalid working capital inputs")
    return days * (inventory / cogs + receivables / sales - payables / cogs)


def iv_term_slope(iv_short, iv_long, t_short, t_long):
    finite(iv_short, iv_long, t_short, t_long)
    if min(iv_short, iv_long) < 0 or not 0 < t_short < t_long:
        raise ValueError("invalid IV or tenor")
    return (iv_long - iv_short) / (t_long - t_short)


def treasury_noise_bp(observed, fitted):
    a, b = tuple(observed), tuple(fitted)
    finite(*a, *b)
    if len(a) != len(b) or len(a) < 2:
        raise ValueError("paired cross section required")
    return 10000 * math.sqrt(math.fsum((x-y)**2 for x,y in zip(a,b))/len(a))


def minimum_variance_fx_hedge(unhedged_returns, fx_returns):
    a, b = tuple(unhedged_returns), tuple(fx_returns)
    finite(*a, *b)
    if len(a) != len(b) or len(a) < 3:
        raise ValueError("paired observations required")
    ma, mb = math.fsum(a)/len(a), math.fsum(b)/len(b)
    den = math.fsum((x-mb)**2 for x in b)
    if den == 0:
        raise ValueError("zero FX variance")
    return math.fsum((x-ma)*(y-mb) for x,y in zip(a,b))/den


def bank_income_expense_beta_gap(income_beta, expense_beta):
    finite(income_beta, expense_beta)
    return income_beta - expense_beta


class Tests(unittest.TestCase):
    def test_ccc_normal(self): self.assertAlmostEqual(cash_conversion_cycle(10,20,5,100,50),109.5)
    def test_ccc_negative(self): self.assertLess(cash_conversion_cycle(0,0,10,100,50),0)
    def test_ccc_zero_cogs(self): self.assertRaises(ValueError,cash_conversion_cycle,10,20,5,100,0)
    def test_ccc_negative_stock(self): self.assertRaises(ValueError,cash_conversion_cycle,-1,20,5,100,50)
    def test_iv_positive(self): self.assertAlmostEqual(iv_term_slope(.2,.25,.25,.5),.2)
    def test_iv_negative(self): self.assertAlmostEqual(iv_term_slope(.25,.2,.25,.5),-.2)
    def test_iv_tenor(self): self.assertRaises(ValueError,iv_term_slope,.2,.25,.5,.5)
    def test_iv_negative_input(self): self.assertRaises(ValueError,iv_term_slope,-.2,.25,.25,.5)
    def test_noise(self): self.assertAlmostEqual(treasury_noise_bp([.04,.05],[.039,.051]),10)
    def test_noise_zero(self): self.assertEqual(treasury_noise_bp([.04,.05],[.04,.05]),0)
    def test_noise_length(self): self.assertRaises(ValueError,treasury_noise_bp,[.04],[.04,.05])
    def test_noise_nan(self): self.assertRaises(ValueError,treasury_noise_bp,[float('nan'),.05],[.04,.05])
    def test_hedge_full(self): self.assertAlmostEqual(minimum_variance_fx_hedge([.01,.02,.03],[.01,.02,.03]),1)
    def test_hedge_negative(self): self.assertAlmostEqual(minimum_variance_fx_hedge([-.01,-.02,-.03],[.01,.02,.03]),-1)
    def test_hedge_constant(self): self.assertRaises(ValueError,minimum_variance_fx_hedge,[1,2,3],[1,1,1])
    def test_hedge_length(self): self.assertRaises(ValueError,minimum_variance_fx_hedge,[1,2],[1,2])
    def test_bank_matched(self): self.assertEqual(bank_income_expense_beta_gap(.4,.4),0)
    def test_bank_positive(self): self.assertAlmostEqual(bank_income_expense_beta_gap(.6,.2),.4)
    def test_bank_negative(self): self.assertAlmostEqual(bank_income_expense_beta_gap(.2,.6),-.4)
    def test_bank_nonfinite(self): self.assertRaises(ValueError,bank_income_expense_beta_gap,float('inf'),.4)


if __name__ == "__main__":
    unittest.main(verbosity=2)
