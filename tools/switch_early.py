"""A separate historical regime, already examined in earlier momentum studies."""

import csv
from concurrent.futures import ProcessPoolExecutor
from datetime import date

from tools.turnover_study import OUT, SEEDS, MarketWindow, RecentDB, account, rank_activity, signals


def run(phase):
    db = RecentDB(2001)
    baskets = {y: rank_activity(db, date(y, 1, 1), "liquid", 100)[0] for y in range(2001, 2007)}
    w = MarketWindow(db, sorted(set().union(*baskets.values(), {"SPY"})), date(2006, 12, 31))
    days = w.trading_dates(date(2001, 1, 1), date(2006, 12, 31), ["SPY"])
    plans = {}
    for i, day in enumerate(days[:-1]):
        w.frontier = day
        if not i or day.year != days[i - 1].year:
            first = i
        if (i - first) % 5 == phase:
            symbols = baskets[day.year]
            plans[i] = signals(w, day, symbols)
            plans[i]["equal"] = dict.fromkeys(symbols, 0)
    cases = [
        ("equal", 100, 0, 0.2),
        ("ridge", 4, 50, 2),
        ("ridge", 4, 100, 2),
        ("ridge", 10, 100, 2),
    ]
    return [
        dict(phase=phase, **account(w, days, baskets, plans, c, seed))
        for c in cases
        for seed in SEEDS
    ]


if __name__ == "__main__":
    with ProcessPoolExecutor(max_workers=2) as pool:
        rows = [r for block in pool.map(run, range(5)) for r in block]
    with (OUT / "early.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
