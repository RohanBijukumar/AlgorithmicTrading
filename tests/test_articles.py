import csv
import sqlite3
import tempfile
import unittest
from datetime import date, timedelta
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import patch

from tools.article_capture import FEED, fetch, releases
from tools.article_features import extract, guidance_gap


class ArticleTests(unittest.TestCase):
    def test_earnings_are_distinct_from_projections(self):
        self.assertAlmostEqual(extract("Q3 EPS $1.20 beats $1.00 estimate")[2], 0.2)
        self.assertAlmostEqual(extract("EPS ($0.25) vs ($0.20) consensus")[2], -0.25)
        self.assertIsNone(extract("Expects EPS $1.20 vs $1.00 estimate")[2])
        self.assertIsNone(extract("EPS $1.20 vs $1.00 last year")[2])
        self.assertAlmostEqual(guidance_gap("Sees FY EPS $2.00-$2.20 vs $2.00 estimate"), 0.05)
        self.assertIsNone(guidance_gap("EPS $2.00-$2.20 vs $2.00 estimate"))

    def test_guidance(self):
        self.assertEqual(extract("The company raised annual guidance.")[1], 1)
        self.assertEqual(extract("Management cuts its sales forecast.")[1], -1)
        self.assertEqual(extract("The company may cut guidance.")[1], 0)
        self.assertEqual(extract("Raised sales outlook. Cut earnings guidance.")[1], 0)

    @unittest.skipUnless(find_spec("requests") and find_spec("bs4"), "articles extra required")
    def test_first_seen_is_immutable_and_future_items_are_ignored(self):
        with self.assertRaises(ValueError):
            fetch("https://example.org/news-releases/test.html")
        link = "https://www.prnewswire.com/news-releases/test.html"

        def item(year):
            return f"<item><link>{link}</link><pubDate>01 Jan {year} 12:00:00 GMT</pubDate></item>"

        feed = ("<rss><channel>" + item(2099) + item(2020) + "</channel></rss>").encode()
        page = (
            '<section class="release-body"><p>NYSE: ABC raised guidance. '
            + "word " * 90
            + "</p></section>"
        ).encode()
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        with (
            patch(
                "tools.article_capture.fetch", side_effect=lambda url: feed if url == FEED else page
            ) as get,
            patch("tools.article_capture.sleep"),
        ):
            self.assertEqual(releases(db), (1, 0))
            self.assertEqual(releases(db), (0, 0))
            self.assertEqual(get.call_count, 3)
        self.assertEqual(
            db.execute("select symbol,guidance from releases").fetchall(), [("ABC", 1)]
        )

    @unittest.skipUnless(find_spec("numpy"), "research extra required")
    def test_publisher_weights_wait_until_exit_is_past(self):
        from test_backtest import _bar

        from tools.article_study import breadth, make_plans

        start = date(2018, 1, 1)
        days = [start + timedelta(days=i) for i in range(25)]

        class Window:
            def contiguous_bars(self, s, day, n):
                return [_bar(s, day, 100)] * n

            def get_bars(self, s, day, end):
                if day >= self.frontier:
                    raise AssertionError("Lookahead")
                return [_bar(s, day, 100 + days.index(day) * (s == "ABC"))]

        self.assertEqual(breadth([(4, "a", 1), (5, "a", 1), (6, "b", 1), (7, "c", 1)], 6), 2)
        with tempfile.TemporaryDirectory() as tmp, patch("tools.article_study.CACHE", Path(tmp)):
            with (Path(tmp) / "features.csv").open("w") as f:
                w = csv.writer(f)
                w.writerow(
                    "date symbol source headline tone guidance eps topics guidance_gap".split()
                )
                for i in (5, 11, 12):
                    w.writerow([days[i - 2], "ABC", "a", 1, 1, 0, "", 1, ""])
            plans = make_plans(days, {2018: ["ABC"]}, Window())
            self.assertFalse(plans[4]["weighted"])
            self.assertEqual(plans[11]["weighted"]["ABC"], 1)
            self.assertGreater(plans[12]["weighted"]["ABC"], 1)

    @unittest.skipUnless(find_spec("numpy"), "research extra required")
    def test_spike_embargo(self):
        from collections import Counter

        from tools.forum_breakout import spike

        today = date(2021, 5, 7)
        c = Counter({today: 30, today - timedelta(days=1): 40})
        self.assertFalse(spike(c, today))
        c[today - timedelta(days=2)] = 2
        self.assertTrue(spike(c, today))
