from __future__ import annotations

import tempfile
import unittest
from dataclasses import replace
from datetime import date
from pathlib import Path
from unittest.mock import patch

from algotrading.db import Database, utc_now
from algotrading.market import MarketService
from algotrading.models import FetchResult, MarketBar


class FakeProvider:
    name = "yahoo"

    def __init__(self):
        self.calls: list[tuple[str, date, date]] = []

    def fetch_daily(
        self, symbol: str, start: date, end: date, provider_symbol: str | None = None
    ) -> FetchResult:
        self.calls.append((symbol, start, end))
        bars = [
            MarketBar(
                symbol=symbol,
                trading_date=date(2024, 1, 2),
                open=100.0,
                high=110.0,
                low=99.0,
                close=105.0,
                adjusted_close=None,
                volume=1000,
                provider=self.name,
            ),
            MarketBar(
                symbol=symbol,
                trading_date=date(2024, 1, 3),
                open=105.0,
                high=112.0,
                low=104.0,
                close=111.0,
                adjusted_close=None,
                volume=1200,
                provider=self.name,
            ),
        ]
        return FetchResult(
            provider=self.name,
            symbol=symbol,
            provider_symbol=f"{symbol.lower()}.us",
            requested_start=start,
            requested_end=end,
            bars=bars,
            fetched_at=utc_now(),
            success=True,
        )


