"""Lagged text features and matched five-session price-only comparisons."""

import csv
from datetime import date

import numpy as np

from tools.market_feature_study import score_groups, training_panel
from tools.text_signals import OUT, ROOT
from tools.turnover_study import SEEDS, MarketWindow, RecentDB, account, rank_activity

START = date(2012, 1, 1)
END = date(2019, 12, 31)
ORIGIN = date(2010, 1, 1)
GROUPS = {
    "price": (),
    "tone": (0, 3),
    "attention": (1, 2, 4, 5),
    "news": (0, 1, 2),
    "partner": (3, 4, 5),
    "combined": tuple(range(6)),
}


def trailing(counts):
    """Row t uses days t-8 to t-2 inclusive vs the preceding 28 days."""
    cs = np.concatenate((np.zeros_like(counts[:1]), counts.cumsum(axis=0)))
    i = np.arange(len(counts))
    recent = cs[(i - 1).clip(0)] - cs[(i - 8).clip(0)]
    previous = cs[(i - 8).clip(0)] - cs[(i - 36).clip(0)]
    pos, neg = recent[..., 0], recent[..., 1]
    n = recent.sum(axis=-1)
    return np.stack(
        (
            (pos - neg) / (n + 2),
            np.log1p(n) - np.log1p(previous.sum(axis=-1) / 4),
            2 * np.minimum(pos, neg) / (n + 2),
        ),
        axis=-1,
    )


def matrix(symbols):
    result = []
    for source in ["news", "partner"]:
        counts = np.zeros(((END - ORIGIN).days + 1, len(symbols), 3), dtype=np.int32)
        with (ROOT / "daily.csv").open() as f:
            for r in csv.DictReader(f):
                if r["source"] != source or r["symbol"] not in symbols:
                    continue
                d = date.fromisoformat(r["day"])
                if ORIGIN <= d <= END:
                    counts[(d - ORIGIN).days, symbols[r["symbol"]]] = [
                        int(r[k]) for k in ("positive", "negative", "neutral")
                    ]
        result.append(trailing(counts))
    return np.concatenate(result, axis=2)


def run():
    db = RecentDB(2012)
    baskets = {y: rank_activity(db, date(y, 1, 1), "liquid", 100)[0] for y in range(2012, 2020)}
    ids = {s: i for i, s in enumerate(sorted(set().union(*baskets.values())))}
    text = matrix(ids)
    w = MarketWindow(db, [*ids, "SPY"], END)
    days = w.trading_dates(START, END, ["SPY"])
    rows = []
    for phase in range(5):
        plans = {g: {} for g in GROUPS}
        for i, day in enumerate(days[:-1]):
            w.frontier = day
            if not i or day.year != days[i - 1].year:
                first = i
            if (i - first) % 5 != phase:
                continue
            h = {s: w.contiguous_bars(s, day, 279) for s in baskets[day.year]}
            bars, dates, x, y = training_panel(h, day)
            if dates[0] < ORIGIN:
                raise ValueError("Insufficient text history")
            extra = text[np.ix_([(d - ORIGIN).days for d in dates], [ids[s] for s in bars])]
            for g, scores in score_groups(bars, x, y, extra, GROUPS).items():
                plans[g][i] = scores
        for g in GROUPS:
            for age in (0, 10):
                for seed in (0, -1, *SEEDS):
                    stats = account(
                        w,
                        days,
                        baskets,
                        plans[g],
                        ("ridge", 4, 50, 2),
                        seed,
                        max_age=age,
                        measure=True,
                    )
                    rows.append(dict(phase=phase, features=g, exit_age=age, **stats))
        print("completed", phase, flush=True)
    with (OUT / "accounts.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    run()
