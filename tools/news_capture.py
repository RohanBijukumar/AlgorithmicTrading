"""Capture public Google News RSS titles prospectively. Persist only scores and fingerprints."""

import argparse
import csv
import re
import sqlite3
import urllib.parse
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from xml.etree import ElementTree

from tools.text_signals import ROOT, fingerprint, open_public, sentiment


def fetch(symbol):
    query = urllib.parse.urlencode(
        {"q": f'"{symbol}" stock', "hl": "en-US", "gl": "US", "ceid": "US:en"}
    )
    with open_public("https://news.google.com/rss/search?" + query, timeout=15) as res:
        raw = res.read(2_000_001)
    if len(raw) > 2_000_000 or b"<!ENTITY" in raw.upper() or b"<!DOCTYPE" in raw.upper():
        raise ValueError("Unexpected feed")
    return ElementTree.fromstring(raw)


def record(db, root, symbol, seen):
    pattern = re.compile(rf"(?<!\w){re.escape(symbol)}(?!\w)")
    added = 0
    for item in root.findall("./channel/item"):
        title = item.findtext("title") or ""
        source = item.findtext("source") or ""
        if source:
            title = title.removesuffix(" - " + source)
        if not pattern.search(title):
            continue
        try:
            published = parsedate_to_datetime(item.findtext("pubDate") or "")
        except (ValueError, TypeError, OverflowError):
            continue
        if published.tzinfo is None or published > seen:
            continue
        key = item.findtext("guid") or item.findtext("link") or title
        added += db.execute(
            "INSERT OR IGNORE INTO items VALUES (?,?,?,?,?,?)",
            (
                symbol,
                fingerprint(key),
                fingerprint(title),
                published.astimezone(UTC).isoformat(),
                seen.astimezone(UTC).isoformat(),
                sentiment(title),
            ),
        ).rowcount
    return added


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS items (
        symbol TEXT, item BLOB, headline BLOB, published TEXT, first_seen TEXT, tone INTEGER,
        PRIMARY KEY(symbol,item),UNIQUE(symbol,headline))""")


def capture(symbols):
    ROOT.mkdir(parents=True, exist_ok=True)
    failed = []
    with sqlite3.connect(ROOT / "observations.db") as db:
        initialize(db)
        for symbol in dict.fromkeys(s.upper() for s in symbols):
            if not re.fullmatch("[A-Z]{3,5}", symbol):
                raise ValueError("Use three to five letter tickers")
            try:
                feed = fetch(symbol)
                if feed.tag != "rss":
                    raise ValueError("Expected RSS")
            except (OSError, ValueError, ElementTree.ParseError) as e:
                failed.append((symbol, str(e)))
                continue
            count = record(db, feed, symbol, datetime.now(UTC))
            db.commit()
            print(symbol, count, flush=True)
        with (ROOT / "prospective.csv").open("w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["utc_first_seen_day", "symbol", "positive", "negative", "neutral"])
            writer.writerows(
                db.execute("""SELECT substr(first_seen,1,10),symbol,
                sum(tone=1),sum(tone=-1),sum(tone=0) FROM items GROUP BY 1,2 ORDER BY 1,2""")
            )
    if failed:
        raise RuntimeError(f"Feed errors: {failed}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("symbols", nargs="+")
    capture(parser.parse_args().symbols)
