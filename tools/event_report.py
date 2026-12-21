"""Reproduce the app comparisons and cost sensitivities from local data."""

import csv
from pathlib import Path
from statistics import mean

from algotrading.event_lab import study


def comparisons():
    for bps in (0, 10, 25):
        for mode, window in (("earnings", 60), ("language", 20), ("language", 60), ("minute", 60)):
            for horizon in (1,) if mode == "minute" else (1, 5):
                for delay in (5, 15) if mode == "minute" else (0,):
                    params = dict(mode=mode, window=window, horizon=horizon, delay=delay, bps=bps)
                    result = study(params, Path("data/research/articles/testing.db"))
                    if not result["result"]["n"]:
                        continue
                    rows = [r for r in result["details"] if r["status"] == "settled"]
                    months = {r["day"][:7] for r in rows}
                    positive = sum(
                        mean(r["edge"] for r in rows if r["day"][:7] == m) > 0 for m in months
                    )
                    yield dict(
                        mode=mode,
                        window=window if mode == "language" else "",
                        sessions=horizon if mode != "minute" else "",
                        delay=delay,
                        bps=bps,
                        first=result["first"],
                        last=result["last"],
                        baseline_n=result["baseline"]["n"],
                        baseline_excess=result["baseline"]["excess"],
                        **result["result"],
                        positive_months=positive,
                        months=len(months),
                    )


if __name__ == "__main__":
    rows = list(comparisons())
    with Path("docs/articles/event-results.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
