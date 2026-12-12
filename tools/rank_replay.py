"""Run frozen rank models as next-open portfolios, including matched null fits."""

import itertools
import json
from collections import defaultdict

import numpy as np

from algotrading.backtest import _rebalance_to_symbols
from tools.grid_study import pool_run
from tools.rank_study import CACHE, GRID, SEEDS, YEARS, panel, predict, ranks, universe, write
from tools.robustness import replay
from tools.robustness_report import stats


class RankPortfolio:
    def __init__(self, picks):
        self.picks = picks

    def generate_orders(self, context):
        names = self.picks.get(str(context.current_date))
        return [] if names is None else _rebalance_to_symbols(context, names)


def evaluate(year):
    data = panel(year)
    args = universe(year)
    with np.load(CACHE / f"weights-{year}.npz") as archive:
        weights = dict(archive)
    outputs = {}
    x = np.vstack([block[2] for block in data])
    for key in itertools.product(GRID, SEEDS, ("fit", "null")):
        config, seed, label = key
        name = "-".join(map(str, (*config, seed, label)))
        outputs[name] = predict([weights[name + f"-{i}"] for i in range(4)], x)
    for label in ("fit", "null"):
        for config in GRID:
            prefix = "-".join(map(str, config))
            outputs[f"{prefix}-all-{label}"] = np.mean(
                [outputs[f"{prefix}-{s}-{label}"] for s in SEEDS], 0
            )
        outputs[f"pooled-all-{label}"] = np.mean(
            [v for k, v in outputs.items() if k.endswith("all-" + label)], 0
        )
    results = []
    for model, scores in outputs.items():
        picks = {}
        offset = 0
        ic = []
        for day, stocks, features, y in data:
            z = scores[offset : offset + len(stocks)]
            offset += len(stocks)
            picks[day] = [s for _, s in sorted(zip(z, stocks), reverse=True)[:10]]
            good = np.isfinite(y)
            if good.sum() > 1:
                ic.append(float(np.corrcoef(ranks(z[good]), y[good])[0, 1]))
        cases = [("base", 42)]
        if "-all-" in model:
            cases.extend([("cost", 42), ("delay", 42)])
            if model.startswith("pooled"):
                cases.extend(("friction", s) for s in SEEDS)
        for case, seed in cases:
            r = replay(*args, "momentum", case, seed, {}, strategy_override=RankPortfolio(picks))
            results.append(dict(model=model, ic=np.mean(ic), **r))
    (CACHE / f"neural-{year}.json").write_text(json.dumps(results, allow_nan=False))
    print(year, len(results), flush=True)


def summarize():
    by_model = defaultdict(list)
    epochs = []
    for year in YEARS:
        epochs.extend(json.loads((CACHE / f"train-{year}.json").read_text()))
        for r in json.loads((CACHE / f"neural-{year}.json").read_text()):
            by_model[r["model"], r["case"], r["seed"]].append(r)
    records = []
    for (model, case, seed), runs in by_model.items():
        for period, rows in (
            ("full", runs),
            ("initial", runs[:8]),
            ("validation", runs[8:13]),
            ("audit", runs[13:]),
        ):
            records.append(
                dict(
                    model=model,
                    execution=case,
                    fill_seed=seed,
                    period=period,
                    mean_rank_ic=np.mean([r["ic"] for r in rows]),
                    **stats(rows, len(rows)),
                )
            )
    write("networks.csv", records)
    write("training.csv", epochs)


if __name__ == "__main__":
    pool_run(evaluate, YEARS)
    summarize()
