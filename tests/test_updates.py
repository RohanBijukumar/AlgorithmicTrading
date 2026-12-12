import tempfile
import unittest
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from test_market import FakeProvider

from algotrading.db import Database
from algotrading.jobs import JobStore
from algotrading.market import MarketService
from algotrading.updates import STARTERS, daily_target, update_plan
from algotrading.web import AppHandler


class UpdateTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Database(Path(tmp.name) / "prices.sqlite3")
        self.db.initialize()
        self.now = datetime(2024, 1, 3, 23, tzinfo=UTC)
        self.provider = FakeProvider()

    def test_close_and_weekends(self):
        friday = date(2024, 1, 5)
        for day in (6, 7, 8):
            self.assertEqual(daily_target(datetime(2024, 1, day, 21, tzinfo=UTC)), friday)
        self.assertEqual(daily_target(datetime(2024, 1, 8, 22, tzinfo=UTC)), date(2024, 1, 8))

    def test_first_visit_then_incremental_update(self):
        handler = object.__new__(AppHandler)
        handler.database = self.db
        handler.market_sync_jobs = JobStore(max_active=1)
        handler._submit_job = lambda store, target, *args: target(*args)
        responses = []
        handler._json = responses.append
        with (
            patch("algotrading.web.utc_now", return_value=self.now),
            patch("algotrading.web.YahooChartMarketDataProvider", return_value=self.provider),
        ):
            handler._handle_post("/api/market/update", {})
            job = handler.market_sync_jobs.snapshot(responses[-1]["job_id"])
            self.assertEqual(job["failed_count"], 0)
            self.assertEqual(set(job["result"]), set(STARTERS))
            handler._handle_post("/api/market/update", {})
            self.assertIsNone(responses[-1]["job_id"])
        self.db.deactivate_symbol("SPY")
        starts, end, _ = update_plan(self.db, self.now + timedelta(days=1), {})
        self.assertNotIn("SPY", starts)
        self.assertEqual(starts["QQQ"], date(2023, 12, 27))
        self.assertEqual(end, date(2024, 1, 4))

    def test_competing_tab_waits_for_existing_job(self):
        handler = object.__new__(AppHandler)
        handler.database = self.db
        handler.market_sync_jobs = JobStore(max_active=1)
        running = handler.market_sync_jobs.create()
        responses = []
        handler._json = responses.append
        handler._handle_post("/api/market/update", {})
        self.assertEqual(responses, [{"wait_for": running}])

    def test_deactivation_during_batch_does_not_abort_later_symbols(self):
        self.db.deactivate_symbol("AAPL")
        service = MarketService(self.db, self.provider)
        counts = service.sync(
            ["AAPL", "MSFT"], date(2024, 1, 2), date(2024, 1, 3), continue_on_error=True
        )
        self.assertEqual(counts, {"MSFT": 2})
        self.assertIn("AAPL", service.errors)

    def test_retry_delay_and_requested_history(self):
        request = {"symbols": ["AAPL"], "from": "2023-01-01", "to": "2024-01-03"}
        starts, end, _ = update_plan(self.db, self.now, request)
        self.assertEqual(starts, {"AAPL": date(2023, 1, 1)})
        result = self.provider.fetch_daily("AAPL", starts["AAPL"], end)
        self.db.record_fetch(replace(result, success=False, bars=[], fetched_at=self.now))
        self.assertFalse(update_plan(self.db, self.now, request)[0])
        self.assertEqual(update_plan(self.db, self.now + timedelta(hours=3), request)[0], starts)
        with self.assertRaises(ValueError):
            update_plan(self.db, self.now, dict(request, symbols=["SPY"] * 101))

    def test_interior_gap_and_narrow_retry_do_not_hide_missing_history(self):
        now = self.now + timedelta(days=1)
        result = self.provider.fetch_daily("SPY", date(2024, 1, 2), now.date())
        self.db.insert_market_bars(result.bars)
        aapl = [replace(bar, symbol="AAPL") for bar in result.bars]
        self.db.insert_market_bars([aapl[0], replace(aapl[1], trading_date=now.date())])
        request = {"symbols": ["AAPL"], "from": "2024-01-02", "to": "2024-01-04"}
        recent = replace(result, symbol="AAPL", requested_start=now.date(), fetched_at=now)
        self.db.record_fetch(recent)
        self.assertEqual(update_plan(self.db, now, request)[0], {"AAPL": date(2024, 1, 3)})
        self.db.insert_market_bars([aapl[1]])
        self.assertFalse(update_plan(self.db, now, request)[0])

    def test_update_rejects_malformed_or_inactive_symbols(self):
        self.db.deactivate_symbol("SPY")
        for symbols in [["SPY"], [123], ["A" * 33], [""]]:
            with self.subTest(symbols=symbols), self.assertRaises(ValueError):
                update_plan(
                    self.db,
                    self.now,
                    {"symbols": symbols, "from": "2024-01-02", "to": "2024-01-03"},
                )

    def test_batched_catchup_and_deactivation(self):
        service = MarketService(self.db, self.provider)
        service.sync(["AAPL", "MSFT"], date(2024, 1, 2), date(2024, 1, 3))
        with patch("algotrading.updates.BATCH_SIZE", 2):
            starts, _, remaining = update_plan(self.db, self.now + timedelta(days=1), {})
        self.assertEqual(len(starts), 2)
        self.assertEqual(remaining, 4)
