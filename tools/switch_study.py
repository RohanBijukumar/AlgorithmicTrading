"""Stress diagnostics for the most promising stock replacement thresholds."""

import csv
import random
from concurrent.futures import ProcessPoolExecutor

from tools.turnover_study import OUT, SEEDS, account, panel, signals

VARIANTS = {
    "original": {},
    "exit10": {"max_age": 10},
    "exit20": {"max_age": 20},
    "cash30": {"reserve": 30},
    "risk20": {"target": 20},
    "risk20-exit10": {"target": 20, "max_age": 10},
    "shuffle": {},
    "volatility": {},
}


def placebo(plans, days, seed, style):
    # Stable assignment within each year. Never introduce an ineligible symbol.
    result = {}
    for i, plan in plans.items():
        scores = plan["ridge"]
        names = sorted(scores)
        if style == "shuffle":
            order = sorted(
                names, key=lambda s: random.Random(f"{seed}/{days[i].year}/{s}").random()
            )
            fake = {s: scores[t] for s, t in zip(names, order)}
        else:
            order = sorted(names, key=lambda s: plan["quiet"][s])
            fake = dict(zip(order, sorted(scores.values(), reverse=True)))
        result[i] = {"ridge": fake}
    return result


def run(phase):
    w, days, baskets = panel("stocks")
    plans = {}
    for i, day in enumerate(days[:-1]):
        w.frontier = day
        if not i or day.year != days[i - 1].year:
            first = i
        if (i - first) % 5 == phase:
            plans[i] = signals(w, day, baskets[day.year])
    rows = []
    for seed in SEEDS:
        for variant, options in VARIANTS.items():
            plan = (
                placebo(plans, days, seed, variant)
                if variant in ("shuffle", "volatility")
                else plans
            )
            for n, hurdle in [(4, 50), (10, 100)]:
                result = account(
                    w, days, baskets, plan, ("ridge", n, hurdle, 2), seed, measure=True, **options
                )
                rows.append(dict(phase=phase, variant=variant, **result))
    print("completed", phase, flush=True)
    return rows


if __name__ == "__main__":
    with ProcessPoolExecutor(max_workers=3) as pool:
        rows = [r for block in pool.map(run, range(5)) for r in block]
    with (OUT / "holding.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
