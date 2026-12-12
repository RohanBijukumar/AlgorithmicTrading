import tempfile
import unittest
from datetime import date
from pathlib import Path

from test_backtest import seeded_backtest_db

from algotrading.backtest import BacktestService, retained_leaders, volatility_scale
from algotrading.strategy_config import validate_parameters


class ControlTests(unittest.TestCase):
    def test_retention_replacement_and_short_list(self):
        self.assertEqual(retained_leaders(["A", "B", "C", "D"], {"C", "D"}, 2, 1), ["C", "A"])
        self.assertEqual(retained_leaders(["A", "B", "C", "D"], {"C", "D"}, 2, 0), ["A", "B"])
        self.assertEqual(retained_leaders(["A"], {"A", "D"}, 2, 5), ["A"])

    def test_portfolio_risk_uses_joint_observations(self):
        a = [0.02, -0.02, 0.02, -0.02]
        self.assertLess(volatility_scale([a, a], 15), 0.5)
        self.assertEqual(volatility_scale([a, [-v for v in a]], 15), 1)
        self.assertEqual(volatility_scale([[0.001, 0.001]], 10), 1)
        self.assertEqual(volatility_scale([], 15), 0)

    def test_validation(self):
        for name, params in [
            ("risk-momentum", {"lookback_days": 21}),
            ("risk-momentum", {"volatility_days": 1}),
            ("buffered-momentum", {"volatility_target_pct": 10}),
            ("momentum", {"rank_buffer": 1}),
        ]:
            with self.assertRaises(ValueError):
                validate_parameters(name, params)

    def test_new_rules_trade_only_after_warmup_and_save(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = seeded_backtest_db(Path(tmp))
            service = BacktestService(db)
            for rule in ["risk-momentum", "buffered-momentum"]:
                params = {"top_n": 2, "lookback_days": 10, "rebalance_days": 1, "skip_days": 2}
                if rule == "risk-momentum":
                    params.update(volatility_days=20, volatility_target_pct=10)
                r = service.run(
                    rule,
                    ["AAPL", "MSFT", "APP"],
                    date(2024, 1, 2),
                    date(2024, 2, 20),
                    100000,
                    params,
                )
                trades = db.get_trades(db.get_portfolio(r.portfolio_name)["id"])
                self.assertEqual(
                    min(t.execution_date for t in trades),
                    date(2024, 1, 23 if rule == "risk-momentum" else 13),
                )

    def test_trend_routes_unused_weight_only_to_explicit_reserve(self):
        from datetime import timedelta

        from test_backtest import _bar

        with tempfile.TemporaryDirectory() as tmp:
            db = seeded_backtest_db(Path(tmp))
            start = date(2024, 1, 2)
            db.insert_market_bars(
                [
                    _bar(s, start + timedelta(days=i), 120 - i if s == "MSFT" else 100)
                    for s in ("MSFT", "SHY")
                    for i in range(30)
                ]
            )
            service = BacktestService(db)
            for basket in (["MSFT", "SHY"], ["MSFT"]):
                r = service.run(
                    "multi-horizon-trend",
                    basket,
                    start + timedelta(days=8),
                    start + timedelta(days=28),
                    10000,
                    {"lookback_days": 8, "rebalance_days": 2},
                )
                trades = db.get_trades(db.get_portfolio(r.portfolio_name)["id"])
                self.assertEqual({t.symbol for t in trades}, {"SHY"} if "SHY" in basket else set())
            with self.assertRaisesRegex(ValueError, "besides"):
                service.run(
                    "multi-horizon-trend", ["SHY"], start, start + timedelta(days=29), 10000
                )
            r = service.run(
                "buffered-momentum",
                ["MSFT"],
                start,
                start + timedelta(days=28),
                10000,
                {"lookback_days": 8, "skip_days": 1, "rebalance_days": 2, "positive_only": 1},
            )
            self.assertFalse(db.get_trades(db.get_portfolio(r.portfolio_name)["id"]))

    def test_brake_requires_spy_and_preserves_normal_reserve(self):
        from datetime import timedelta

        from test_backtest import _bar

        from algotrading.engine import preflight

        with tempfile.TemporaryDirectory() as tmp:
            db = seeded_backtest_db(Path(tmp))
            b = BacktestService(db)
            start = date(2024, 1, 15)
            end = date(2024, 2, 10)
            params = {
                "lookback_days": 8,
                "skip_days": 2,
                "market_window": 5,
                "top_n": 1,
                "rebalance_days": 1,
                "cash_reserve_pct": 15,
                "weak_cash_pct": 50,
            }
            events = []
            b.run("market-brake", ["AAPL"], start, end, 10000, params, "MSFT", events.append)
            self.assertEqual(
                {e["cash_reserve_pct"] for e in events if e["type"] == "market_regime"}, {15}
            )
            db.insert_market_bars(
                [_bar("SPY", date(2024, 1, 2) + timedelta(days=i), 400 - i) for i in range(60)]
            )
            events = []
            run = b.run("market-brake", ["AAPL"], start, end, 10000, params, "MSFT", events.append)
            self.assertEqual(
                {e["cash_reserve_pct"] for e in events if e["type"] == "market_regime"}, {50}
            )
            trade = db.get_trades(db.get_portfolio(run.portfolio_name)["id"])[0]
            self.assertLessEqual(-trade.cash_impact, 5000)
            with db.transaction() as conn:
                conn.execute("DELETE FROM market_bars WHERE symbol='SPY'")
            checked = preflight(b, "market-brake", ["AAPL"], start, end, 10000, params)
            self.assertFalse(checked["ready"])
            self.assertIn("SPY", checked["reference_error"])
            with self.assertRaisesRegex(LookupError, "SPY"):
                b.run("market-brake", ["AAPL"], start, end, 10000, params)
