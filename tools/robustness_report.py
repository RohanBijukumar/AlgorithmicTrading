"""Aggregate the paired study. Outputs contain metrics only, never price histories."""

import csv
import hashlib
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

from tools.robustness import CAPITAL, ETF_RULES, ROOT, SEEDS, SINGLE, YEARS, load_registry

DEST = Path("docs/robustness")


def write(name, rows):
    with (DEST / name).open("w", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    k: round(float(v), 7) if isinstance(v, (float, np.floating)) else v
                    for k, v in row.items()
                }
            )


def control(rule):
    if rule.startswith("equal:") or rule in ("buy-and-hold", "equal-weight"):
        return rule
    if rule in SINGLE:
        return "buy-and-hold"
    if rule in ETF_RULES:
        return "equal:" + rule
    return "equal-weight"


def stats(rows, years):
    gross = np.array([r["values"][-1] / CAPITAL for r in rows])
    daily = np.concatenate(
        [np.diff(np.r_[CAPITAL, r["values"]]) / np.r_[CAPITAL, r["values"][:-1]] for r in rows]
    )
    wealth = np.cumprod(np.r_[1, 1 + daily])
    return dict(
        growth=np.prod(gross) ** (1 / years) - 1,
        drawdown=min(wealth / np.maximum.accumulate(wealth)) - 1,
        sharpe=daily.mean() / daily.std(ddof=1) * np.sqrt(252) if daily.std() else 0,
        exposure=np.mean([r["exposure"] for r in rows]),
        gross_turnover=sum(r["turnover"] for r in rows) / years,
    )


def bounds(differences):
    """Joint centred, paired whole-year bootstrap with a max standardized error band."""
    x = np.asarray(differences, dtype=float)
    n = len(x)
    sigma = x.std(axis=0, ddof=1) / np.sqrt(n)
    if min(sigma) <= 0:
        raise ValueError("Degenerate comparison")
    draws = np.random.default_rng(113).multinomial(n, np.full(n, 1 / n), size=50000)
    centered = (draws / n) @ (x - x.mean(axis=0))
    cutoff = np.quantile(np.max(abs(centered / sigma), axis=1), 0.95)
    return np.expm1(x.mean(axis=0) - cutoff * sigma), np.expm1(x.mean(axis=0) + cutoff * sigma)


def dashboard(summary, paths):
    from algotrading.strategy_config import CATALOG

    labels = {k: v[0] for k, v in CATALOG.items()}
    labels.update(
        {
            "buy-and-hold": "SPY buy & hold",
            "stock-hold": "Stock basket hold",
            "monthly-trend": "Monthly SPY trend",
            "equal-weight": "Equal weight · stocks",
            "equal:dual-momentum": "Equal · 7 ETFs",
            "equal:time-series-momentum": "Equal · 5 ETFs",
            "equal:inverse-volatility": "Equal · 3 ETFs",
        }
    )
    target = DEST / "compare.html"
    prefix, tail = target.read_text().split("/*RESULTS*/")
    suffix = tail.split("/*END*/")[1]
    payload = {r["rule"]: dict(r, name=labels[r["rule"]], path=paths[r["rule"]]) for r in summary}
    target.write_text(
        prefix
        + "/*RESULTS*/"
        + json.dumps(payload, allow_nan=False, separators=(",", ":"))
        + "/*END*/"
        + suffix
    )


