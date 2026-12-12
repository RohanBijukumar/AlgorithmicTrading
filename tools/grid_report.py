"""Evidence for the frozen rules and diagnostic distribution of the full search."""

import csv
import json
from collections import defaultdict

import numpy as np

from tools.grid_study import BASE, CONTROL, GRID, metrics, neighbors
from tools.rank_study import CACHE, OUT, YEARS, write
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


def explorer():
    with (OUT / "grid.csv").open() as f:
        data = {
            r["config"]: {
                k: round(float(r[k]), 6)
                for k in (
                    "growth",
                    "drawdown",
                    "sharpe",
                    "audit_growth",
                    "audit_drawdown",
                    "audit_neighbor_growth",
                    "low",
                    "high",
                    "relative",
                )
            }
            for r in csv.DictReader(f)
        }
    with (OUT / "selection.csv").open() as f:
        for r in csv.DictReader(f):
            key = "-".join(r[k] for k in ("family", "lookback", "holdings", "cadence"))
            data[key].update(
                {k: round(float(r[k]), 6) for k in ("initial_growth", "validation_growth")}
            )
    frozen = ["-".join(map(str, k)) for k in json.loads((OUT / "frozen.json").read_text())]
    template = OUT / "explorer.html"
    before, tail = template.read_text().split("/*DATA*/")
    after = tail.split("/*END*/")[1]
    template.write_text(
        before
        + "/*DATA*/"
        + json.dumps(dict(data=data, frozen=frozen), separators=(",", ":"), allow_nan=False)
        + "/*END*/"
        + after
    )


if __name__ == "__main__":
    finalists()
    grid()
    explorer()
