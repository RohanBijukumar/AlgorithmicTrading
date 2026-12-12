import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from test_backtest import seeded_backtest_db
from test_market_caps import payload

from algotrading.backtest import BacktestService
from algotrading.db import utc_now
from algotrading.engine import preflight
from algotrading.market_caps import MarketCapService
from algotrading.portfolio import PortfolioService
from algotrading.updates import update_plan


class HistoricalSelectionTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = seeded_backtest_db(Path(folder.name))
        self.service = BacktestService(self.db)
        self.caps = MarketCapService(self.db)
        self.start = date(2024, 1, 2)
        self.end = date(2024, 1, 10)
        self.caps.import_history(
            {
                "source": "test data",
                "snapshots": {
                    "2023-12-29": {"MSFT": 100, "APP": 200, "AAPL": 120},
                    "2024-01-05": {"MSFT": 1000, "APP": 10, "AAPL": 120},
                },
                "listings": {
                    "APP": {"listed_on": "2024-01-04"},
                    "AAPL": {"exit_on": "2024-01-05", "exit_price": 0},
                },
            }
        )

    def test_top_is_fixed_before_first_signal_and_never_uses_future_or_current_caps(self):
        self.db.deactivate_symbol("AAPL")
        self.caps.refresh(payload([("MSFT", "Microsoft", 99999)]))
        result = self.service.run("buy-and-hold", ["@TOP1"], self.start, self.end, 10000)
        summary = json.loads(self.db.get_backtest_run(result.run_id)["result_summary_json"])
        self.assertEqual(summary["symbols"], ["AAPL"])
        self.assertEqual(summary["market_cap_snapshot"]["as_of"], "2023-12-29")
        self.assertEqual(
            self.service.resolve_selection(["@top1"], date(2024, 1, 5), self.end)[0], ["MSFT"]
        )
        for day in (date(2023, 12, 28), date(2024, 2, 1)):
            with self.assertRaisesRegex(ValueError, "snapshot"):
                self.service.resolve_selection(["@top1"], day, self.end)
        with self.assertRaisesRegex(ValueError, "only 2"):
            self.service.resolve_selection(["@top3"], self.start, self.end)

    def test_research_stays_inside_ranked_basket(self):
        result = self.service.run(
            "agentic-research",
            ["@top1"],
            date(2024, 1, 5),
            date(2024, 2, 20),
            10000,
            {"lookback_days": 20, "research_interval_days": 5},
        )
        portfolio_id = self.db.get_portfolio(result.portfolio_name)["id"]
        decisions = self.db.list_research_decisions(portfolio_id)
        self.assertEqual({r["symbol"] for r in decisions}, {"MSFT"})

    def test_exit_settlement_and_later_ipo(self):
        self.caps.import_history(
            {"source": "test", "listings": {"AAPL": {"exit_on": "2024-01-05", "exit_price": 17}}}
        )
        result = self.service.run(
            "equal-weight", ["@universe"], self.start, self.end, 10000, {"rebalance_days": 1}
        )
        trades = self.db.get_trades(self.db.get_portfolio(result.portfolio_name)["id"])
        self.assertEqual(
            min(t.execution_date for t in trades if t.symbol == "APP"), date(2024, 1, 5)
        )
        exit_trades = [
            t for t in trades if t.symbol == "AAPL" and t.execution_date >= date(2024, 1, 5)
        ]
        self.assertEqual(
            [(t.side, t.execution_price, t.fees) for t in exit_trades], [("sell", 17, 0)]
        )
        self.assertTrue(
            PortfolioService(self.db).audit(result.portfolio_name, self.end)["reconciled"]
        )

    def test_zero_recovery_is_recorded_even_if_only_symbol_exits(self):
        result = self.service.run("buy-and-hold", ["@top1"], self.start, self.end, 10000)
        state = PortfolioService(self.db).state(result.portfolio_name)
        self.assertFalse(state.holdings)
        self.assertLess(state.cash, 150)
        self.assertEqual(result.metrics["end_value"], state.cash)

    def test_missing_member_is_not_replaced(self):
        self.caps.import_history(
            {
                "source": "test",
                "snapshots": {"2024-01-02": {"GONE": 9999, "MSFT": 900, "AAPL": 800}},
            }
        )
        check = preflight(self.service, "buy-and-hold", ["@top2"], self.start, self.end)
        self.assertEqual(check["requested_symbols"], ["GONE", "MSFT"])
        self.assertFalse(check["ready"])
        starts, _, _ = update_plan(
            self.db,
            utc_now(),
            {"historical": True, "symbols": ["GONE"], "from": str(self.start), "to": str(self.end)},
        )
        self.assertIn("GONE", starts)
        with self.assertRaisesRegex(LookupError, "GONE"):
            self.service.run("buy-and-hold", ["@top2"], self.start, self.end, 1000)

    def test_bad_import_preserves_history(self):
        with self.assertRaises(ValueError):
            self.caps.import_history(
                {
                    "source": "bad",
                    "snapshots": {"2023-12-29": {"MSFT": 1}},
                    "listings": {"APP": {"exit_on": "2024-01-06"}},
                }
            )
        self.assertEqual(self.caps.historical(1, self.start)[0], ["AAPL"])
