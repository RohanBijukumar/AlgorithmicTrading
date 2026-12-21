import sqlite3
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from algotrading.event_lab import context, delayed_entry, intraday, study
from tools.event_training import terms, train
from tools.forward import ET, freeze, ingest
from tools.news_capture import initialize


class EventTests(unittest.TestCase):
    def test_purge_before_fit(self):
        samples = [
            (
                dict(day="2020-01-09", exit5="2020-01-17", edge5=i % 2),
                terms("profit climb" if i % 2 else "sales decline"),
            )
            for i in range(100)
        ]
        expected = train(samples, "2020-02-01", "2020-01-01")
        self.assertEqual(expected[0], 100)
        samples.extend(
            [
                (dict(day="2020-01-24", exit5="2020-02-01", edge5=100), terms("profit")),
                (dict(day="2020-01-28"), terms("surprise")),
                (dict(day="2019-12-15", exit5="2019-12-24", edge5=-100), terms("profit")),
            ]
        )
        self.assertEqual(train(samples, "2020-02-01", "2020-01-01"), expected)

    def test_minute_pairs(self):
        prices = {("ABC", "d"): {0: 100, 5: 110, 30: 120}, ("SPY", "d"): {0: 50, 5: 50, 30: 50}}
        self.assertAlmostEqual(intraday(prices, 5)[0]["edge1"], 120 / 110 - 1)
        row = dict(symbol="ABC", entry="d", stock1=0.2, edge1=0.2)
        self.assertAlmostEqual(delayed_entry(row, prices, 5, 1)["edge1"], 120 / 110 - 1)
        del prices["SPY", "d"][5]
        self.assertNotIn("edge1", intraday(prices, 5)[0])
        self.assertNotIn("edge1", delayed_entry(row, prices, 5, 1))
        self.assertEqual(row["edge1"], 0.2)

    def test_filters_and_costs(self):
        rows = [
            dict(
                day="2026-05-01",
                symbol="ABC",
                eps=0.05,
                stock1=0.04,
                edge1=0.01,
                momentum=m,
                volatility=v,
                liquidity=dollars,
            )
            for m, v, dollars in [
                (0.02, 0.01, 2e8),
                (-0.01, 0.01, 2e8),
                (0.02, 0.04, 2e8),
                (0.02, 0.01, 1e6),
            ]
        ]
        with patch("algotrading.event_lab.archive", return_value=rows):
            r = study(dict(horizon=1, bps=15))
            self.assertEqual(r["baseline"]["n"], 4)
            self.assertEqual(r["result"]["n"], 1)
            self.assertAlmostEqual(r["result"]["excess"], 0.007)
            self.assertEqual(study(dict(beat=5))["result"]["selected"], 0)
        for bad in [dict(delay=2), dict(bps="nan"), dict(start="2022-04-03", end="2021-01-02")]:
            with self.assertRaises(ValueError):
                study(bad)

    def test_forward_locks_and_settlement(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch("tools.forward.ROOT", Path(tmp)),
            patch("tools.forward.CACHE", Path(tmp)),
        ):
            source = sqlite3.connect(Path(tmp) / "observations.db")
            self.addCleanup(source.close)
            initialize(source)
            for i, (pub, seen, tone) in enumerate([(12, 12, -1), (13, 14, 1), (19, 20, -1)]):
                source.execute(
                    "INSERT INTO items VALUES (?,?,?,?,?,?)",
                    (
                        "ABC",
                        i,
                        i,
                        f"2026-12-14T{pub}:00:00+00:00",
                        f"2026-12-14T{seen}:00:00+00:00",
                        tone,
                    ),
                )
            source.commit()
            path = Path(tmp) / "testing.db"
            db = sqlite3.connect(path)
            self.addCleanup(db.close)
            ingest(db)
            db.execute("INSERT INTO cycles VALUES ('2026-12-15T02:00:00+00:00','[]')")
            days = [str(date(2026, 11, 16) + timedelta(days=i)) for i in range(31) if i % 7 < 5]
            prices = {s: {d: (100, 100, 2e8) for d in days[:21]} for s in ["ABC", "SPY"]}
            self.assertIsNone(context(prices["ABC"], days, 19))

            def at(day, hour):
                return datetime(2026, 12, day, hour, tzinfo=ET)

            freeze(db, prices, at(15, 10))
            self.assertEqual(db.execute("SELECT COUNT(*) FROM signals").fetchone()[0], 0)
            # Keep only the positive news before cutoff.
            db.execute(
                "UPDATE observations SET seen='2026-12-14T23:01:00+00:00' WHERE tone<0 AND eligible"
            )
            freeze(db, prices, at(14, 20))
            db.execute("UPDATE observations SET tone=-1")
            freeze(db, prices, at(14, 21))
            db.commit()
            params = dict(mode="forward", horizon=1)
            r = study(params, path)
            self.assertEqual(r["meta"]["fresh"], 2)
            self.assertEqual(r["details"][0]["status"], "pending")
            for series in prices.values():
                series[days[21]] = 100, 100, 2e8
                series[days[22]] = 100, 100, 2e8
            with self.assertRaises(ValueError):
                freeze(db, prices, at(16, 14))
            prices["ABC"][days[22]] = 110, 110, 2e8
            freeze(db, prices, at(16, 20))
            prices["ABC"][days[22]] = 10, 10, 2e8
            freeze(db, prices, at(16, 21))
            db.commit()
            self.assertAlmostEqual(study(params, path)["result"]["excess"], 0.098)
            self.assertEqual(study(dict(mode="forward"), path)["result"]["n"], 0)
            self.assertEqual(
                study(dict(**params, delay=5), path)["details"][0]["status"], "missing bar"
            )
