import unittest
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from algotrading.backtest import BacktestService
from algotrading.db import Database
from algotrading.models import MarketBar
from algotrading.regimes import REFERENCES, blend, classify, correlation
from algotrading.reporting import backtest_report
from algotrading.strategy_config import validate_parameters

DAYS = [date(2024, 1, 2) + timedelta(days=i - 275) for i in range(345)]
RULE = "regime-rotation"


def seed(path):
    db = Database(path / "test.sqlite3")
    db.initialize()
    bars = []
    for s in (*REFERENCES, "AAPL"):
        for i, d in enumerate(DAYS):
            p = (40 if i == 285 else 15) if s == "^VIX" else 100 + i
            bars.append(MarketBar(s, d, p, p, p, p, p, 10000, "yahoo"))
    db.insert_market_bars(bars)
    return db


class RegimeTests(unittest.TestCase):
    def test_signals(self):
        base = dict(
            above200=True,
            above50=True,
            above20=True,
            realized=0.1,
            vix=None,
            correlation=None,
            breadth=0.7,
            breadth_change=0,
            drawdown=0,
            recovery=0.01,
        )
        for changes, expected in [
            ({}, "Strong bullish"),
            (dict(above20=False), "Moderate bullish"),
            (dict(breadth_change=-0.2), "Weakening"),
            (dict(above200=False, above50=False), "Bearish"),
            (dict(drawdown=-0.12, breadth_change=0.15, recovery=0.03), "Recovery"),
            (dict(realized=0.4), "Severe stress"),
            (dict(drawdown=-0.2, correlation=0.8), "Severe stress"),
        ]:
            self.assertEqual(classify(base | changes), expected)
        p = list(range(1, 22))
        self.assertAlmostEqual(correlation([p, p]), 1)
        self.assertIsNone(correlation([p]))
        self.assertEqual(blend({"a": 1}, "b", 0.25), {"a": 0.75, "b": 0.25})
        self.assertEqual(blend({"a": 1}, "b", 1), {"b": 1})
        for rate in (0, 101):
            with self.assertRaises(ValueError):
                validate_parameters(RULE, {"transition_pct": rate})

    def test_close_only_and_fallback(self):
        with TemporaryDirectory() as tmp:
            db = seed(Path(tmp))
            service = BacktestService(db)
            events = []

            def run():
                r = service.run(
                    RULE, ["AAPL"], DAYS[275], DAYS[-1], 100000, {"top_n": 1}, "SPY", events.append
                )
                return backtest_report(db, r.run_id)

            with self.assertRaisesRegex(LookupError, "200 sessions"):
                service.run(RULE, ["AAPL"], DAYS[0], DAYS[100], 100000)
            with self.assertRaises(ValueError):
                service.resolve_selection(["^VIX"], DAYS[0], DAYS[-1])
            report = run()
            history = report["run"]["result_summary"]["regime_history"]
            self.assertEqual(history[1]["mix"], {"Strong bullish": 0.75, "Severe stress": 0.25})
            self.assertEqual(history[1]["date"], str(DAYS[285]))
            self.assertEqual(report["trades"][0]["execution_date"], DAYS[276])
            self.assertFalse(any(t["symbol"] == "^VIX" for t in report["trades"]))
            self.assertEqual(sum(e["type"] == "market_regime" for e in events), len(history))
            with db.connect() as conn:
                conn.execute(
                    "DELETE FROM market_bars WHERE symbol='^VIX' AND trading_date>=?",
                    (str(DAYS[295]),),
                )
                conn.execute(
                    "UPDATE market_bars SET adjusted_close=1,close=1 WHERE symbol='SPY' AND trading_date>=?",
                    (str(DAYS[295]),),
                )
            changed = run()["run"]["result_summary"]
            self.assertEqual(history[:2], changed["regime_history"][:2])
            self.assertIsNone(changed["regime_history"][2]["signals"]["vix"])
            self.assertTrue(any("VIX missing" in w for w in changed["warnings"]))
