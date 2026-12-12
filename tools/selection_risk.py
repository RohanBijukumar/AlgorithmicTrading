"""Exhaustive complementary-year selection diagnostic on annual log wealth."""

import csv
from itertools import combinations

import numpy as np

from tools.rank_study import OUT, write


def complementary(scores):
    # Anchor one year and evaluate both directions of each pair exactly once.
    n, k = scores.shape
    if n % 2 or k < 2:
        raise ValueError("even number of years and at least two candidates required")
    first = np.array([(0, *idx) for idx in combinations(range(1, n), n // 2 - 1)])
    total = scores.sum(axis=0)
    ranks = []
    for i in range(0, len(first), 256):
        ix = first[i : i + 256]
        mask = np.zeros((len(ix), n))
        mask[np.arange(len(ix))[:, None], ix] = 1
        a = mask @ scores
        b = total - a
        for train, test in ((a, b), (b, a)):
            winner = train.argmax(axis=1)
            outcome = test[np.arange(len(test)), winner][:, None]
            q = ((test < outcome).sum(1) + 0.5 * (test == outcome).sum(1)) / k
            ranks.extend(q.tolist())
    return dict(
        splits=len(ranks),
        fraction_below_median=np.mean(np.array(ranks) < 0.5),
        median_percentile=np.median(ranks),
        bottom_decile=np.mean(np.array(ranks) < 0.1),
        top_decile=np.mean(np.array(ranks) > 0.9),
    )


def run():
    with (OUT / "yearly.csv").open() as f:
        reader = csv.DictReader(f)
        names = [k for k in reader.fieldnames if k != "year" and not k.startswith("equal")]
        values = np.log1p([[float(row[k]) for k in names] for row in reader])
    results = []
    for start in (0, 1):
        for family in ("all", "plain", "skip", "both", "buffer", "risk"):
            ix = [i for i, k in enumerate(names) if family == "all" or k.startswith(family)]
            results.append(
                dict(
                    first_year=2007 + start,
                    last_year=2024 + start,
                    family=family,
                    candidates=len(ix),
                    **complementary(values[start : start + 18, ix]),
                )
            )
    write("selection-risk.csv", results)


if __name__ == "__main__":
    run()
