"""Contrast long-horizon ranks with regularized linear controls under identical cadence."""

import json
from collections import defaultdict

import numpy as np

from tools.rank_replay import RankPortfolio
from tools.rank_study import (
    CACHE,
    SEEDS,
    YEARS,
    arrays,
    fit,
    panel,
    predict,
    ranks,
    universe,
    write,
)
from tools.robustness import replay
from tools.robustness_report import stats


def forecasts(train, valid, x, year, horizon):
    import torch

    vx, vy = [torch.tensor(a, dtype=torch.float32) for a in arrays(valid)]
    stack = {}
    for kind in ("fit", "null"):
        by_model = defaultdict(list)
        for seed in SEEDS:
            tx, ty = arrays(train, None if kind == "fit" else seed)
            # Penalty relative to observation count is fixed across train sizes.
            beta = np.linalg.solve(tx.T @ tx + 0.1 * len(tx) * np.eye(tx.shape[1]), tx.T @ ty)
            by_model["ridge"].append(x @ beta)
            for width, profile in ((8, "strong"), (24, "light")):
                state, epoch, loss = fit(
                    tuple(torch.tensor(a, dtype=torch.float32) for a in (tx, ty)),
                    (vx, vy),
                    width,
                    profile,
                    seed,
                )
                k = f"nn{width}"
                by_model[k].append(predict(state, x))
                for j, param in enumerate(state):
                    stack[f"{k}-{kind}-{seed}-{j}"] = param
        for k, v in by_model.items():
            yield f"{k}-{kind}", np.mean(v, axis=0)
    np.savez(CACHE / f"long-{horizon}-{year}.npz", **stack)


def annual(horizon):
    import torch

    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    panels = {y: panel(y, horizon) for y in range(2001, 2026)}
    results = []
    for year in YEARS:
        args = universe(year)
        blocks = [b for y in range(year - 6, year - 1) for b in panels[y]]
        test = panels[year][:: horizon // 21]
        x = np.vstack([b[2] for b in test])
        for model, z in forecasts(blocks, panels[year - 1], x, year, horizon):
            selects = {}
            ic = []
            offset = 0
            for day, stocks, _, y in test:
                scores = z[offset : offset + len(stocks)]
                offset += len(stocks)
                selects[day] = [s for _, s in sorted(zip(scores, stocks), reverse=True)[:10]]
                valid = np.isfinite(y)
                if valid.sum() > 1:
                    ic.append(float(np.corrcoef(ranks(scores[valid]), y[valid])[0, 1]))
            for case in ("base", "cost"):
                r = replay(
                    *args, "momentum", case, 42, {}, strategy_override=RankPortfolio(selects)
                )
                results.append(dict(model=model, ic=ic, **r))
        for case in ("base", "cost"):
            r = replay(*args, "momentum", case, 42, {}, overrides={"rebalance_days": horizon})
            results.append(dict(model="momentum", ic=[], **r))
        print(horizon, year, flush=True)
    (CACHE / f"long-{horizon}.json").write_text(json.dumps(results, allow_nan=False))


def report():
    rows = []
    for horizon in (21, 63, 126):
        groups = defaultdict(list)
        for r in json.loads((CACHE / f"long-{horizon}.json").read_text()):
            groups[r["model"], r["case"]].append(r)
        for (model, case), runs in groups.items():
            for years, group in (("full", runs), ("audit", runs[13:])):
                all_ic = [x for r in group for x in r["ic"]]
                rows.append(
                    dict(
                        horizon=horizon,
                        model=model,
                        case=case,
                        period=years,
                        correlations=len(all_ic),
                        mean_rank_ic=np.mean(all_ic) if all_ic else "",
                        **stats(group, len(group)),
                    )
                )
    write("horizons.csv", rows)


if __name__ == "__main__":
    from concurrent.futures import ProcessPoolExecutor

    with ProcessPoolExecutor(max_workers=3) as pool:
        list(pool.map(annual, (21, 63, 126)))
    report()
