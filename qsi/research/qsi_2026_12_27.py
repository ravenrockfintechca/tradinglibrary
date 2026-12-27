"""QSI-316..320: research proxies only, no orders or market backtest."""
import math
import unittest


def finite(x):
    if isinstance(x, bool):
        raise ValueError("boolean is not numeric")
    x = float(x)
    if not math.isfinite(x):
        raise ValueError("nonfinite input or result")
    return x


def takeover_probability(features, coefficients, intercept=0):
    x, b = list(map(finite, features)), list(map(finite, coefficients))
    if not x or len(x) != len(b):
        raise ValueError("unaligned model inputs")
    z = finite(math.fsum([finite(intercept)] + [finite(a*c) for a, c in zip(x, b)]))
    e = math.exp(-abs(z))
    return 1/(1+e) if z >= 0 else e/(1+e)


def family_priority(fee_rank, performance_rank):
    f, p = map(finite, (fee_rank, performance_rank))
    if not (0 <= f <= 1 and 0 <= p <= 1):
        raise ValueError("invalid percentile")
    return (f+p)/2


def muni_execution_markup(customer_price, benchmark_price):
    p, b = map(finite, (customer_price, benchmark_price))
    if min(p, b) <= 0:
        raise ValueError("nonpositive price")
    return finite((p-b)/b*10000)


def analyst_link_momentum(peer_returns, shared_counts):
    r, w = list(map(finite, peer_returns)), list(map(finite, shared_counts))
    if not r or len(r) != len(w) or any(x < -1 for x in r):
        raise ValueError("invalid peer returns")
    if any(x < 0 or not x.is_integer() for x in w):
        raise ValueError("invalid overlap counts")
    total = finite(math.fsum(w))
    if total <= 0:
        raise ValueError("no links")
    return finite(math.fsum(a*(b/total) for a, b in zip(r, w)))


def lending_adjusted_fee(expense_ratio, net_lending_income, average_nav):
    e, i, n = map(finite, (expense_ratio, net_lending_income, average_nav))
    if e < 0 or n <= 0:
        raise ValueError("invalid expense or NAV")
    return finite(e-i/n)


CASES = [
    (takeover_probability, ([0], [1]), .5),
    (takeover_probability, ([1], [2]), .8807970779778823),
    (takeover_probability, ([-1000], [1]), 0),
    (takeover_probability, ([1, 2], [1]), ValueError),
    (takeover_probability, ([math.nan], [1]), ValueError),
    (family_priority, (.8, .2), .5),
    (family_priority, (0, 0), 0),
    (family_priority, (1, 1), 1),
    (family_priority, (-.1, .5), ValueError),
    (family_priority, (True, .5), ValueError),
    (muni_execution_markup, (101, 100), 100),
    (muni_execution_markup, (99, 100), -100),
    (muni_execution_markup, (100, 100), 0),
    (muni_execution_markup, (100, 0), ValueError),
    (muni_execution_markup, (math.inf, 100), ValueError),
    (analyst_link_momentum, ([.1, -.1], [3, 1]), .05),
    (analyst_link_momentum, ([.2, -.1], [0, 2]), -.1),
    (analyst_link_momentum, ([.1], [0]), ValueError),
    (analyst_link_momentum, ([.1], [1, 2]), ValueError),
    (analyst_link_momentum, ([.1], [1.5]), ValueError),
    (lending_adjusted_fee, (.002, 50000, 100000000), .0015),
    (lending_adjusted_fee, (.001, 200000, 100000000), -.001),
    (lending_adjusted_fee, (.002, -10000, 100000000), .0021),
    (lending_adjusted_fee, (.002, 0, 0), ValueError),
    (lending_adjusted_fee, (-.001, 0, 100), ValueError),
]


class TestPrimitives(unittest.TestCase):
    pass


def make_test(fn, args, expected):
    def test(self):
        if expected is ValueError:
            with self.assertRaises(ValueError):
                fn(*args)
        else:
            self.assertAlmostEqual(fn(*args), expected, places=12)
    return test


for idx, (fn, args, expected) in enumerate(CASES, 1):
    setattr(TestPrimitives, f"test_{idx:02d}_{fn.__name__}", make_test(fn, args, expected))

if __name__ == "__main__":
    unittest.main()
