"""Post-selection calendar sensitivity. July starts never enter the tuning score."""

import csv
import json
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from math import expm1, log
from statistics import mean

from algotrading.activity import rank_activity
from algotrading.market_window import MarketWindow
from algotrading.regimes import REFERENCES
from tools.regime_study import ReferenceDB
from tools.robustness import replay
from tools.tune_defaults import GRID, OUT


def july(year):
    start, end = date(year, 7, 1), date(year + 1, 6, 30)
    db = ReferenceDB(year)
    stocks, _ = rank_activity(db, start, "liquid", 100)
    etfs = GRID["short-ridge"][0]["symbols"].split()
    window = MarketWindow(db, list(dict.fromkeys([*stocks, *etfs, *REFERENCES])), end)
    days = window.trading_dates(start, end, ["SPY"])
    rows = []
    for rule, i in json.loads((OUT / "final.json").read_text()).items():
        if not i:
            continue
        for index in (0, i):
            params = dict(GRID[rule][index])
            basket = stocks if params.pop("symbols") == "@liquid100" else etfs
            for seed in (0, 509, 563, 601, 641, 683):
                r = replay(
                    window,
                    days,
                    basket,
                    rule,
                    "friction" if seed else "base",
                    seed or 42,
                    {},
                    overrides=params,
                )
                rows.append(
                    dict(
                        start=days[0],
                        end=days[-1],
                        rule=rule,
                        index=index,
                        seed=seed,
                        net_return=r["values"][-1] / 100000 - 1,
                        stale=r["stale"],
                    )
                )
    return rows


if __name__ == "__main__":
    with ProcessPoolExecutor(4) as pool:
        rows = [r for batch in pool.map(july, range(2007, 2025)) for r in batch]
    with (OUT / "july.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    for key in sorted({(r["rule"], r["index"], bool(r["seed"])) for r in rows}):
        data = [r for r in rows if (r["rule"], r["index"], bool(r["seed"])) == key]
        print(
            key, expm1(mean(log(1 + r["net_return"]) for r in data)), sum(r["stale"] for r in data)
        )
