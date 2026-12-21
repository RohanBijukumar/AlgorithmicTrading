"""Train rolling text classifiers and publish only aggregate stock-day features and outcomes."""

import csv
import gzip
import json
import re
import sqlite3
from bisect import bisect_left
from collections import Counter, defaultdict
from datetime import date, timedelta
from math import log
from pathlib import Path
from zlib import crc32

from algotrading.event_lab import context, returns
from tools.article_features import CACHE, documents


def terms(text):
    words = re.findall("[a-z]{2,}", text.casefold())
    return {
        crc32(w.encode()) % 65536 for w in words + [a + " " + b for a, b in zip(words, words[1:])]
    }


def train(samples, cutoff, start):
    """Smoothed class-conditional token frequencies. Fit only fully settled labels."""
    counts = [Counter(), Counter()]
    n = 0
    for row, tokens in samples:
        if row["day"] >= start and row.get("exit5", "9999") < cutoff:
            counts[int(row["edge5"] > 0)].update(tokens)
            n += 1
    if n < 100 or not all(counts):
        return None
    neg, pos = counts
    adjust = log((sum(neg.values()) + 65536) / (sum(pos.values()) + 65536))
    weights = {k: log((pos[k] + 1) / (neg[k] + 1)) + adjust for k in neg.keys() | pos.keys()}
    return n, weights


def rolling(samples, days, window):
    models = {}
    for row, tokens in samples:
        month = row["day"][:7]
        if month not in models:
            cutoff = month + "-01"
            start = days[max(0, bisect_left(days, cutoff) - window)]
            models[month] = train(samples, cutoff, start)
        model = models[month]
        if model:
            n, weights = model
            row[f"n{window}"] = n
            row[f"model{window}"] = round(
                sum(weights.get(k, 0) for k in tokens) / max(1, len(tokens)), 8
            )


def build():
    db = sqlite3.connect("file:data/research/snapshot.db?mode=ro", uri=True)

    def prices(symbol):
        return {
            day: (o * a / c, a, c * v)
            for day, o, c, a, v in db.execute(
                """SELECT trading_date,open,close,adjusted_close,volume FROM market_bars
            WHERE symbol=? AND interval='1d' AND provider='yahoo'
            AND trading_date BETWEEN '2011-10-01' AND '2020-02-01'
            AND open>0 AND close>0 AND adjusted_close>0""",
                (symbol,),
            )
        }

    benchmark = prices("SPY")
    days = sorted(benchmark)

    def index(d):
        return bisect_left(days, str(date.fromisoformat(d) + timedelta(days=2)))

    eps = defaultdict(set)
    with (CACHE / "features.csv").open() as f:
        for r in csv.DictReader(f):
            if r["source"] != "body" and r["eps"] and "2012" <= r["date"] < "2020":
                eps[r["symbol"], index(r["date"])].add(float(r["eps"]))
    articles = defaultdict(set)
    for d, s, _, body in documents(Counter()):
        articles[s, index(d)].update(terms(body))
    rows = []
    samples = []
    previous = None
    for s, i in sorted(eps.keys() | articles.keys()):
        if previous != s:
            history = prices(s)
            previous = s
        info = context(history, days, i)
        if not info or s == "SPY":
            continue
        event = dict(symbol=s, day=days[i], **info, **returns(history, benchmark, days, i))
        if len(eps[s, i]) == 1:
            event["eps"] = next(iter(eps[s, i]))
        if (s, i) in articles:
            samples.append((event, articles[s, i]))
        if "eps" in event or (s, i) in articles:
            rows.append(event)
    for window in (20, 60):
        rolling(samples, days, window)
    target = Path("algotrading/models/events.json.gz")
    target.write_bytes(
        gzip.compress(
            json.dumps(sorted(rows, key=lambda r: r["day"]), separators=(",", ":")).encode(),
            mtime=0,
        )
    )
    print(len(rows), len(samples), target.stat().st_size)


if __name__ == "__main__":
    build()
