"""First-seen collection of financial releases and search headlines."""

import re
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from time import sleep
from xml.etree import ElementTree

from tools.article_features import CACHE, extract, guidance_gap
from tools.news_capture import capture
from tools.text_signals import fingerprint

FEED = "https://www.prnewswire.com/rss/financial-services-latest-news/financial-services-latest-news-list.rss"
WATCH = ("AAPL", "MSFT", "NVDA", "TSLA", "AMZN", "GOOGL", "META", "AMD")
RELEASE = re.compile(r"https://www\.prnewswire\.com/news-releases/[a-zA-Z0-9_-]+\.html")


def fetch(url):
    import requests

    if url != FEED and not RELEASE.fullmatch(url):
        raise ValueError("Unexpected feed destination")
    with requests.get(url, timeout=15, stream=True, allow_redirects=False) as r:
        if r.status_code != 200:
            raise ValueError(f"HTTP {r.status_code}")
        chunks = bytearray()
        for chunk in r.iter_content(65536):
            chunks.extend(chunk)
            if len(chunks) > 3_000_000:
                raise ValueError("Oversized response")
        return bytes(chunks)


def body(raw):
    from bs4 import BeautifulSoup

    doc = BeautifulSoup(raw, "html.parser")
    section = doc.select_one("section.release-body")
    if not section:
        raise ValueError("Missing release body")
    text = "\n".join(p.get_text(" ", strip=True) for p in section.select("p,li"))
    if len(text.split()) < 80:
        raise ValueError("Short release")
    return text


def releases(db):
    import requests

    db.execute("""CREATE TABLE IF NOT EXISTS releases(
        link BLOB PRIMARY KEY, content BLOB UNIQUE, published TEXT, first_seen TEXT,
        symbol TEXT, words INTEGER, tone REAL, guidance INTEGER, eps REAL, topics INTEGER)""")
    if "guidance_gap" not in {r[1] for r in db.execute("PRAGMA table_info(releases)")}:
        db.execute("ALTER TABLE releases ADD COLUMN guidance_gap REAL")
    raw = fetch(FEED)
    if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
        raise ValueError("Invalid RSS")
    items = ElementTree.fromstring(raw).findall("./channel/item")
    if not items:
        raise ValueError("Empty RSS")
    added = skips = attempts = 0
    for item in items:
        link = item.findtext("link") or ""
        if (
            not RELEASE.fullmatch(link)
            or db.execute("SELECT 1 FROM releases WHERE link=?", (fingerprint(link),)).fetchone()
        ):
            continue
        try:
            published = parsedate_to_datetime(item.findtext("pubDate") or "")
            if not published.tzinfo or published > datetime.now(UTC):
                continue
            attempts += 1
            sleep(0.5)
            text = body(fetch(link))
        except (ValueError, TypeError, requests.RequestException) as error:
            print("Skipped", type(error).__name__, str(error)[:80])
            skips += 1
            continue
        seen = datetime.now(UTC)
        tags = set(re.findall(r"\b(?:NYSE|NASDAQ|Nasdaq)\s*:\s*([A-Z]{1,5})\b", text))
        symbol = tags.pop() if len(tags) == 1 else None
        added += db.execute(
            "INSERT OR IGNORE INTO releases VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (
                fingerprint(link),
                fingerprint(text),
                published.astimezone(UTC).isoformat(),
                seen.isoformat(),
                symbol,
                len(text.split()),
                *extract(text),
                guidance_gap(text),
            ),
        ).rowcount
        db.commit()
    print(f"Full releases added {added}, skipped {skips}")
    return added, skips


def main(research=None):
    cache = research / "articles" if research is not None else CACHE
    cache.mkdir(parents=True, exist_ok=True)
    errors = []
    try:
        with closing(sqlite3.connect(cache / "forward.db")) as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS polls(checked TEXT,added INTEGER, skipped INTEGER, failure TEXT)"
            )
            try:
                added, skipped = releases(db)
            except Exception as e:
                db.execute(
                    "INSERT INTO polls VALUES (?,0,0,?)",
                    (datetime.now(UTC).isoformat(), type(e).__name__),
                )
                db.commit()
                raise
            db.execute(
                "INSERT INTO polls VALUES (?,?,?,NULL)",
                (datetime.now(UTC).isoformat(), added, skipped),
            )
            if skipped:
                errors.append(f"{skipped} release fetches failed validation or download")
    except Exception as e:
        errors.append(str(e))
    try:
        capture(WATCH, research / "text" if research is not None else None)
    except Exception as e:
        errors.append(str(e))
    try:
        from tools.forward import collect

        collect(WATCH, len(errors), research=research)
    except Exception as e:
        errors.append(str(e))
    if errors:
        raise RuntimeError(errors)


if __name__ == "__main__":
    main()
