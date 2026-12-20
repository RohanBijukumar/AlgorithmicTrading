"""Summarize matched runs and preserve sign differences across schedules."""

import csv
from collections import defaultdict
from statistics import median

from tools.sentiment_study import GROUPS, OUT, SEEDS


def summary():
    groups = defaultdict(dict)
    with (OUT / "accounts.csv").open() as f:
        for r in csv.DictReader(f):
            group = groups[r["features"], int(r["exit_age"])]
            key = int(r["phase"]), int(r["seed"])
            if key in group:
                raise ValueError("Duplicate account")
            group[key] = r
    expected = {(i, s) for i in range(5) for s in [0, -1, *SEEDS]}
    for age in [0, 10]:
        for name in GROUPS:
            group = groups[name, age]
            if set(group) != expected:
                raise ValueError("Incomplete comparison")

            def med(k, seeds):
                return median(float(group[i, s][k]) for i in range(5) for s in seeds)

            diff = [
                float(group[k]["growth"]) - float(groups["price", age][k]["growth"])
                for k in expected
                if k[1] > 0
            ]
            yield dict(
                features=name,
                exit_age=age,
                base=med("growth", [0]),
                higher_cost=med("growth", [-1]),
                stress=med("growth", SEEDS),
                paired_delta=median(diff),
                wins=sum(v > 0 for v in diff),
                early_stress=med("early", SEEDS),
                later_stress=med("later", SEEDS),
                worst_stress=min(float(group[k]["drawdown"]) for k in expected if k[1] > 0),
                stale=max(int(r["stale"]) for r in group.values()),
            )


if __name__ == "__main__":
    rows = list(summary())
    with (OUT / "summary.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