class MarketServiceTests(unittest.TestCase):
    def test_invalid_provider_data_records_failure_and_continues(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "test.sqlite3")
            provider = FakeProvider()
            original = provider.fetch_daily

            def fetch(symbol, *args, **kwargs):
                result = original(symbol, *args, **kwargs)
                if symbol == "AAPL":
                    return replace(result, bars=[replace(result.bars[0], close=float("nan"))])
                return result

            service = MarketService(db, provider)
            events = []
            with patch.object(provider, "fetch_daily", side_effect=fetch):
                result = service.sync(
                    ["AAPL", "MSFT"],
                    date(2024, 1, 2),
                    date(2024, 1, 3),
                    continue_on_error=True,
                    progress=events.append,
                )
            self.assertEqual(result, {"MSFT": 2})
            self.assertIn("AAPL", service.errors)
            self.assertIsNone(db.get_coverage("AAPL"))
            self.assertEqual(
                [e["status"] for e in events], ["started", "failed", "started", "completed"]
            )
            with db.connect() as conn:
                self.assertEqual(
                    conn.execute(
                        "SELECT success FROM provider_fetches WHERE symbol='AAPL'"
                    ).fetchone()[0],
                    0,
                )

    def test_provider_exception_is_recorded_and_next_symbol_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "test.sqlite3")
            provider = FakeProvider()
            valid = provider.fetch_daily("MSFT", date(2024, 1, 2), date(2024, 1, 3))
            service = MarketService(db, provider)
            with patch.object(
                provider, "fetch_daily", side_effect=[TimeoutError("timed out"), valid]
            ):
                result = service.sync(
                    ["AAPL", "MSFT"], date(2024, 1, 2), date(2024, 1, 3), continue_on_error=True
                )
            self.assertEqual(result, {"MSFT": 2})
            self.assertEqual(service.errors, {"AAPL": "timed out"})

    def test_sync_caches_fully_covered_ranges(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "test.sqlite3")
            provider = FakeProvider()
            service = MarketService(db, provider)

            first = service.sync(["AAPL"], date(2024, 1, 2), date(2024, 1, 3))
            second = service.sync(["AAPL"], date(2024, 1, 2), date(2024, 1, 3))

            self.assertEqual(first, {"AAPL": 2})
            self.assertEqual(second, {"AAPL": 0})
            self.assertEqual(len(provider.calls), 1)

    def test_sync_reports_progress(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "test.sqlite3")
            provider = FakeProvider()
            service = MarketService(db, provider)
            events = []

            service.sync(["AAPL"], date(2024, 1, 2), date(2024, 1, 3), progress=events.append)

            self.assertEqual([event["status"] for event in events], ["started", "completed"])
            self.assertEqual(events[-1]["rows"], 2)

    def test_price_uses_previous_trading_day(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "test.sqlite3")
            provider = FakeProvider()
            service = MarketService(db, provider)
            service.sync(["AAPL"], date(2024, 1, 2), date(2024, 1, 3))

            bar = service.price("AAPL", date(2024, 1, 4))

            self.assertEqual(bar.trading_date, date(2024, 1, 3))
            self.assertEqual(bar.close, 111.0)

    def test_replay_groups_bars_by_date(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "test.sqlite3")
            provider = FakeProvider()
            service = MarketService(db, provider)
            service.sync(["AAPL"], date(2024, 1, 2), date(2024, 1, 3))

            replay = service.replay(date(2024, 1, 2), date(2024, 1, 3))

            self.assertEqual([item[0] for item in replay], [date(2024, 1, 2), date(2024, 1, 3)])
            self.assertEqual([len(item[1]) for item in replay], [1, 1])

    def test_added_symbol_can_be_synced(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "test.sqlite3")
            provider = FakeProvider()
            service = MarketService(db, provider)

            service.add_symbol("VOO")
            result = service.sync(["VOO"], date(2024, 1, 2), date(2024, 1, 3))

            self.assertEqual(result, {"VOO": 2})
            self.assertIn("VOO", service.list_symbols())

    def test_removed_symbol_is_no_longer_syncable(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(Path(tmp) / "test.sqlite3")
            provider = FakeProvider()
            service = MarketService(db, provider)

            service.add_symbol("VOO")
            service.remove_symbol("VOO")

            self.assertNotIn("VOO", service.list_symbols())
            with self.assertRaisesRegex(ValueError, "unsupported symbol"):
                service.sync(["VOO"], date(2024, 1, 2), date(2024, 1, 3))


class YahooRevisionTests(unittest.TestCase):
    def test_revised_overlap_requires_atomic_full_history(self):
        for mode in ("full", "incomplete", "timeout", "unchanged", "dividend"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                from datetime import timedelta

                db = Database(Path(tmp) / "quotes.db")
                db.initialize()
                first = date(2024, 1, 2)
                days = [first + timedelta(days=i) for i in range(4)]
                provider = FakeProvider()
                sample = provider.fetch_daily("AAPL", days[0], days[1])
                old = [
                    replace(sample.bars[0], trading_date=day, adjusted_close=100) for day in days
                ]
                db.insert_market_bars(old[:-1])
                calls = []

                def response(symbol, start, end, provider_symbol=None):
                    calls.append((start, end))
                    if len(calls) > 1 and mode == "timeout":
                        raise TimeoutError("timeout")
                    new = []
                    for b in old:
                        if not start <= b.trading_date <= end:
                            continue
                        if mode == "incomplete" and b.trading_date == first:
                            continue
                        if mode == "unchanged":
                            new.append(b)
                        elif mode == "dividend":
                            new.append(replace(b, adjusted_close=99.8))
                        else:
                            new.append(
                                replace(
                                    b,
                                    open=50,
                                    high=55,
                                    low=49,
                                    close=52.5,
                                    adjusted_close=50,
                                    volume=2000,
                                )
                            )
                    return replace(sample, bars=new, requested_start=start, requested_end=end)

                provider.fetch_daily = response
                service = MarketService(db, provider)
                service.sync(["AAPL"], days[-1], days[-1], force=True, continue_on_error=True)
                actual = db.get_bars("AAPL", first, days[-1])
                self.assertEqual(calls[0], (days[-2], days[-1]))
                if mode == "unchanged":
                    self.assertEqual(actual, old)
                    self.assertEqual(len(calls), 1)
                elif mode in ("timeout", "incomplete"):
                    self.assertIn("AAPL", service.errors)
                    self.assertEqual(actual, old[:-1])
                else:
                    self.assertFalse(service.errors)
                    self.assertEqual(calls[-1], (first, days[-1]))
                    self.assertEqual(
                        [b.adjusted_close for b in actual], [99.8 if mode == "dividend" else 50] * 4
                    )


if __name__ == "__main__":
    unittest.main()
