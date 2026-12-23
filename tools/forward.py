"""Freeze news at first observation, signals before entry and outcomes after settlement."""

import json
import sqlite3
from collections import defaultdict
from contextlib import closing
from datetime import UTC, datetime, timedelta
from math import isfinite
from statistics import mean
from zoneinfo import ZoneInfo

from algotrading.event_lab import context, returns
from tools.article_features import CACHE
from tools.text_signals import ROOT

ET = ZoneInfo("America/New_York")
DELAYS = (0, 5, 15, 30)


def ingest(db, research=None):
    text = research / "text" if research is not None else ROOT
    articles = research / "articles" if research is not None else CACHE
    db.executescript("""
    CREATE TABLE IF NOT EXISTS observations(
      feed TEXT,key BLOB,symbol TEXT,published TEXT,seen TEXT,tone REAL,eps REAL,
      eligible INTEGER, PRIMARY KEY(feed,key,symbol));
    CREATE TABLE IF NOT EXISTS minutes(symbol TEXT,day TEXT,delay INTEGER,price REAL,
      PRIMARY KEY(symbol,day,delay));
    CREATE TABLE IF NOT EXISTS signals(symbol TEXT,day TEXT,locked TEXT,features TEXT,
      PRIMARY KEY(symbol,day));
    CREATE TABLE IF NOT EXISTS outcomes(symbol TEXT,day TEXT,horizon INTEGER,locked TEXT,result TEXT,
      PRIMARY KEY(symbol,day,horizon));
    CREATE TABLE IF NOT EXISTS cycles(checked TEXT,errors TEXT);
    """)
    for feed, path, query in [
        (
            "news",
            text / "observations.db",
            """SELECT i.item,i.symbol,i.published,i.first_seen,i.tone,f.eps
        FROM items i LEFT JOIN item_features f USING(symbol,item)""",
        ),
        (
            "release",
            articles / "forward.db",
            """SELECT link,symbol,published,first_seen,tone,eps
        FROM releases WHERE symbol IS NOT NULL""",
        ),
    ]:
        if not path.exists():
            continue
        with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)) as source:
            rows = list(source.execute(query))
        initial = {}
        for _, symbol, _, seen, _, _ in rows:
            initial[symbol] = min(seen, initial.get(symbol, seen))
        for key, s, p, t, tone, eps in rows:
            fresh = initial[s] < p <= t and datetime.fromisoformat(t) - datetime.fromisoformat(
                p
            ) <= timedelta(days=1)
            db.execute(
                "INSERT OR IGNORE INTO observations VALUES(?,?,?,?,?,?,?,?)",
                (feed, key, s, p, t, tone, eps, fresh),
            )
    db.commit()


def download(symbol, interval, now):
    import requests

    period = "5d" if interval == "1m" else "3mo"
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?interval={interval}&range={period}"
    res = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
    res.raise_for_status()
    chart = res.json()["chart"]["result"][0]
    if chart["meta"]["symbol"] != symbol or chart["meta"]["dataGranularity"] != interval:
        raise ValueError("Mismatched chart")
    q = chart["indicators"]["quote"][0]
    out = {}
    for i, ts in enumerate(chart["timestamp"]):
        t = datetime.fromtimestamp(ts, ET)
        day = t.date().isoformat()
        o, v = q["open"][i], q["volume"][i]
        if not o or not isfinite(o) or o <= 0 or not v or v <= 0:
            continue
        if interval == "1m":
            delay = t.hour * 60 + t.minute - 570
            if delay in DELAYS and t.second == 0 and t + timedelta(minutes=20) < now:
                out[day, delay] = o
        elif t.replace(hour=18, minute=0, second=0) < now:
            c = q["close"][i]
            adj = chart["indicators"]["adjclose"][0]["adjclose"][i]
            if c and adj and c > 0 and adj > 0 and isfinite(adj) and isfinite(c):
                out[day] = (o * adj / c, adj, c * v)
    if not out:
        raise ValueError("No complete bars")
    return out


def freeze(db, prices, now):
    spy = prices.get("SPY", {})
    days = sorted(spy)
    if days and datetime.fromisoformat(days[-1] + "T18:00:00").replace(tzinfo=ET) > now:
        raise ValueError("Incomplete daily session")
    if any(set(series) - set(spy) for series in prices.values()):
        raise ValueError("Incomplete benchmark calendar")
    if not days:
        return
    stamp = now.astimezone(UTC).isoformat()
    day = days[-1]
    cutoff = datetime.fromisoformat(day + "T18:00:00").replace(tzinfo=ET)
    # Never reconstruct a missed decision once a new opening auction is possible.
    if cutoff <= now < cutoff + timedelta(hours=15, minutes=25):
        by_symbol = defaultdict(list)
        start = (cutoff - timedelta(days=1)).astimezone(UTC).isoformat()
        end = cutoff.astimezone(UTC).isoformat()
        for s, t, e in db.execute(
            "SELECT symbol,tone,eps FROM observations WHERE eligible=1 AND seen>? AND seen<=?",
            (start, end),
        ):
            by_symbol[s].append((t, e))
        for s, events in by_symbol.items():
            info = context(prices.get(s, {}), days, len(days) - 1)
            if not info or s == "SPY":
                continue
            eps = {e for _, e in events if e is not None}
            info.update(day=day, symbol=s, tone=mean(t for t, _ in events), stories=len(events))
            if len(eps) == 1:
                info["eps"] = next(iter(eps))
            db.execute(
                "INSERT OR IGNORE INTO signals VALUES(?,?,?,?)", (s, day, stamp, json.dumps(info))
            )
    for s, d, locked in db.execute("SELECT symbol,day,locked FROM signals"):
        if d not in spy or s not in prices:
            continue
        labels = returns(prices[s], spy, days, days.index(d))
        for h in (1, 5):
            if f"edge{h}" not in labels:
                continue
            entry = datetime.fromisoformat(labels["entry"] + "T09:30:00").replace(tzinfo=ET)
            if datetime.fromisoformat(locked) >= entry:
                continue
            result = {k: v for k, v in labels.items() if k == "entry" or k.endswith(str(h))}
            db.execute(
                "INSERT OR IGNORE INTO outcomes VALUES(?,?,?,?,?)",
                (s, d, h, stamp, json.dumps(result)),
            )


def collect(watch, feed_errors=0, *, research=None):
    articles = research / "articles" if research is not None else CACHE
    errors = [f"{feed_errors} feed failures"] if feed_errors else []
    now = datetime.now(UTC)
    with closing(sqlite3.connect(articles / "testing.db", timeout=15)) as db, db:
        ingest(db, research)
        prices = {}
        for s in ("SPY", *watch):
            for interval in ("1d", "1m"):
                try:
                    bars = download(s, interval, now)
                except Exception as e:
                    errors.append(f"{s} {interval} {type(e).__name__}")
                    continue
                if interval == "1d":
                    prices[s] = bars
                else:
                    db.executemany(
                        "INSERT OR IGNORE INTO minutes VALUES(?,?,?,?)",
                        [(s, d, m, p) for (d, m), p in bars.items()],
                    )
                    db.commit()
        checked = datetime.now(UTC)
        try:
            freeze(db, prices, checked)
        except ValueError as e:
            errors.append(str(e))
        db.execute("INSERT INTO cycles VALUES(?,?)", (checked.isoformat(), json.dumps(errors)))
    if errors:
        raise RuntimeError(", ".join(errors))
