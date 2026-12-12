"""Evidence for the frozen rules and diagnostic distribution of the full search."""

import json
from collections import defaultdict

import numpy as np

from tools.grid_study import BASE, CONTROL, GRID, metrics, neighbors
from tools.rank_study import CACHE, YEARS, write
from tools.robustness_report import stats

PERIODS = {
    "full": slice(None),
    "initial": slice(0, 8),
    "validation": slice(8, 13),
    "audit": slice(13, None),
}


def paired(rows, ref):
    log_ratio = np.log([a["values"][-1] / b["values"][-1] for a, b in zip(rows, ref, strict=True)])
    return dict(relative=np.expm1(log_ratio.mean()), wins=int((log_ratio > 0).sum()))


def finalists():
    groups = defaultdict(list)
    for year in YEARS:
        for row in json.loads((CACHE / f"final-{year}.json").read_text()):
            groups[row["key"], row["case"], row["seed"]].append(row)
    records = []
    for (key, case, seed), rows in groups.items():
        for period, sl in PERIODS.items():
            ref = groups["equal-0-0-21", case, seed][sl]
            block = rows[sl]
            records.append(
                dict(
                    config=key,
                    execution=case,
                    seed=seed,
                    period=period,
                    **stats(block, len(block)),
                    **paired(block, ref),
                    worst=min(r["values"][-1] / 100000 - 1 for r in block),
                    annual_fills=np.mean([r["trades"] for r in block]),
                )
            )
    write("finalists.csv", records)


def grid():
    years = [np.load(CACHE / f"grid-{year}.npy") for year in YEARS]
    annual = np.array([values[:, -1] for values in years])
    # Bootstrap whole years jointly, preserving dependence across all 600 rules.
    differences = np.log(annual[:, :-1] / annual[:, [-1]])
    mean = differences.mean(axis=0)
    se = differences.std(axis=0, ddof=1) / np.sqrt(len(years))
    if not np.all(se > 0):
        raise ValueError("degenerate grid comparison")
    draws = np.random.default_rng(113).multinomial(
        len(years), np.full(len(years), 1 / len(years)), size=20000
    )
    errors = draws @ (differences - mean) / len(years)
    cutoff = np.quantile(np.max(abs(errors / se), axis=1), 0.95)
    audit = {k: metrics(years[13:], i) for i, k in enumerate(GRID)}
    control = metrics(years[13:], -1)
    records = []
    for i, k in enumerate(GRID):
        nearby = [audit[v]["growth"] for v in neighbors(k)]
        records.append(
            dict(
                config="-".join(map(str, k)),
                **metrics(years, i),
                relative=np.expm1(mean[i]),
                low=np.expm1(mean[i] - se[i] * cutoff),
                high=np.expm1(mean[i] + se[i] * cutoff),
                audit_growth=audit[k]["growth"],
                audit_drawdown=audit[k]["drawdown"],
                audit_beats_equal=audit[k]["growth"] > control["growth"],
                audit_beats_momentum=audit[k]["growth"] > audit[BASE]["growth"],
                audit_neighbor_growth=np.median(nearby),
            )
        )
    write("grid.csv", records)
    write(
        "yearly.csv",
        [
            dict(
                year=year,
                **{
                    "-".join(map(str, k)): v / 100000 - 1
                    for k, v in zip([*GRID, CONTROL], row, strict=True)
                },
            )
            for year, row in zip(YEARS, annual, strict=True)
        ],
    )


if __name__ == "__main__":
    finalists()
    grid()
