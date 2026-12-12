"""Retain all annual grid results. Freeze the shortlist before summarizing audit returns."""

import itertools
import json
from concurrent.futures import ProcessPoolExecutor
from statistics import median

import numpy as np

from tools.rank_study import CACHE, OUT, universe, write
from tools.robustness import SEEDS, replay
from tools.robustness_report import stats

AXES = ((63, 105, 126, 189, 252), (5, 10, 15, 20), (10, 21, 42))
FAMILIES = {
    "plain": ("momentum", {}),
    "skip": ("buffered-momentum", {"skip_days": 21, "rank_buffer": 0}),
    "buffer": ("buffered-momentum", {"skip_days": 0, "rank_buffer": 5}),
    "both": ("buffered-momentum", {"skip_days": 21, "rank_buffer": 5}),
}
for target, window in itertools.product((10, 15, 20), (21, 63)):
    FAMILIES[f"risk{target}w{window}"] = (
        "risk-momentum",
        {
            "skip_days": 21,
            "rank_buffer": 5,
            "volatility_target_pct": target,
            "volatility_days": window,
        },
    )
GRID = list(itertools.product(FAMILIES, *AXES))
BASE = ("plain", 126, 10, 21)
CONTROL = ("equal", 0, 0, 21)


def run(args, key, case="base", seed=42):
    name, lookback, n, cadence = key
    if name == "equal":
        rule, overrides = "equal-weight", {}
    else:
        rule, fixed = FAMILIES[name]
        overrides = dict(fixed, lookback_days=lookback, top_n=n, rebalance_days=cadence)
    return replay(*args, rule, case, seed, {}, overrides=overrides)


def compute(year):
    args = universe(year)
    values = np.array([run(args, k)["values"] for k in [*GRID, CONTROL]])
    np.save(CACHE / f"grid-{year}.npy", values)
    print(year, len(values), flush=True)


def metrics(years, key):
    values = [{"values": arr[key], "exposure": 0, "turnover": 0} for arr in years]
    result = stats(values, len(years))
    logs = np.log([row["values"][-1] / 100000 for row in values])
    return {k: float(result[k]) for k in ("growth", "drawdown", "sharpe")} | {
        "score": float(np.median(logs) + 0.25 * result["drawdown"])
    }


def neighbors(key):
    for i, axis in enumerate(AXES, 1):
        idx = axis.index(key[i])
        for j in (idx - 1, idx + 1):
            if 0 <= j < len(axis):
                yield key[:i] + (axis[j],) + key[i + 1 :]


def select(years):
    # Selection sees no observations from 2020 onward.
    if sorted(years) != list(range(2007, 2020)):
        raise ValueError("selection needs 2007-2019 only")
    dev = [years[y] for y in range(2007, 2015)]
    valid = [years[y] for y in range(2015, 2020)]
    details = {}
    for i, k in enumerate(GRID):
        details[k] = {
            f"{split}_{field}": v
            for split, rows in (("initial", dev), ("validation", valid))
            for field, v in metrics(rows, i).items()
        }
    for k, row in details.items():
        row["local_score"] = median(
            min(details[j]["initial_score"], details[j]["validation_score"])
            for j in [k, *neighbors(k)]
        )
    # Each distinct risk profile is a candidate. Select one risk profile across the six.
    shortlist = []
    for fam in ("plain", "skip", "buffer", "both", "risk"):
        candidates = [k for k in GRID if k[0].startswith(fam)]
        shortlist.append(max(candidates, key=lambda k: details[k]["local_score"]))
    return details, shortlist


def save_selection():
    details, shortlist = select({y: np.load(CACHE / f"grid-{y}.npy") for y in range(2007, 2020)})
    (OUT / "frozen.json").write_text(json.dumps(shortlist, indent=2) + "\n")
    write(
        "selection.csv",
        [
            dict(family=k[0], lookback=k[1], holdings=k[2], cadence=k[3], **r)
            for k, r in details.items()
        ],
    )


def evaluate(year):
    args = universe(year)
    keys = list(
        dict.fromkeys([BASE, CONTROL, *map(tuple, json.loads((OUT / "frozen.json").read_text()))])
    )
    results = []
    for key in keys:
        for case, seed in [
            ("base", 42),
            ("cost", 42),
            ("delay", 42),
            *(("friction", s) for s in SEEDS),
        ]:
            results.append({"key": "-".join(map(str, key)), **run(args, key, case, seed)})
    (CACHE / f"final-{year}.json").write_text(json.dumps(results))


def pool_run(fn, years):
    with ProcessPoolExecutor(max_workers=4) as pool:
        list(pool.map(fn, years))


if __name__ == "__main__":
    pool_run(compute, range(2007, 2020))
    save_selection()
