import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from test_backtest import seeded_backtest_db

from algotrading.activity import activity_downloads
from algotrading.backtest import BacktestService
from algotrading.market_caps import MarketCapService


class ActivityTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = seeded_backtest_db(Path(folder.name))
        self.service = BacktestService(self.db)
        self.start = date(2024, 2, 2)
        self.end = date(2024, 2, 10)
        with self.db.transaction() as conn:
            conn.execute("UPDATE market_bars SET volume=1500 WHERE symbol='MSFT'")
            conn.execute("UPDATE market_bars SET adjusted_close=1 WHERE symbol='AAPL'")
            conn.execute("""UPDATE market_bars SET volume=99999999 WHERE symbol='APP'
                AND (trading_date >= '2024-02-02' OR trading_date < '2024-01-03')""")

    def select(self, key):
        return self.service.resolve_selection([key], self.start, self.end)

    def test_common_sessions_exclude_start_older_bars_and_funds(self):
        stocks, ranking = self.select("@Liquid3")
        self.assertEqual(stocks, ["AAPL", "MSFT", "APP"])
        self.assertEqual(ranking["from"], "2024-01-03")
        self.assertEqual(ranking["as_of"], "2024-02-01")
        self.assertEqual(self.select("@volume3")[0], ["MSFT", "AAPL", "APP"])
        self.assertEqual(self.service.sync_symbols(["@volume1"], self.start), ["MSFT"])
        self.assertNotIn("MSFT", activity_downloads(self.db, self.start)["symbols"])

    def test_average_of_products_and_saved_ranking(self):
        with self.db.transaction() as conn:
            conn.execute("""UPDATE market_bars SET close=1,volume=4000 WHERE symbol='APP'""")
            conn.execute("""UPDATE market_bars SET close=500,volume=1 WHERE symbol='APP'
                AND trading_date<'2024-01-18'""")
        result = self.service.run("equal-weight", ["@liquid2"], self.start, self.end, 10000)
        summary = json.loads(self.db.get_backtest_run(result.run_id)["result_summary_json"])
        self.assertEqual(summary["symbols"], ["AAPL", "MSFT"])
        self.assertEqual(summary["ranking"]["metric"], "dollar volume")
        self.assertNotIn("market_cap_snapshot", summary)

    def test_gaps_listings_and_exits(self):
        with self.db.transaction() as conn:
            conn.execute(
                "DELETE FROM market_bars WHERE symbol='MSFT' AND trading_date='2024-01-25'"
            )
        self.assertIn("MSFT", activity_downloads(self.db, self.start)["symbols"])
        self.assertEqual(self.select("@volume2")[0], ["AAPL", "APP"])
        MarketCapService(self.db).import_history(
            {
                "source": "test",
                "listings": {
                    "AAPL": {"listed_on": "2024-01-04"},
                    "APP": {"exit_on": "2024-02-02", "exit_price": 0},
                },
            }
        )
        with self.assertRaisesRegex(ValueError, "only 0"):
            self.select("@liquid1")

    def test_reject_bad_or_incomplete_requests(self):
        for key in ["@volume0", "@liquid-1", "@volume3.5", "@liquid4"]:
            with self.assertRaises(ValueError):
                self.select(key)
        with self.assertRaises(ValueError):
            self.service.resolve_selection(["@volume1", "APP"], self.start, self.end)
        self.start = date(2024, 1, 31)
        with self.assertRaisesRegex(ValueError, "30 recent"):
            self.select("@volume1")
