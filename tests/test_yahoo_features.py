import unittest
from datetime import date, timedelta
from importlib.util import find_spec

from test_backtest import _bar

from algotrading.short_ridge import forecast
from tools.yahoo_features import SYMBOLS, panel


class MarketFeatures(unittest.TestCase):
    def setUp(self):
        self.days = [date(2020, 1, 1) + timedelta(days=i) for i in range(300)]
        self.source = {
            s: {day: 100 + i * (k + 1) for i, day in enumerate(self.days)}
            for k, s in enumerate(SYMBOLS)
        }

    def test_release_lag(self):
        original = panel(self.source)
        self.assertEqual(original[0]["decision"], str(self.days[6]))
        self.assertAlmostEqual(original[0]["spy_5"], 0.05)
        self.assertAlmostEqual(original[0]["tech_spread_5"], 0.05)
        self.assertEqual(original[0]["yield_delta_5"], 35)
        for s in SYMBOLS:
            self.source[s][self.days[6]] = 99999
        changed = panel(self.source)
        self.assertEqual(original[0], changed[0])
        self.assertNotEqual(original[1], changed[1])

    def test_yield_may_lag_one_more_session(self):
        del self.source["^TNX"][self.days[5]]
        first = panel(self.source)[0]
        self.assertEqual(first["yield_as_of"], str(self.days[4]))
        self.assertEqual(first["yield_delta_5"], 28)
        del self.source["^TNX"][self.days[6]]
        with self.assertRaisesRegex(ValueError, "TNX"):
            panel(self.source)

    def test_missing_reference(self):
        del self.source["SPY"][self.days[5]]
        with self.assertRaisesRegex(ValueError, "SPY"):
            panel(self.source)

    @unittest.skipUnless(find_spec("numpy"), "research extra required")
    def test_baseline_matches_engine_and_later_observations_do_not_change_scores(self):
        from tools.market_feature_study import predictions
        from tools.yahoo_features import COLUMNS

        def external():
            return {
                date.fromisoformat(r["decision"]): tuple(r[k] for k in COLUMNS)
                for r in panel(self.source)
            }

        bars = {
            s: [_bar(s, d, 100 + i * (k + 1) + (i % 7)) for i, d in enumerate(self.days[:290])]
            for k, s in enumerate(["A", "B", "C"])
        }
        day = self.days[289]
        original = predictions(bars, day, external())
        baseline, _ = forecast(bars, day, 252, 5)
        for s, v in baseline.items():
            self.assertAlmostEqual(original["original"]["ridge"][s], v, places=12)
        for d in self.days[289:]:
            self.source["^VIX"][d] = 10000
        self.assertEqual(predictions(bars, day, external()), original)
