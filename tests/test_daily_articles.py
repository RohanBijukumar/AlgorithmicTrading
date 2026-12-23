import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree

from algotrading import daily_articles
from tools.article_capture import main


class DailyArticlesTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.research = Path(tmp.name) / "research"

    def test_simultaneous_tabs_then_restart_and_next_day(self):
        with (
            patch.object(daily_articles, "find_spec", return_value=True),
            patch.object(daily_articles, "date") as clock,
            patch.object(daily_articles, "Thread") as worker,
        ):
            clock.today.return_value = date(2026, 12, 31)
            with ThreadPoolExecutor(8) as pool:
                starts = list(pool.map(daily_articles.start_once, [self.research] * 16))
            self.assertEqual(sum(starts), 1)
            worker.return_value.start.assert_called_once()
            self.assertFalse(daily_articles.start_once(Path(str(self.research))))
            clock.today.return_value = date(2027, 1, 1)
            self.assertTrue(daily_articles.start_once(self.research))
            self.assertEqual(worker.return_value.start.call_count, 2)

    def test_launch_failure_allows_retry_but_feed_failure_counts(self):
        with (
            patch.object(daily_articles, "find_spec", return_value=True),
            patch.object(daily_articles, "Thread") as worker,
            patch("tools.article_capture.main", side_effect=RuntimeError("partial")) as collect,
        ):
            worker.return_value.start.side_effect = RuntimeError("not started")
            with self.assertRaisesRegex(RuntimeError, "not started"):
                daily_articles.start_once(self.research)
            worker.return_value.start.side_effect = lambda: daily_articles._collect(self.research)
            with self.assertLogs("algotrading.daily_articles", level="ERROR"):
                self.assertTrue(daily_articles.start_once(self.research))
            self.assertFalse(daily_articles.start_once(self.research))
            collect.assert_called_once_with(self.research)

    def test_full_pipeline_uses_workspace_without_live_fetches(self):
        def releases(db):
            db.execute("CREATE TABLE releases(link,symbol,published,first_seen,tone,eps)")
            return 0, 0

        with (
            patch("tools.article_capture.releases", side_effect=releases),
            patch("tools.news_capture.fetch", return_value=ElementTree.fromstring("<rss/>")),
            patch("tools.forward.download", return_value={}),
            patch("builtins.print"),
        ):
            main(self.research)
        self.assertTrue((self.research / "text" / "observations.db").exists())
        self.assertTrue((self.research / "articles" / "forward.db").exists())
        with closing(sqlite3.connect(self.research / "articles" / "testing.db")) as db, db:
            self.assertEqual(db.execute("SELECT errors FROM cycles").fetchall(), [("[]",)])