def report():
    paths = defaultdict(lambda: [[1, 0]])
    peaks = defaultdict(lambda: 1.0)
    groups = defaultdict(list)
    annual = []
    coverage = []
    for y in YEARS:
        obj = json.loads((ROOT / f"year-{y}.json").read_text())
        coverage.append(
            dict(
                year=y,
                first=obj["dates"][0],
                last=obj["dates"][-1],
                test_sessions=len(obj["dates"]),
                **obj["meta"],
                basket_hash=hashlib.sha256(json.dumps(obj["stocks"]).encode()).hexdigest(),
                incomplete=" ".join(
                    f"{s}({n})" for s, n in obj["coverage"].items() if n != len(obj["dates"])
                ),
            )
        )
        for r in obj["results"]:
            assert len(r["values"]) == len(obj["dates"])
            if y < 2026:
                groups[r["rule"], r["case"], r["seed"]].append(r)
                if r["case"] == "base":
                    key = r["rule"]
                    baseline = paths[key][-1][0]
                    for i, v in enumerate(r["values"]):
                        wealth = baseline * v / CAPITAL
                        peaks[key] = max(wealth, peaks[key])
                        if (
                            i == len(obj["dates"]) - 1
                            or obj["dates"][i][:7] != obj["dates"][i + 1][:7]
                        ):
                            paths[key].append([wealth, wealth / peaks[key] - 1])
            annual.append(
                {
                    **{
                        k: r[k]
                        for k in (
                            "year",
                            "rule",
                            "case",
                            "seed",
                            "trades",
                            "attempts",
                            "missed",
                            "partial",
                            "rejected",
                            "stale",
                            "fees",
                            "mid_loss",
                        )
                    },
                    "period_return": r["values"][-1] / CAPITAL - 1,
                    **{k: v for k, v in stats([r], 1).items() if k != "growth"},
                }
            )
    write("annual.csv", annual)
    write("coverage.csv", coverage)
    summary = []
    results = {}
    gross = {}
    for key, rows in groups.items():
        assert [r["year"] for r in rows] == list(YEARS)[:-1]
        results[key] = stats(rows, 19)
        gross[key] = np.array([r["values"][-1] / CAPITAL for r in rows])
    rules = [k[0] for k in groups if k[1] == "base"]
    active = [rule for rule in rules if control(rule) != rule]
    diffs = np.column_stack(
        [np.log(gross[r, "base", 42] / gross[control(r), "base", 42]) for r in active]
    )
    low, high = bounds(diffs)
    for rule in rules:
        ref = control(rule)
        base = rule, "base", 42
        ratio = gross[base] / gross[ref, "base", 42]
        idx = active.index(rule) if rule in active else None
        friction = [results[rule, "friction", s]["growth"] for s in SEEDS]
        edges = [
            results[rule, "friction", s]["growth"] - results[ref, "friction", s]["growth"]
            for s in SEEDS
        ]
        mid = max(r["mid_loss"] for r in groups[base])
        summary.append(
            dict(
                rule=rule,
                control=ref,
                **results[base],
                wins=int(sum(ratio > 1)),
                relative_growth=np.prod(ratio) ** (1 / 19) - 1,
                joint_low=low[idx] if idx is not None else "",
                joint_high=high[idx] if idx is not None else "",
                cost=results[rule, "cost", 42]["growth"],
                delay=results[rule, "delay", 42]["growth"],
                friction_min=min(friction),
                friction_median=np.median(friction),
                friction_max=max(friction),
                friction_edge_min=min(edges),
                friction_edge_median=np.median(edges),
                liquid50=results.get((rule, "narrow", 42), {}).get("growth", ""),
                worst_mid_weight=mid,
                one_writeoff_growth=(1 + results[base]["growth"]) * (1 - mid) ** (1 / 19) - 1,
                worst_year=min(gross[base]) - 1,
                **{
                    f"relative_{2007 + a}_{2006 + b}": np.prod(ratio[a:b]) ** (1 / (b - a)) - 1
                    for a, b in [(0, 6), (6, 13), (13, 19)]
                },
            )
        )
    for path in paths.values():
        assert len(path) == 229
        path[:] = [[round(v, 6), round(d, 6)] for v, d in path]
    dashboard(summary, paths)
    write("summary.csv", summary)
    write("scenarios.csv", [dict(rule=r, case=c, seed=s, **v) for (r, c, s), v in results.items()])
    cont = json.loads((ROOT / "continuous.json").read_text())
    write(
        "continuous.csv",
        [
            dict(
                rule=r["rule"],
                case=r["case"],
                period=r["period"],
                **stats([r], 19),
                trades=r["trades"],
                stale=r["stale"],
            )
            for r in cont["results"]
        ],
    )
    print("Registry", load_registry()["_sha256"], len(annual), "annual replays")
    for row in summary:
        print(
            f"{row['rule']:28}",
            *(
                f"{row[k] * 100:5.1f}" if row[k] != "" else "    -"
                for k in [
                    "growth",
                    "drawdown",
                    "cost",
                    "delay",
                    "friction_median",
                    "relative_growth",
                    "joint_low",
                    "joint_high",
                    "liquid50",
                ]
            ),
            row["wins"],
        )


if __name__ == "__main__":
    report()
