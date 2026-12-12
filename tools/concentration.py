"""Post-selection stock exclusions, earlier periods, and alternative liquidity baskets."""

from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import date, timedelta

import numpy as np

from algotrading.activity import rank_activity
from tools.rank_study import YEARS, universe, write
from tools.robustness import MarketWindow, RecentDB, replay
from tools.robustness_report import stats

POS = dict(
    lookback_days=189, skip_days=21, top_n=5, rank_buffer=5, positive_only=1, rebalance_days=10
)


def run(data, name):
    if name == "default":
        return replay(*data, "momentum", "base", 42, {})
    if name == "equal":
        return replay(*data, "equal-weight", "base", 42, {})
    return replay(
        *data,
        "buffered-momentum",
        "base",
        42,
        {},
        overrides={**POS, "cash_reserve_pct": 30 if name == "positive70" else 0},
    )


def exclusions(year):
    w, days, symbols = universe(year)
    base = run((w, days, symbols), "positive")
    original = base["values"][-1]
    ratios = {}
    for s in symbols:
        test = run((w, days, [stock for stock in symbols if stock != s]), "positive")
        ratios[s] = test["values"][-1] / original
    return original / 100000, ratios


def alternative(year):
    db = RecentDB(year)
    rows = []
    specs = (
        [("earlier", 1, "liquid", 100)]
        if year < 2007
        else [
            ("top50", 1, "liquid", 50),
            ("top150", 1, "liquid", 150),
            ("volume", 1, "volume", 100),
        ]
    )
    if 2007 <= year < 2025:
        specs.extend((f"month-{m}", m, "liquid", 100) for m in (1, 4, 7, 10))
    for label, month, kind, n in specs:
        start = date(year, month, 1)
        end = date(year + 1, month, 1) - timedelta(days=1)
        stocks, _ = rank_activity(db, start, kind, n)
        window = MarketWindow(db, stocks + ["SPY"], end)
        dates = window.trading_dates(start, end, ["SPY"])
        if any(not window.get_bars(s, start, end) for s in stocks):
            raise ValueError(f"incomplete basket {label} {year}")
        for policy in ("positive", "positive70", "default", "equal"):
            rows.append((label, policy, run((window, dates, stocks), policy)))
    return rows


def study():
    groups = defaultdict(list)
    with ProcessPoolExecutor(max_workers=4) as pool:
        for result in pool.map(alternative, range(2001, 2026)):
            for label, policy, row in result:
                groups[label, policy].append(row)
        write(
            "alternative.csv",
            [
                dict(
                    basket=label,
                    policy=policy,
                    years=len(rows),
                    **stats(rows, len(rows)),
                    stale=sum(r["stale"] for r in rows),
                )
                for (label, policy), rows in groups.items()
            ],
        )
        values = list(pool.map(exclusions, YEARS))
    base = np.prod([v for v, _ in values]) ** (1 / len(values))
    records = []
    for stock in sorted(set().union(*(set(r) for _, r in values))):
        factor = np.prod([r.get(stock, 1) for _, r in values]) ** (1 / len(values))
        records.append(
            dict(
                omitted=stock,
                years_present=sum(stock in r for _, r in values),
                growth=base * factor - 1,
                change=base * (factor - 1),
            )
        )
    write("exclusions.csv", records)


if __name__ == "__main__":
    study()
