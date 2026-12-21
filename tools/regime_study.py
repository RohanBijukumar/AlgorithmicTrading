"""Replay regime rotation on the original annual liquid baskets without writing app accounts."""

import csv
import json
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path
from statistics import median

from algotrading.analytics import performance_metrics
from algotrading.market_window import MarketWindow
from algotrading.models import MarketBar
from algotrading.regimes import REFERENCES, RegimeRotation
from tools.robustness import ROOT, SEEDS, RecentDB, replay

OUT = Path("docs/regimes")


class ReferenceDB(RecentDB):
    def get_bars(self, symbol, start, end, **kwargs):
        if symbol != "^VIX":
            return super().get_bars(symbol, start, end, **kwargs)
        with (ROOT / "yahoo_features/2026-12-18.csv").open() as f:
            rows = []
            for r in csv.DictReader(f):
                day = date.fromisoformat(r["as_of"])
                if max(start, self.lower) <= day <= end:
                    v = float(r["vix_level"])
                    rows.append(MarketBar(symbol, day, v, v, v, v, v, 0, "yahoo"))
            return rows


def year_run(year):
    saved = json.loads((ROOT / f"year-{year}.json").read_text())
    dates = list(map(date.fromisoformat, saved["dates"]))
    stocks = saved["stocks"]
    w = MarketWindow(ReferenceDB(year), stocks + list(REFERENCES), dates[-1])
    results = []
    for scenario, seed, overrides in [
        ("base", 42, {}),
        ("cost", 42, {}),
        ("delay", 42, {}),
        *(("friction", seed, {}) for seed in SEEDS),
        ("immediate", 42, {"transition_pct": 100}),
        ("slower", 42, {"transition_pct": 25}),
        ("no-vix", 42, {}),
    ]:
        if scenario in ("base", "cost", "delay", "friction"):
            for rule in (
                "market-brake",
                "buffered-momentum",
                "risk-momentum",
                "multi-horizon-trend",
            ):
                basket = list(REFERENCES[:-1]) if rule == "multi-horizon-trend" else stocks
                results.append(replay(w, dates, basket, rule, scenario, seed, {}))
        if scenario == "no-vix":
            w.series["^VIX"] = []
            w.dates["^VIX"] = []
        strategy = RegimeRotation()
        r = replay(
            w,
            dates,
            stocks,
            strategy.name,
            scenario,
            seed,
            {},
            # Preserve the original published comparison when app defaults change.
            overrides=dict(
                rebalance_days=5,
                top_n=5,
                rank_buffer=5,
                volatility_target_pct=15,
                transition_pct=50,
            )
            | overrides,
            strategy_override=strategy,
        )
        if not strategy.history or strategy.skipped:
            raise ValueError(f"Missing regime decisions in {year}")
        if scenario != "no-vix" and any(x["signals"]["vix"] is None for x in strategy.history):
            raise ValueError(f"Missing VIX in {year}")
        r["case"] = scenario
        results.append(r)
    return results + [
        r
        for r in saved["results"]
        if r["rule"] in ("buy-and-hold", "momentum", "inverse-volatility", "mean-reversion")
        and r["case"] in ("base", "cost", "delay", "friction")
    ]


def summarize(runs):
    paths = {}
    annual = []
    for year in runs:
        for r in year:
            k = r["rule"], r["case"], r["seed"]
            wealth = paths.setdefault(k, [])
            scale = (wealth[-1]["total_value"] if wealth else 100000) / 100000
            wealth.extend({"total_value": v * scale} for v in r["values"])
            annual.append(
                dict(
                    year=r["year"],
                    strategy=k[0],
                    case=k[1],
                    seed=k[2],
                    net_return=r["values"][-1] / 100000 - 1,
                    exposure=r["exposure"],
                    fills=r["trades"],
                    stale=r["stale"],
                )
            )
    summary = []
    for (strategy, case, seed), points in paths.items():
        metrics = performance_metrics(points, 100000, 0)
        summary.append(
            dict(
                strategy=strategy,
                case=case,
                seed=seed,
                growth=(points[-1]["total_value"] / 100000) ** (1 / len(runs)) - 1,
                drawdown=metrics["max_drawdown"],
                sharpe=metrics["sharpe"],
            )
        )
    OUT.mkdir(exist_ok=True)
    for name, rows in [("annual", annual), ("summary", summary)]:
        with (OUT / f"{name}.csv").open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    for rule in sorted({r["strategy"] for r in summary}):
        print(
            rule,
            median(
                r["growth"] for r in summary if r["strategy"] == rule and r["case"] == "friction"
            ),
        )


if __name__ == "__main__":
    with ProcessPoolExecutor(4) as pool:
        summarize(list(pool.map(year_run, range(2007, 2026))))
