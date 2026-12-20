import sqlite3
import unittest
from datetime import UTC, datetime
from importlib.util import find_spec
from xml.etree import ElementTree

from tools.news_capture import initialize, record
from tools.text_signals import fingerprint, mention, sentiment


class TextSignalTests(unittest.TestCase):
    def test_ticker_requires_single_explicit_cashtag(self):
        symbols = {"AAPL", "YOU", "LINE", "GME", "A"}
        self.assertIsNone(mention("YOU held the LINE for GME", symbols))
        self.assertEqual(mention("long $gme. $GME!", symbols), "GME")
        self.assertIsNone(mention("$GME vs $UNKN", symbols))
        self.assertIsNone(mention("$A.B", symbols))
        self.assertIsNone(mention("$1000", symbols))

    def test_tone(self):
        self.assertEqual(sentiment("firm beats expectations"), 1)
        self.assertEqual(sentiment("firm did not beat expectations"), -1)
        self.assertEqual(sentiment("upgrade and downgrade"), 0)
        self.assertEqual(sentiment("🚀"), 1)
        self.assertEqual(fingerprint(" Record   profit "), fingerprint("record profit"))

    def test_feed_dedup_future_rejection_and_first_seen(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        initialize(db)

        def feed(title, day=1, guid="abc"):
            return ElementTree.fromstring(f"""<rss><channel><item><title>{title} - Buy</title>
                  <source>Buy</source><guid>{guid}</guid>
                  <pubDate>{day:02} Jan 2021 12:00:00 GMT</pubDate></item></channel></rss>""")

        seen = datetime(2021, 1, 3, tzinfo=UTC)
        self.assertEqual(record(db, feed("AAPL loss"), "AAPL", seen), 1)
        for xml in [
            feed("AAPL profit"),
            feed("AAPL loss", guid="other"),
            feed("AAPL loss", 5, "future"),
            feed("XAAPL loss", guid="wrong"),
        ]:
            self.assertEqual(record(db, xml, "AAPL", seen), 0)
        self.assertEqual(
            db.execute("SELECT first_seen,tone FROM items").fetchall(), [(seen.isoformat(), -1)]
        )

    @unittest.skipUnless(find_spec("numpy"), "research extra required")
    def test_text_window_uses_only_lagged_observations(self):
        import numpy as np

        from tools.sentiment_study import trailing

        counts = np.zeros((50, 1, 3))
        counts[32, 0, 0] = 2
        counts[38, 0, 1] = 1
        counts[31, 0, 2] = 4
        counts[39:, 0, :] = 999
        tone, surge, split = trailing(counts)[40, 0]
        self.assertAlmostEqual(tone, 0.2)
        self.assertAlmostEqual(surge, np.log(4) - np.log(2))
        self.assertAlmostEqual(split, 0.4)
