"""QSI-256..260: research primitives, synthetic tests only."""
import math
import unittest


def finite(x):
    if type(x) not in (int, float) or not math.isfinite(x):
        raise ValueError("finite real required")
    return float(x)


def positive(x):
    x = finite(x)
    if x <= 0:
        raise ValueError("positive required")
    return x


def effective_spread(trade, bid, ask):
    p, b, a = map(positive, (trade, bid, ask))
    if b > a:
        raise ValueError("crossed quote")
    mid = b + (a-b)/2
    return finite(2*abs(p/mid-1))


def perp_hedged_pnl(entry_basis, exit_basis, funding_cashflows, costs):
    """Long spot, short one unit of linear perp; common quote currency."""
    e, x, c = map(finite, (entry_basis, exit_basis, costs))
    if c < 0 or not isinstance(funding_cashflows, (list, tuple)):
        raise ValueError("invalid costs or cash flows")
    return finite(math.fsum([e, -x, -c] + [finite(v) for v in funding_cashflows]))


def mining_power_margin(hashprice, efficiency, power_price):
    """USD per PH/s/day; efficiency J/TH, power price USD/kWh."""
    h, e, p = map(finite, (hashprice, efficiency, power_price))
    if h < 0 or e <= 0 or p < 0:
        raise ValueError("invalid mining inputs")
    return finite(h-24*e*p)


def kink_borrow_rate(utilization, optimal, base, slope1, slope2):
    u, k, b, s1, s2 = map(finite, (utilization, optimal, base, slope1, slope2))
    if not 0 <= u <= 1 or not 0 < k < 1 or min(b, s1, s2) < 0:
        raise ValueError("invalid rate curve")
    return finite(b+s1*u/k if u <= k else b+s1+s2*(u-k)/(1-k))


def crypto_size_score(cap, reference_cap):
    """Positive means smaller than point-in-time reference capitalization."""
    return math.log(positive(reference_cap))-math.log(positive(cap))


class Tests(unittest.TestCase):
    def test_01(self): self.assertAlmostEqual(effective_spread(101, 99, 101), .02)
    def test_02(self): self.assertEqual(effective_spread(100, 99, 101), 0)
    def test_03(self): self.assertAlmostEqual(effective_spread(99, 99, 101), .02)
    def test_04(self): self.assertRaises(ValueError, effective_spread, 100, 101, 99)
    def test_05(self): self.assertAlmostEqual(perp_hedged_pnl(100, 20, [10, -5], 7), 78)
    def test_06(self): self.assertEqual(perp_hedged_pnl(10, 10, [], 0), 0)
    def test_07(self): self.assertEqual(perp_hedged_pnl(0, 20, [-5], 1), -26)
    def test_08(self): self.assertRaises(ValueError, perp_hedged_pnl, 0, 0, [], -1)
    def test_09(self): self.assertAlmostEqual(mining_power_margin(60, 25, .06), 24)
    def test_10(self): self.assertAlmostEqual(mining_power_margin(36, 25, .06), 0)
    def test_11(self): self.assertAlmostEqual(mining_power_margin(30, 25, .06), -6)
    def test_12(self): self.assertRaises(ValueError, mining_power_margin, 50, 0, .06)
    def test_13(self): self.assertAlmostEqual(kink_borrow_rate(.4,.8,.02,.08,.6), .06)
    def test_14(self): self.assertAlmostEqual(kink_borrow_rate(.8,.8,.02,.08,.6), .10)
    def test_15(self): self.assertAlmostEqual(kink_borrow_rate(.9,.8,.02,.08,.6), .40)
    def test_16(self): self.assertRaises(ValueError, kink_borrow_rate, 1.1,.8,.02,.08,.6)
    def test_17(self): self.assertAlmostEqual(crypto_size_score(10,100), math.log(10))
    def test_18(self): self.assertEqual(crypto_size_score(100,100), 0)
    def test_19(self): self.assertLess(crypto_size_score(1000,100), 0)
    def test_20(self): self.assertRaises(ValueError, crypto_size_score, 0,100)


if __name__ == "__main__":
    unittest.main()
