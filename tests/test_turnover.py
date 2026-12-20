import tempfile
import unittest
from datetime import date
from pathlib import Path

from test_backtest import seeded_backtest_db

from algotrading.backtest import BacktestService
from algotrading.short_signals import path_scores, threshold_leaders
from algotrading.strategy_config import validate_parameters


class TurnoverTests(unittest.TestCase):
    def test_switch_threshold_only_protects_eligible_holdings(self):
        scores = {"A": 0.01, "B": 0, "C": -0.04}
        self.assertEqual(threshold_leaders(scores, {"B", "D"}, 1, 100), ["B"])
        self.assertEqual(threshold_leaders(scores, {"B"}, 1, 99), ["A"])
        self.assertEqual(threshold_leaders({"A": 0, "B": 0}, {"B"}, 1, 0), ["A"])
        self.assertEqual(threshold_leaders(scores, {"C"}, 2, 100), ["A", "B"])

    def test_price_path(self):
        self.assertEqual(path_scores([5] * 5), (0, 0, 0))
        self.assertEqual(path_scores([1, 2, 3, 4, 5])[0], 1)
        self.assertEqual(path_scores([5, 4, 3, 2, 1])[0], -1)
        self.assertLess(path_scores([1, 4, 2, 3, 5])[0], 1)
        self.assertGreater(path_scores([10, 14, 13, 12, 11])[1], 0)
        for a, b in zip(path_scores([10, 14, 13, 12, 11]), path_scores([20, 28, 26, 24, 22])):
            self.assertAlmostEqual(a, b)

    def test_controls(self):
        for rule, kwargs in [
            ("trend-pullback", {"lookback_days": 3}),
            ("short-ridge", {"switch_bps": -1}),
            ("momentum", {"switch_bps": 1}),
        ]:
            with self.assertRaises(ValueError):
                validate_parameters(rule, kwargs)

    def test_path_strategies_trade_after_warmup(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = seeded_backtest_db(Path(tmp))
            for rule in ("efficient-trend", "trend-pullback"):
                events = []
                BacktestService(db).run(
                    rule,
                    ["AAPL", "MSFT", "APP"],
                    date(2024, 1, 2),
                    date(2024, 2, 20),
                    10000,
                    dict(top_n=2),
                    progress=events.append,
                )
                trades = [e for e in events if e["type"] == "trade"]
                self.assertEqual(trades[0]["date"], "2024-01-23")
