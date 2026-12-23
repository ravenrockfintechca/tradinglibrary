"""QSI-296..300: synthetic research primitives, not trading software."""
import math
import unittest


def finite(x):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
        raise ValueError("finite numeric input required")
    return float(x)


def repo_specialness(gc_rate, specific_rate):
    """Annual decimal rates; output basis points."""
    return finite(10000 * (finite(gc_rate) - finite(specific_rate)))


def unsmooth_one(reported, prior_latent, theta):
    """Two-weight MA(1) scenario: observed=(1-theta)*latent+theta*prior."""
    y, p, t = map(finite, (reported, prior_latent, theta))
    if not 0 <= t < 1:
        raise ValueError("theta must be in [0,1)")
    return finite((y - t*p)/(1-t))


def cat_expected_loss(intensity, loss_fraction):
    """Single binary trigger with Poisson arrival and fixed loss fraction."""
    h, l = map(finite, (intensity, loss_fraction))
    if h < 0 or not 0 <= l <= 1:
        raise ValueError("invalid hazard or loss fraction")
    return -math.expm1(-h)*l


def option_incremental_dilution(shares, options, strike, spot):
    """Simplified treasury-stock method, excludes unrecognized compensation."""
    s, n, k, p = map(finite, (shares, options, strike, spot))
    if s <= 0 or n < 0 or k < 0 or p <= 0:
        raise ValueError("invalid shares or prices")
    return finite((n/s)*max(1-k/p, 0))


def limit_synthetic_gap(call_bid, call_ask, put_bid, put_ask, strike, discount, future_limit):
    """European premium-style options on same futures; return low/high gaps."""
    cb, ca, pb, pa, k, d, f = map(finite, (call_bid, call_ask, put_bid, put_ask, strike, discount, future_limit))
    if min(cb, ca, pb, pa) < 0 or cb > ca or pb > pa or d <= 0:
        raise ValueError("invalid quotes or discount")
    return finite(k+(cb-pa)/d-f), finite(k+(ca-pb)/d-f)


class Tests(unittest.TestCase):
    def test_repo_positive(self): self.assertAlmostEqual(repo_specialness(.05,.04),100)
    def test_repo_negative(self): self.assertAlmostEqual(repo_specialness(.03,.04),-100)
    def test_repo_zero(self): self.assertEqual(repo_specialness(-.01,-.01),0)
    def test_repo_nan(self):
        with self.assertRaises(ValueError): repo_specialness(float('nan'),0)
    def test_repo_bool(self):
        with self.assertRaises(ValueError): repo_specialness(True,0)
    def test_smooth_recover(self): self.assertAlmostEqual(unsmooth_one(.02,.01,.5),.03)
    def test_smooth_none(self): self.assertEqual(unsmooth_one(.02,.03,0),.02)
    def test_smooth_negative(self): self.assertAlmostEqual(unsmooth_one(-.02,.01,.5),-.05)
    def test_smooth_one(self):
        with self.assertRaises(ValueError): unsmooth_one(.02,.01,1)
    def test_smooth_negative_theta(self):
        with self.assertRaises(ValueError): unsmooth_one(0,0,-.1)
    def test_cat_half(self): self.assertAlmostEqual(cat_expected_loss(math.log(2),.5),.25)
    def test_cat_zero(self): self.assertEqual(cat_expected_loss(0,1),0)
    def test_cat_large(self): self.assertAlmostEqual(cat_expected_loss(100,.7),.7)
    def test_cat_negative(self):
        with self.assertRaises(ValueError): cat_expected_loss(-1,.5)
    def test_cat_lgd(self):
        with self.assertRaises(ValueError): cat_expected_loss(1,1.1)
    def test_dilution_itm(self): self.assertAlmostEqual(option_incremental_dilution(100,20,50,100),.1)
    def test_dilution_otm(self): self.assertEqual(option_incremental_dilution(100,20,120,100),0)
    def test_dilution_zero_strike(self): self.assertAlmostEqual(option_incremental_dilution(100,20,0,100),.2)
    def test_dilution_zero_shares(self):
        with self.assertRaises(ValueError): option_incremental_dilution(0,20,50,100)
    def test_dilution_negative_options(self):
        with self.assertRaises(ValueError): option_incremental_dilution(100,-20,50,100)
    def test_gap_band(self): self.assertEqual(limit_synthetic_gap(6,7,2,3,100,1,100),(3,5))
    def test_gap_discount(self): self.assertEqual(limit_synthetic_gap(6,7,2,3,100,.5,100),(6,10))
    def test_gap_negative(self): self.assertEqual(limit_synthetic_gap(2,3,6,7,100,1,100),(-5,-3))
    def test_gap_crossed(self):
        with self.assertRaises(ValueError): limit_synthetic_gap(7,6,2,3,100,1,100)
    def test_gap_zero_discount(self):
        with self.assertRaises(ValueError): limit_synthetic_gap(6,7,2,3,100,0,100)


if __name__ == '__main__':
    unittest.main()
