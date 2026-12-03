"""QSI-196..200: research proxies only; no market data or execution."""
import math
import unittest


def finite(*xs):
    if not all(math.isfinite(x) for x in xs):
        raise ValueError('nonfinite input')


def days_to_cover(short_shares, average_daily_volume):
    finite(short_shares, average_daily_volume)
    if short_shares < 0 or average_daily_volume <= 0:
        raise ValueError('invalid shares or volume')
    return short_shares / average_daily_volume


def maturity_weighted_supply(amounts, years, annual_nominal_gdp):
    """Face-value maturity-years / annual GDP; not DV01 or exact paper replica."""
    a, y = tuple(amounts), tuple(years)
    finite(*a, *y, annual_nominal_gdp)
    if not a or len(a) != len(y) or min(a+y) < 0 or annual_nominal_gdp <= 0:
        raise ValueError('invalid supply inputs')
    return math.fsum(v*t for v,t in zip(a,y)) / annual_nominal_gdp


def dollar_roll_specialness(repo_rate, implied_roll_rate):
    """Decimal annualized rates on consistent basis; output bp, not PnL."""
    finite(repo_rate, implied_roll_rate)
    return 10000 * (repo_rate - implied_roll_rate)


def no_media_indicator(article_count, archive_complete):
    """Zero is meaningful only for a successfully observed coverage window."""
    if type(article_count) is not int or article_count < 0 or archive_complete is not True:
        raise ValueError('invalid or incomplete coverage')
    return int(article_count == 0)


def industrial_power_yoy(current, previous_year):
    finite(current, previous_year)
    if current < 0 or previous_year <= 0:
        raise ValueError('invalid electricity usage')
    return current / previous_year - 1


class Tests(unittest.TestCase):
    def test_dtc_normal(self): self.assertEqual(days_to_cover(120,20),6)
    def test_dtc_zero(self): self.assertEqual(days_to_cover(0,20),0)
    def test_dtc_bad(self):
        with self.assertRaises(ValueError): days_to_cover(10,0)
    def test_dtc_nan(self):
        with self.assertRaises(ValueError): days_to_cover(float('nan'),20)
    def test_supply_normal(self): self.assertEqual(maturity_weighted_supply([10,20],[1,5],100),1.1)
    def test_supply_zero(self): self.assertEqual(maturity_weighted_supply([0],[5],100),0)
    def test_supply_length(self):
        with self.assertRaises(ValueError): maturity_weighted_supply([1,2],[1],10)
    def test_supply_gdp(self):
        with self.assertRaises(ValueError): maturity_weighted_supply([1],[1],0)
    def test_roll_positive(self): self.assertAlmostEqual(dollar_roll_specialness(.05,.04),100)
    def test_roll_negative(self): self.assertAlmostEqual(dollar_roll_specialness(.04,.05),-100)
    def test_roll_zero(self): self.assertEqual(dollar_roll_specialness(.05,.05),0)
    def test_roll_nan(self):
        with self.assertRaises(ValueError): dollar_roll_specialness(.05,float('nan'))
    def test_media_zero(self): self.assertEqual(no_media_indicator(0,True),1)
    def test_media_positive(self): self.assertEqual(no_media_indicator(3,True),0)
    def test_media_missing(self):
        with self.assertRaises(ValueError): no_media_indicator(0,False)
    def test_media_bad(self):
        with self.assertRaises(ValueError): no_media_indicator(-1,True)
    def test_power_up(self): self.assertAlmostEqual(industrial_power_yoy(110,100),.1)
    def test_power_down(self): self.assertAlmostEqual(industrial_power_yoy(80,100),-.2)
    def test_power_zero(self):
        with self.assertRaises(ValueError): industrial_power_yoy(10,0)
    def test_power_negative(self):
        with self.assertRaises(ValueError): industrial_power_yoy(-1,100)


if __name__ == '__main__':
    unittest.main(verbosity=2)
