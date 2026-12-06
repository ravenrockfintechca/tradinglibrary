"""QSI-211..215: research primitives only; no trading or data retrieval."""
import math
import unittest


def finite(*xs):
    if not all(math.isfinite(x) for x in xs):
        raise ValueError('nonfinite input')


def signed_herding(buys, sells, baseline):
    """Signed excess absolute binomial imbalance, floored at zero."""
    if type(buys) is not int or type(sells) is not int or min(buys, sells) < 0:
        raise ValueError('invalid counts')
    n = buys + sells
    finite(baseline)
    if not 1 <= n <= 500 or not 0 <= baseline <= 1:
        raise ValueError('invalid sample or baseline')
    p = buys / n
    expected = math.fsum(abs(k/n-baseline)*math.comb(n,k)*baseline**k*(1-baseline)**(n-k) for k in range(n+1))
    return math.copysign(max(0.0, abs(p-baseline)-expected), p-baseline)


def equity_option_smirk(otm_put_iv, atm_call_iv):
    finite(otm_put_iv, atm_call_iv)
    if min(otm_put_iv, atm_call_iv) < 0:
        raise ValueError('negative volatility')
    return otm_put_iv - atm_call_iv


def debt_maturity_share(due_next_year, total_debt):
    finite(due_next_year, total_debt)
    if total_debt <= 0 or not 0 <= due_next_year <= total_debt:
        raise ValueError('invalid debt amounts')
    return due_next_year / total_debt


def satisfaction_gap(score, peer_score):
    finite(score, peer_score)
    if not all(0 <= x <= 100 for x in (score, peer_score)):
        raise ValueError('invalid ACSI scale')
    return score - peer_score


def union_membership_share(members, employees):
    finite(members, employees)
    if employees <= 0 or not 0 <= members <= employees:
        raise ValueError('invalid employment counts')
    return members / employees


class Tests(unittest.TestCase):
    def test_herd_buy(self): self.assertAlmostEqual(signed_herding(4,0,.5),.3125)
    def test_herd_sell(self): self.assertAlmostEqual(signed_herding(0,4,.5),-.3125)
    def test_herd_balanced(self): self.assertEqual(signed_herding(2,2,.5),0)
    def test_herd_empty(self): self.assertRaises(ValueError,signed_herding,0,0,.5)
    def test_smirk_positive(self): self.assertAlmostEqual(equity_option_smirk(.3,.2),.1)
    def test_smirk_negative(self): self.assertAlmostEqual(equity_option_smirk(.2,.3),-.1)
    def test_smirk_invalid(self): self.assertRaises(ValueError,equity_option_smirk,-.2,.3)
    def test_smirk_nan(self): self.assertRaises(ValueError,equity_option_smirk,math.nan,.3)
    def test_debt_ratio(self): self.assertAlmostEqual(debt_maturity_share(25,100),.25)
    def test_debt_zero(self): self.assertEqual(debt_maturity_share(0,100),0)
    def test_debt_excess(self): self.assertRaises(ValueError,debt_maturity_share,101,100)
    def test_debt_denominator(self): self.assertRaises(ValueError,debt_maturity_share,0,0)
    def test_satisfaction_high(self): self.assertEqual(satisfaction_gap(85,75),10)
    def test_satisfaction_low(self): self.assertEqual(satisfaction_gap(70,80),-10)
    def test_satisfaction_bounds(self): self.assertRaises(ValueError,satisfaction_gap,101,80)
    def test_satisfaction_inf(self): self.assertRaises(ValueError,satisfaction_gap,math.inf,80)
    def test_union_share(self): self.assertAlmostEqual(union_membership_share(15,100),.15)
    def test_union_all(self): self.assertEqual(union_membership_share(100,100),1)
    def test_union_excess(self): self.assertRaises(ValueError,union_membership_share,101,100)
    def test_union_empty(self): self.assertRaises(ValueError,union_membership_share,0,0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
