import tempfile
import unittest
from datetime import date
from pathlib import Path

from test_backtest import seeded_backtest_db

from algotrading.backtest import BacktestService, Order
from algotrading.market_window import MarketWindow
from tools.robustness import CAPITAL, SEEDS, degrade, replay, scenarios


class StudyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = seeded_backtest_db(Path(tmp.name))
        self.start = date(2024, 1, 2)
        self.end = date(2024, 2, 20)
        self.window = MarketWindow(self.db, ["SPY", "AAPL"], self.end)
        self.days = self.window.trading_dates(self.start, self.end, ["SPY"])

    def test_base_matches_production_before_liquidation(self):
        out = replay(self.window, self.days, ["SPY"], "buy-and-hold", "base", 42, {})
        self.assertEqual(self.db.list_backtest_runs(1), [])
        run = BacktestService(self.db).run("buy-and-hold", ["SPY"], self.start, self.end, CAPITAL)
        (trade,) = self.db.get_trades(self.db.get_portfolio(run.portfolio_name)["id"])
        terminal = self.db.get_bars("SPY", self.end, self.end)[0].close * trade.shares
        self.assertAlmostEqual(out["values"][-1] + 1 + terminal * 0.0005, run.metrics["end_value"])

    def test_extra_session_delay(self):
        out = replay(self.window, self.days, ["SPY"], "buy-and-hold", "delay", 42, {})
        self.assertEqual(out["values"][:2], [CAPITAL, CAPITAL])
        self.assertLess(out["values"][2], CAPITAL)

    def test_draws_are_paired_by_symbol_and_seed(self):
        orders = [Order(str(i), "buy", 100) for i in range(1000)]
        filled, m, p = degrade(orders, self.start, 7)
        self.assertEqual(degrade(orders[::-1], self.start, 7), (filled[::-1], m, p))
        self.assertGreater(m, 0)
        self.assertEqual(sum(o.shares == 50 for o in filled), p)
        self.assertNotEqual(filled, degrade(orders, self.start, 19)[0])
        self.assertEqual(
            {s for case, s in scenarios("nn-pattern") if case == "refit"}, set(SEEDS) | {"shuffled"}
        )

    def test_discovery_ranks_entire_list_and_breaks_ties_by_symbol(self):
        from types import SimpleNamespace
        from unittest.mock import patch

        from tools.robustness_checks import RankedDiscovery

        ctx = SimpleNamespace(
            db=self.window,
            start=self.start,
            current_date=self.start,
            symbols=["SPY", "AAPL"],
            parameters={"research_interval_days": 63, "lookback_days": 2, "top_n": 1},
        )
        with (
            patch.object(self.window, "contiguous_bars", return_value=[1, 2, 3]),
            patch("tools.robustness_checks._agentic_research_score", return_value=1),
            patch("tools.robustness_checks._weighted_orders", side_effect=lambda _, w: w),
        ):
            self.assertEqual(RankedDiscovery().generate_orders(ctx), {"AAPL": 1})
            ctx.symbols.reverse()
            self.assertEqual(RankedDiscovery().generate_orders(ctx), {"AAPL": 1})
