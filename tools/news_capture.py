"""Capture public Google News RSS titles prospectively. Persist only scores and fingerprints."""

import argparse
import csv
import re
import sqlite3
import urllib.parse
from contextlib import closing
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from xml.etree import ElementTree

from tools.article_features import extract, guidance_gap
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
        inserted = db.execute(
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
        if inserted:
            added += 1
            _, guide, eps, topics = extract(title)
            db.execute(
                "INSERT INTO item_features VALUES (?,?,?,?,?,?,?)",
                (symbol, fingerprint(key), source[:160], guide, eps, topics, guidance_gap(title)),
            )
    return added


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS item_features (
        symbol TEXT,item BLOB,publisher TEXT,guidance INTEGER,eps REAL,topics INTEGER,guidance_gap REAL,
        PRIMARY KEY(symbol,item))""")
    db.execute(
        "CREATE TABLE IF NOT EXISTS polls (checked TEXT, symbol TEXT, added INTEGER, failure TEXT)"
    )
    db.execute("""CREATE TABLE IF NOT EXISTS items (
        symbol TEXT, item BLOB, headline BLOB, published TEXT, first_seen TEXT, tone INTEGER,
        PRIMARY KEY(symbol,item),UNIQUE(symbol,headline))""")


def capture(symbols, root=None):
    root = root or ROOT
    root.mkdir(parents=True, exist_ok=True)
    failed = []
    with closing(sqlite3.connect(root / "observations.db")) as db, db:
        initialize(db)
        for symbol in dict.fromkeys(s.upper() for s in symbols):
            if not re.fullmatch("[A-Z]{3,5}", symbol):
                raise ValueError("Use three to five letter tickers")
            try:
                feed = fetch(symbol)
                if feed.tag != "rss":
                    raise ValueError("Expected RSS")
            except (OSError, ValueError, ElementTree.ParseError) as e:
                db.execute(
                    "INSERT INTO polls VALUES (?,?,?,?)",
                    (datetime.now(UTC).isoformat(), symbol, 0, type(e).__name__),
                )
                failed.append((symbol, str(e)))
                continue
            seen = datetime.now(UTC)
            count = record(db, feed, symbol, seen)
            db.execute("INSERT INTO polls VALUES (?,?,?,NULL)", (seen.isoformat(), symbol, count))
            db.commit()
            print(symbol, count, flush=True)
        with (root / "prospective.csv").open("w", newline="") as f:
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
