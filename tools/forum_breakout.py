"""Check discussion volume before a future high using only lagged cashtags."""

import csv
import json
from collections import Counter, defaultdict
from datetime import date, timedelta
from statistics import mean

from algotrading.short_ridge import opening
from tools.article_features import ROOT
from tools.article_study import write
from tools.robustness import RecentDB


def spike(counts, day):
    recent = sum(counts[day - timedelta(days=d)] for d in range(2, 5))
    earlier = sum(counts[day - timedelta(days=d)] for d in range(5, 26))
    return recent >= 2 and recent >= 3 * max(1 / 3, earlier / 7)


def run():
    db = RecentDB(2021)
    start, end = date(2021, 1, 1), date(2021, 9, 30)
    cache = json.loads((ROOT / "forum-prices.json").read_text())
    counts = defaultdict(Counter)
    with (ROOT / "daily.csv").open() as f:
        for r in csv.DictReader(f):
            if r["source"] == "forum" and r["symbol"] != "SPY":
                counts[r["symbol"]][date.fromisoformat(r["day"])] += sum(
                    int(r[k]) for k in ("positive", "negative", "neutral")
                )
    spy = {b.trading_date: opening(b) for b in db.get_bars("SPY", start, end)}
    days = sorted(spy)
    rows = []
    for s, mentions in counts.items():
        prices = {b.trading_date: opening(b) for b in db.get_bars(s, start, end)}
        if s in cache and set(map(str, prices)).issubset(cache[s]):
            prices = {date.fromisoformat(k): v for k, v in cache[s].items()}
        for i, day in enumerate(days):
            if not date(2021, 2, 22) <= day <= date(2021, 8, 16) or day < min(mentions) + timedelta(
                days=2
            ):
                continue
            if not all(d in prices for d in days[i - 19 : i + 7]):
                continue
            high = max(prices[d] for d in days[i - 19 : i + 1])
            a, b = days[i + 1], days[i + 6]
            rows.append(
                (
                    s,
                    spike(mentions, day),
                    max(prices[d] for d in days[i + 1 : i + 6]) > high,
                    prices[b] / prices[a] - spy[b] / spy[a],
                )
            )
    results = []
    for exclude in (False, True):
        subset = [r for r in rows if not exclude or r[0] != "GME"]
        for active in (True, False):
            sample = [r for r in subset if r[1] == active]
            results.append(
                dict(
                    exclude_gme=exclude,
                    spike=active,
                    n=len(sample),
                    symbols=len({r[0] for r in sample}),
                    breakout=mean(r[2] for r in sample),
                    excess=mean(r[3] for r in sample),
                )
            )
    write("discussion.csv", results)


if __name__ == "__main__":
    run()
