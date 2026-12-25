import math
import unittest


def finite(x):
    x = float(x)
    if not math.isfinite(x):
        raise ValueError('nonfinite input')
    return x


def issue_concession(comparable_price, offer_price):
    p, o = map(finite, (comparable_price, offer_price))
    if min(p, o) <= 0:
        raise ValueError('positive prices required')
    return finite((p - o) / o)


def shareholder_distraction(weights, shock_scores):
    w, s = list(map(finite, weights)), list(map(finite, shock_scores))
    if not w or len(w) != len(s) or min(w) < 0 or min(s) < 0:
        raise ValueError('invalid weights or shock scores')
    total = math.fsum(w)
    if total <= 0:
        raise ValueError('zero ownership weight')
    return finite(math.fsum(a / total * b for a, b in zip(w, s)))


def tournament_lag(peer_percentile):
    p = finite(peer_percentile)
    if not 0 <= p <= 1:
        raise ValueError('percentile outside [0,1]')
    return max(0.0, 0.5 - p)


def margin_cash_call(contracts, old_margin, new_margin):
    n, a, b = map(finite, (contracts, old_margin, new_margin))
    if not n.is_integer() or min(a, b) < 0:
        raise ValueError('invalid contracts or margin')
    return finite(abs(n) * (b - a))


def muni_insurance_gap(uninsured_yield, insured_yield):
    u, i = map(finite, (uninsured_yield, insured_yield))
    return finite(10000 * (u - i))


CASES = [
    (issue_concession, (101, 100), .01),
    (issue_concession, (99, 100), -.01),
    (issue_concession, (100, 100), 0),
    (issue_concession, (100, 0), ValueError),
    (issue_concession, (float('nan'), 100), ValueError),
    (shareholder_distraction, ([1, 3], [2, 0]), .5),
    (shareholder_distraction, ([0, 1], [8, 2]), 2),
    (shareholder_distraction, ([0, 0], [1, 2]), ValueError),
    (shareholder_distraction, ([1], [1, 2]), ValueError),
    (shareholder_distraction, ([-1, 2], [1, 2]), ValueError),
    (tournament_lag, (.2,), .3),
    (tournament_lag, (.5,), 0),
    (tournament_lag, (1,), 0),
    (tournament_lag, (-.1,), ValueError),
    (tournament_lag, (float('inf'),), ValueError),
    (margin_cash_call, (10, 4000, 5000), 10000),
    (margin_cash_call, (-10, 4000, 5000), 10000),
    (margin_cash_call, (10, 5000, 4000), -10000),
    (margin_cash_call, (1.5, 4000, 5000), ValueError),
    (margin_cash_call, (10, -1, 5000), ValueError),
    (muni_insurance_gap, (.04, .039), 10),
    (muni_insurance_gap, (.039, .04), -10),
    (muni_insurance_gap, (.04, .04), 0),
    (muni_insurance_gap, (-.01, -.02), 100),
    (muni_insurance_gap, (float('inf'), .04), ValueError),
]


def make_test(fn, args, expected):
    def test(self):
        if expected is ValueError:
            with self.assertRaises(ValueError):
                fn(*args)
        else:
            self.assertAlmostEqual(fn(*args), expected, places=9)
    return test


class TestPrimitives(unittest.TestCase):
    pass


for idx, (fn, args, expected) in enumerate(CASES):
    setattr(TestPrimitives, f'test_{idx:02d}_{fn.__name__}', make_test(fn, args, expected))


if __name__ == '__main__':
    unittest.main(verbosity=2)
