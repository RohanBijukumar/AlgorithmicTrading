"""Chronological search with paired execution shocks. Run from repository root."""

import csv
import json
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from datetime import date
from math import expm1, log
from pathlib import Path
from statistics import mean, median

from algotrading.backtest import AgenticResearchStrategy
from algotrading.market_window import MarketWindow
from algotrading.regimes import REFERENCES
from tools.regime_study import ReferenceDB
from tools.robustness import ROOT, replay

OUT = Path("docs/tuning")
CACHE = ROOT / "tuning"
GRID = json.loads((OUT / "grid.json").read_text())
DEV = range(2007, 2019)
VAL = range(2019, 2023)
CONFIRM = range(2023, 2026)
TEST = (2026,)
SEEDS = (7, 19, 42, 71, 113)


class OfflineDiscovery(AgenticResearchStrategy):
    def generate_orders(self, context):
        # SPY is the calendar. Use the app's curated list without modifying the snapshot.
        return super().generate_orders(replace(context, fixed_basket=False))


def filename(rule, index, year, seed):
    return CACHE / f"{rule}-{index}-{year}-{seed}.json"


def simulate(task):
    year, choices, seeds = task
    saved = json.loads((ROOT / f"year-{year}.json").read_text())
    dates = list(map(date.fromisoformat, saved["dates"]))
    stocks = saved["stocks"]
    assets = list(
        dict.fromkeys(
            stocks
            + list(REFERENCES)
            + [
                s
                for opts in GRID.values()
                for s in opts[0].get("symbols", "").split()
                if not s.startswith("@")
            ]
        )
    )
    w = MarketWindow(ReferenceDB(year), assets, dates[-1])
    if year in TEST:
        from tools.exit_study import audited_quotes

        audited_quotes(w, dates, stocks)
    w.add_symbol = lambda symbol: None
    for rule, indices in choices.items():
        for index in indices:
            params = dict(GRID[rule][index])
            symbols = params.pop("symbols", "@liquid100")
            basket = stocks if symbols.startswith("@") else symbols.split()
            for seed in seeds:
                path = filename(rule, index, year, seed)
                if rule == "hybrid":
                    params["seed"] = seed or 42
                result = replay(
                    w,
                    dates,
                    basket,
                    rule,
                    "friction" if seed else "base",
                    seed or 42,
                    {},
                    overrides=params,
                    strategy_override=OfflineDiscovery() if rule == "agentic-research" else None,
                )
                peak = 100000
                dd = 0
                for value in result["values"]:
                    peak = max(peak, value)
                    dd = max(dd, 1 - value / peak)
                row = dict(
                    year=year,
                    rule=rule,
                    index=index,
                    seed=seed,
                    growth=log(value / 100000),
                    dd=dd,
                    trades=result["trades"],
                    stale=result["stale"],
                )
                path.write_text(json.dumps(row))
    print(year, len(choices), len(seeds), flush=True)


def run(years, choices, seeds):
    CACHE.mkdir(exist_ok=True)
    with ProcessPoolExecutor(6) as pool:
        list(pool.map(simulate, [(y, choices, seeds(y)) for y in years]))


def development():
    run(DEV, {k: range(len(v)) for k, v in GRID.items()}, cases)


def cases(year):
    if year in DEV:
        return (0, SEEDS[(year - 2007) % 5])
    if year in VAL:
        return (0, *SEEDS)
    if year in TEST:
        return (0, 307, 353, 397, 431, 491)
    if year in CONFIRM:
        return (0, 131, 157, 199, 233, 269)
    raise ValueError(year)


def read(rule, index, years):
    return [json.loads(filename(rule, index, y, s).read_text()) for y in years for s in cases(y)]


def metric(rows, field):
    # Give ordinary and stressed execution equal weight regardless of seed count.
    return mean(
        mean(r[field] for r in rows if bool(r["seed"]) == stress) for stress in (False, True)
    )


def score(rows):
    return metric(rows, "growth") - 0.25 * metric(rows, "dd")


def block_scores(rows):
    return [
        score([r for r in rows if start <= r["year"] < start + 4]) for start in (2007, 2011, 2015)
    ]


def nominate(rule):
    base = read(rule, 0, DEV)
    ref = block_scores(base)
    candidates = {0: 0}
    for index in range(1, len(GRID[rule])):
        rows = read(rule, index, DEV)
        deltas = [a - b for a, b in zip(block_scores(rows), ref)]
        if median(deltas) > 0 and metric(rows, "growth") > metric(base, "growth"):
            candidates[index] = (median(deltas) + mean(deltas)) / 2
    return max(candidates, key=candidates.get)


def passes(rows, base, seeds):
    # Require improvements under both ordinary and adverse execution.
    def gain(seed):
        return mean(r["growth"] for r in rows if r["seed"] == seed) - mean(
            r["growth"] for r in base if r["seed"] == seed
        )

    return (
        gain(0) > 0
        and median(gain(s) for s in seeds) > 0
        and metric(rows, "growth") > metric(base, "growth")
        and score(rows) > score(base)
        and metric(rows, "dd") <= metric(base, "dd") + 0.05
    )


def select(nominations, years):
    return {
        rule: i
        if i and passes(read(rule, i, years), read(rule, 0, years), cases(years[0])[1:])
        else 0
        for rule, i in nominations.items()
    }


def paired(mapping):
    return {rule: sorted({0, i}) for rule, i in mapping.items()}


def summarize(nominees, locked, final):
    phases = [
        ("screen", DEV, {k: range(len(v)) for k, v in GRID.items()}),
        ("validate", VAL, paired(nominees)),
        ("confirm", CONFIRM, paired(locked)),
        ("holdout", TEST, paired(final)),
    ]
    detail = []
    results = []
    for name, years, choices in phases:
        for rule, indices in choices.items():
            for i in indices:
                rows = read(rule, i, years)
                detail.extend(rows)
                results.append(
                    dict(
                        phase=name,
                        rule=rule,
                        index=i,
                        base_return=expm1(mean(r["growth"] for r in rows if not r["seed"])),
                        stressed_return=expm1(mean(r["growth"] for r in rows if r["seed"])),
                        average_drawdown=metric(rows, "dd"),
                        worst_drawdown=max(r["dd"] for r in rows),
                        score=score(rows),
                        avg_fills=metric(rows, "trades"),
                        stale_sessions=sum(r["stale"] for r in rows),
                    )
                )
    for filename, records in [("summary", results), ("runs", detail)]:
        with (OUT / f"{filename}.csv").open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=records[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(records)


def search():
    development()
    nominees = {rule: nominate(rule) for rule in GRID}
    print("Nominees", nominees, flush=True)
    run(VAL, paired(nominees), cases)
    locked = select(nominees, VAL)
    (OUT / "locked.json").write_text(json.dumps(locked, indent=2) + "\n")
    print("Locked", locked, flush=True)
    run(CONFIRM, paired(locked), cases)
    final = select(locked, CONFIRM)
    (OUT / "final.json").write_text(json.dumps(final, indent=2) + "\n")
    print("Final", final, flush=True)
    run(TEST, paired(final), cases)
    summarize(nominees, locked, final)


if __name__ == "__main__":
    search()
