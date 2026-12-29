"""QSI 331-335. Research primitives only; no data or trading access."""
import math
import unittest


def finite(x):
    x = float(x)
    if not math.isfinite(x):
        raise ValueError('nonfinite input')
    return x


def swing_residual_dilution(nav, redemption, liquidation_cost, swing):
    n, r, c, s = map(finite, (nav, redemption, liquidation_cost, swing))
    if not (n > r >= 0 and c >= 0 and 0 <= s <= 1):
        raise ValueError('invalid redemption scenario')
    return finite((c - r * s) / (n - r))


def tick_constraint(tick, reference_spread):
    t, s = map(finite, (tick, reference_spread))
    if min(t, s) <= 0:
        raise ValueError('positive tick and spread required')
    return finite(t / s)


def covenant_headroom(actual, threshold, maximum):
    a, t = map(finite, (actual, threshold))
    if t <= 0 or type(maximum) is not bool:
        raise ValueError('invalid covenant')
    return finite((t - a if maximum else a - t) / t)


def mortgage_lockin_gap(market_rate, existing_rate):
    m, e = map(finite, (market_rate, existing_rate))
    if min(m, e) < 0:
        raise ValueError('negative mortgage rate')
    return finite(max(m - e, 0))


def award_materiality(new_obligation, equity_value):
    a, v = map(finite, (new_obligation, equity_value))
    if a < 0 or v <= 0:
        raise ValueError('invalid award or equity value')
    return finite(a / v)


class TestPrimitives(unittest.TestCase):
    pass


def add_case(name, fn, args, expected):
    def test(self):
        if expected is None:
            with self.assertRaises(ValueError):
                fn(*args)
        else:
            self.assertAlmostEqual(fn(*args), expected)
    setattr(TestPrimitives, 'test_' + name, test)


for name, fn, cases in [
    ('swing', swing_residual_dilution, [((100, 20, 1, .02), .0075), ((100, 20, 1, .05), 0), ((100, 20, 1, .1), -.0125), ((100, 100, 1, .02), None), ((100, 20, float('nan'), .02), None)]),
    ('tick', tick_constraint, [((.05, .02), 2.5), ((.01, .05), .2), ((.05, .05), 1), ((0, .02), None), ((.05, float('inf')), None)]),
    ('covenant', covenant_headroom, [((3, 4, True), .25), ((5, 4, True), -.25), ((2, 2, False), 0), ((3, 2, False), .5), ((3, 0, True), None)]),
    ('lockin', mortgage_lockin_gap, [((.07, .03), .04), ((.03, .07), 0), ((.04, .04), 0), ((-.01, .03), None), ((float('nan'), .03), None)]),
    ('award', award_materiality, [((20, 100), .2), ((0, 100), 0), ((200, 100), 2), ((-1, 100), None), ((20, 0), None)]),
]:
    for i, (args, expected) in enumerate(cases, 1):
        add_case(f'{name}_{i}', fn, args, expected)


if __name__ == '__main__':
    unittest.main(verbosity=2)
