"""QSI-236..240: research-only primitives, no data access or execution."""
import math
import statistics as st
import unittest


def finite(x):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
        raise ValueError("finite numeric input required")
    return float(x)


def two_beta(asset, cash_news, discount_news):
    """Aligned unexpected returns; market news identity CF minus DR."""
    a, c, d = ([finite(x) for x in seq] for seq in (asset, cash_news, discount_news))
    if not len(a) == len(c) == len(d) or len(a) < 3:
        raise ValueError("aligned samples of at least three required")
    m = [x-y for x, y in zip(c, d)]
    v = st.variance(m)
    if v <= 0:
        raise ValueError("positive market variance required")
    return st.covariance(a, c)/v, -st.covariance(a, d)/v


def duration_z(duration, history):
    """Positive effective duration in years; historical window excludes current."""
    x, h = finite(duration), [finite(y) for y in history]
    if x < 0 or len(h) < 3 or min(h) < 0 or st.stdev(h) == 0:
        raise ValueError("nonnegative duration and variable history required")
    return (x-st.mean(h))/st.stdev(h)


def party_return_gap(returns, parties):
    """Descriptive D minus R mean; labels must be known at interval start."""
    r, p = [finite(x) for x in returns], list(parties)
    if len(r) != len(p) or set(p) != {"D", "R"}:
        raise ValueError("aligned observations of both parties required")
    return st.mean(x for x, y in zip(r, p) if y == "D")-st.mean(x for x, y in zip(r, p) if y == "R")


def carbon_log_signal(tons, prior_tons):
    """Comparable positive disclosed emissions, not vendor imputations."""
    x, y = finite(tons), finite(prior_tons)
    if min(x, y) <= 0:
        raise ValueError("positive comparable emissions required")
    return math.log(x), math.log(x)-math.log(y)


def capital_ratio(equity, assets):
    """Book equity / total assets; same entity, currency and filing vintage."""
    e, a = finite(equity), finite(assets)
    if a <= 0 or e < 0 or e > a:
        raise ValueError("valid nonnegative balance sheet required")
    return e/a


class SyntheticTests(unittest.TestCase):
    def test_beta_value(self): self.assertEqual(two_beta([1,2,3],[1,2,3],[0,0,0]), (1.0,0.0))
    def test_beta_discount(self): self.assertEqual(two_beta([-1,-2,-3],[0,0,0],[1,2,3]), (0.0,1.0))
    def test_beta_alignment(self): self.assertRaises(ValueError,two_beta,[1,2],[1,2,3],[0,0,0])
    def test_beta_zero(self): self.assertRaises(ValueError,two_beta,[1,2,3],[1,2,3],[1,2,3])
    def test_duration_value(self): self.assertEqual(duration_z(4,[1,2,3]),2.0)
    def test_duration_flat(self): self.assertRaises(ValueError,duration_z,4,[2,2,2])
    def test_duration_negative(self): self.assertRaises(ValueError,duration_z,-1,[1,2,3])
    def test_duration_short(self): self.assertRaises(ValueError,duration_z,4,[1,2])
    def test_party_value(self): self.assertAlmostEqual(party_return_gap([.03,.01],["D","R"]),.02)
    def test_party_empty(self): self.assertRaises(ValueError,party_return_gap,[.01],["D"])
    def test_party_label(self): self.assertRaises(ValueError,party_return_gap,[.01,.02,.03],["D","R","X"])
    def test_party_length(self): self.assertRaises(ValueError,party_return_gap,[.01],["D","R"])
    def test_carbon_value(self): self.assertAlmostEqual(carbon_log_signal(200,100)[1],math.log(2))
    def test_carbon_zero(self): self.assertRaises(ValueError,carbon_log_signal,0,100)
    def test_carbon_missing(self): self.assertRaises(ValueError,carbon_log_signal,None,100)
    def test_carbon_nan(self): self.assertRaises(ValueError,carbon_log_signal,float("nan"),100)
    def test_capital_value(self): self.assertEqual(capital_ratio(8,100),.08)
    def test_capital_zero(self): self.assertRaises(ValueError,capital_ratio,8,0)
    def test_capital_negative(self): self.assertRaises(ValueError,capital_ratio,-1,100)
    def test_capital_bounds(self): self.assertRaises(ValueError,capital_ratio,101,100)


if __name__ == "__main__":
    unittest.main(verbosity=2)
