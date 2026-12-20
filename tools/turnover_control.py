"""Five-session equal-weight comparator with a 0.2 percentage point drift band."""

import csv
from concurrent.futures import ProcessPoolExecutor

from tools.turnover_study import OUT, SEEDS, account, panel


def compare(market):
    w, days, baskets = panel(market)
    rows = []
    for phase in range(5):
        plans = {}
        for i, day in enumerate(days[:-1]):
            if not i or day.year != days[i - 1].year:
                first = i
            if (i - first) % 5 == phase:
                plans[i] = {"equal": dict.fromkeys(baskets[day.year], 0)}
        case = ("equal", len(baskets[2007]), 0, 0.2)
        for seed in (0, -1, *SEEDS):
            rows.append(
                dict(market=market, phase=phase, **account(w, days, baskets, plans, case, seed))
            )
    with (OUT / f"{market}-equal.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(max_workers=2) as pool:
        list(pool.map(compare, ["stocks", "etfs"]))
