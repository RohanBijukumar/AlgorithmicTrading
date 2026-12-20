import json
import tempfile
import unittest
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from algotrading.backtest import BacktestService
from algotrading.db import Database
from algotrading.models import MarketBar
from algotrading.short_ridge import forecast
from algotrading.strategy_config import validate_parameters

START = date(2020, 1, 1)


def series(symbol, k):
    bars = []
    for i in range(160):
        p = 100 + i * k / 10 + (i * k) % 7
        bars.append(
            MarketBar(symbol, START + timedelta(days=i), p - 1, p + 2, p - 2, p, p, 100000, "yahoo")
        )
    return bars


class RidgeTests(unittest.TestCase):
    def test_embargo(self):
        bars = {s: series(s, i + 1) for i, s in enumerate(["SPY", "QQQ", "IWM"])}
        day = bars["SPY"][-1].trading_date
        scores, audit = forecast(bars, day, 60, 5)
        self.assertEqual(audit["rows"], 36)
        self.assertEqual(audit["last_label"], str(day - timedelta(days=1)))
        bars["SPY"][-1] = replace(bars["SPY"][-1], open=20)
        changed, fresh = forecast(bars, day, 60, 5)
        self.assertEqual(fresh, audit)
        self.assertNotEqual(changed, scores)
        bars["SPY"].pop(-3)
        with self.assertRaisesRegex(ValueError, "aligned"):
            forecast(bars, day, 60, 5)

    def test_future_changes_cannot_change_prior_fits_or_account(self):
        def run(folder, stop, poison):
            db = Database(Path(folder) / "ridge.db")
            db.initialize()
            bars = []
            for i, s in enumerate(["SPY", "QQQ", "IWM"]):
                for j, b in enumerate(series(s, i + 1)):
                    if poison and j > 120 and s == "QQQ":
                        b = replace(b, adjusted_close=10000)
                    bars.append(b)
            db.insert_market_bars(bars)
            events = []
            with patch("algotrading.walk_forward.load_registry", side_effect=AssertionError):
                r = BacktestService(db).run(
                    "short-ridge",
                    ["SPY", "QQQ", "IWM"],
                    START + timedelta(days=90),
                    START + timedelta(days=stop),
                    100000,
                    dict(lookback_days=60, top_n=2, rebalance_days=3),
                    progress=events.append,
                )
            self.assertGreater(r.trades_executed, 0)
            fits = json.loads(db.get_backtest_run(r.run_id)["result_summary_json"])["rolling_fits"]
            self.assertTrue(all(f["last_label"] < f["decision"] for f in fits))
            return fits, [e["total_value"] for e in events if e["type"] == "daily_return"]

        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            fits, wealth = run(a, 120, False)
            later, values = run(b, 159, True)
            self.assertEqual(len(fits), 10)
            self.assertEqual(later[: len(fits)], fits)
            self.assertEqual(values[: len(wealth)], wealth)

    def test_exit_age_counts_from_fills_and_takes_priority_over_retention(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "exit.db")
            db.initialize()
            db.insert_market_bars(series("SPY", 1) + series("QQQ", 2))
            events = []
            start = START + timedelta(days=90)
            with patch(
                "algotrading.short_ridge.forecast", return_value=({"SPY": 1, "QQQ": 0}, {"rows": 1})
            ):
                BacktestService(db).run(
                    "short-ridge",
                    ["SPY", "QQQ"],
                    start,
                    start + timedelta(days=19),
                    100000,
                    dict(
                        lookback_days=60,
                        top_n=1,
                        rebalance_days=5,
                        switch_bps=100,
                        exit_after_days=10,
                        ridge_risk_pct=5,
                    ),
                    progress=events.append,
                )
            trades = [e for e in events if e["type"] == "trade"]
            self.assertEqual(trades[0]["date"], str(start + timedelta(days=1)))
            self.assertLess(trades[0]["shares"] * trades[0]["execution_price"], 50000)
            self.assertTrue(
                any(
                    e["side"] == "sell"
                    and e["symbol"] == "SPY"
                    and e["date"] == str(start + timedelta(days=11))
                    for e in trades
                )
            )
            self.assertTrue(
                any(
                    e["symbol"] == "QQQ" and e["date"] == str(start + timedelta(days=11))
                    for e in trades
                )
            )

    def test_bounds(self):
        for params in [dict(lookback_days=59), dict(rebalance_days=11)]:
            with self.assertRaises(ValueError):
                validate_parameters("short-ridge", params)
