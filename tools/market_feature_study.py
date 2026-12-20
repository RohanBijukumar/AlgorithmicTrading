"""Compare market interactions with identical rolling fits and execution paths."""

import csv
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from algotrading.short_ridge import features, opening
from tools.turnover_study import SEEDS, account, panel
from tools.yahoo_features import load

OUT = Path("docs/market-features")
GROUPS = {
    "original": (),
    "funds": (0, 1, 2, 3, 4),
    "vol_rates": (5, 6, 7),
    "combined": tuple(range(8)),
}


def training_panel(histories, day):
    bars = {
        s: b[-279:] for s, b in histories.items() if len(b) >= 279 and b[-1].trading_date == day
    }
    if len(bars) < 2:
        raise ValueError("Insufficient eligible stocks")
    dates = [b.trading_date for b in next(iter(bars.values()))]
    if any(a >= b for a, b in zip(dates, dates[1:])) or any(
        [bar.trading_date for bar in h] != dates for h in bars.values()
    ):
        raise ValueError("Unaligned histories")
    # Same 252-session training span, five-session horizon and embargo as short-ridge.
    indices = list(range(271, 19, -5))
    y = np.array(
        [[opening(b[i + 6]) / opening(b[i + 1]) - 1 for b in bars.values()] for i in indices]
    )
    y = (y - y.mean(axis=1, keepdims=True)).ravel()
    x = np.array([[features(b, i) for b in bars.values()] for i in [*indices, 278]])
    return bars, [dates[i] for i in [*indices, 278]], x, y


def predictions(histories, day, external):
    bars, days, x, y = training_panel(histories, day)
    market = np.array([external[d] for d in days])
    # Market-wide levels alone add the same score to every stock. Interact lagged
    # observations with each stock's momentum and intraday range instead.
    interactions = market[:, None, :] * x[:, :, [1, 1, 1, 1, 1, 4, 4, 4]]
    return score_groups(bars, x, y, interactions, GROUPS)


def score_groups(bars, x, y, interactions, groups):
    out = {}
    for name, cols in groups.items():
        design = np.concatenate((x, interactions[:, :, list(cols)]), axis=2)
        train = design[:-1].reshape(len(y), -1)
        z = (train - train.mean(axis=0)) / np.maximum(1e-8, train.std(axis=0))
        coef = np.linalg.solve(z.T @ z + len(y) * np.eye(z.shape[1]), z.T @ y)
        scores = design[-1] @ (coef / np.maximum(1e-8, train.std(axis=0)))
        out[name] = {"ridge": dict(zip(bars, map(float, scores), strict=True))}
    return out


def run(phase):
    external = load()
    w, days, baskets = panel("stocks")
    plans = {g: {} for g in GROUPS}
    for i, day in enumerate(days[:-1]):
        w.frontier = day
        if not i or day.year != days[i - 1].year:
            first = i
        if (i - first) % 5 != phase:
            continue
        histories = {s: w.contiguous_bars(s, day, 279) for s in baskets[day.year]}
        for g, forecast in predictions(histories, day, external).items():
            plans[g][i] = forecast
    print("fitted", phase, flush=True)
    return [
        dict(
            phase=phase,
            features=g,
            exit_age=age,
            **account(
                w, days, baskets, plans[g], ("ridge", 4, 50, 2), seed, max_age=age, measure=True
            ),
        )
        for g in GROUPS
        for age in (0, 10)
        for seed in (0, -1, *SEEDS)
    ]


if __name__ == "__main__":
    load()  # Download once before starting workers on a fresh checkout.
    with ProcessPoolExecutor(max_workers=3) as pool:
        rows = [row for batch in pool.map(run, range(5)) for row in batch]
    with (OUT / "results.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
