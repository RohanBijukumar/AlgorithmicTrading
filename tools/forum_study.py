"""Descriptive event returns for single-cashtag titles. No simulated portfolio."""

import csv
import json
from bisect import bisect_left
from collections import Counter, defaultdict
from datetime import date, timedelta
from statistics import mean, median
from time import sleep

from algotrading.providers import YahooChartMarketDataProvider
from algotrading.short_ridge import opening
from tools.robustness import RecentDB
from tools.text_signals import OUT, ROOT


def main():
    db = RecentDB(2021)
    start, end = date(2021, 1, 1), date(2021, 9, 30)
    events = defaultdict(Counter)
    spy = {b.trading_date: opening(b) for b in db.get_bars("SPY", start, end)}
    days = sorted(spy)
    with (ROOT / "daily.csv").open() as f:
        for r in csv.DictReader(f):
            if r["source"] != "forum" or r["symbol"] == "SPY":
                continue
            i = bisect_left(days, date.fromisoformat(r["day"]) + timedelta(days=2))
            if i + 6 >= len(days):
                raise ValueError("Event outside study calendar")
            events[r["symbol"], i].update(
                {k: int(r[k]) for k in ("positive", "negative", "neutral")}
            )
    prices = {
        s: {b.trading_date: opening(b) for b in db.get_bars(s, start, end)}
        for s in {s for s, _ in events}
    }
    # Never mix differing price bases within a series. Keep the stock research snapshot frozen.
    cache = ROOT / "forum-prices.json"
    saved = json.loads(cache.read_text()) if cache.exists() else {}
    provider = YahooChartMarketDataProvider()
    needed = sorted({s for (s, i) in events if not all(d in prices[s] for d in days[i : i + 7])})
    for s in needed:
        if s not in saved:
            r = provider.fetch_daily(s, start, end)
            sleep(0.25)
            if not r.success or not r.bars:
                print("Missing Yahoo history", s, r.error_message, flush=True)
                if "429" in str(r.error_message):
                    raise RuntimeError("Yahoo rate limit")
                continue
            saved[s] = {
                str(b.trading_date): opening(b) for b in r.bars if b.open > 0 and b.close > 0
            }
            cache.write_text(json.dumps(saved))
        if set(map(str, prices[s])).issubset(saved[s]):
            prices[s] = {date.fromisoformat(k): v for k, v in saved[s].items()}
    results = []
    skipped = 0
    for (s, i), counts in sorted(events.items()):
        if not all(d in prices[s] for d in days[i : i + 7]):
            skipped += 1
            continue
        a, b = days[i + 1], days[i + 6]
        tone = counts["positive"] - counts["negative"]
        results.append(
            dict(
                symbol=s,
                decision=str(days[i]),
                entry=str(a),
                exit=str(b),
                titles=sum(counts.values()),
                tone="positive" if tone > 0 else "negative" if tone < 0 else "mixed_or_neutral",
                excess=prices[s][b] / prices[s][a] - spy[b] / spy[a],
            )
        )
    with (OUT / "forum.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=results[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(results)
    report = dict(
        missing_price_events=skipped,
        events=len(results),
        tickers=len({r["symbol"] for r in results}),
    )
    for exclude in (False, True):
        for tone in ("positive", "negative", "mixed_or_neutral"):
            values = [
                r["excess"]
                for r in results
                if r["tone"] == tone and not (exclude and r["symbol"] == "GME")
            ]
            report[tone + ("_ex_gme" if exclude else "")] = dict(
                events=len(values), mean=mean(values), median=median(values)
            )
    (OUT / "forum-summary.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
