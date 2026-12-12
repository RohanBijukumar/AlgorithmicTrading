"""Research-only cross-sectional rank networks. No production registry writes."""

import csv
import itertools
import json
from datetime import date
from pathlib import Path

import numpy as np

from algotrading.activity import rank_activity
from algotrading.nn_models import neural_features
from algotrading.simulation import adjusted_price
from tools.robustness import ROOT, SEEDS, MarketWindow, RecentDB

CACHE = ROOT / "round2"
OUT = Path("docs/round2")
PROFILES = {"light": (0.1, 0.01, 0.01), "strong": (0.35, 0.1, 0.005)}
GRID = list(itertools.product((5, 10), (8, 24), PROFILES))
YEARS = range(2007, 2026)


def write(name, records):
    with (OUT / name).open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=records[0], lineterminator="\n")
        w.writeheader()
        w.writerows(records)


def universe(year):
    db = RecentDB(year)
    start, end = date(year, 1, 1), date(year, 12, 31)
    count = 100
    if year < 2001:
        count = min(100, rank_activity(db, start, "liquid", 1)[1]["eligible"])
    stocks = rank_activity(db, start, "liquid", count)[0]
    window = MarketWindow(db, stocks + ["SPY"], end)
    days = window.trading_dates(start, end, ["SPY"])
    return window, days, stocks


def ranks(values):
    # Average rank on ties, centered and scaled to [-1,1].
    values = np.asarray(values)
    ordered = np.sort(values)
    return (
        np.searchsorted(ordered, values)
        + np.searchsorted(ordered, values, side="right")
        - len(values)
    ) / max(1, len(values) - 1)


def panel(year, horizon=21):
    w, days, stocks = universe(year)
    blocks = []
    for i in range(0, len(days), 21):
        w.frontier = days[i]
        eligible = []
        for s in stocks:
            bars = w.contiguous_bars(s, days[i])
            if len(bars) < 64:
                continue
            features = neural_features(bars)
            if features is None:
                continue
            for n in (126, 252):
                features.append(
                    adjusted_price(bars[-1]) / adjusted_price(bars[-1 - n]) - 1
                    if len(bars) > n
                    else 0
                )
            eligible.append((s, features))
        if len(eligible) < 10:
            raise ValueError(f"thin feature set at {days[i]}")
        symbols, x = zip(*eligible)
        x = np.array(x)
        x = np.clip((x - x.mean(0)) / x.std(0).clip(0.00001), -4, 4)
        # Labels never alter membership or feature scaling at the signal date.
        y = np.full(len(symbols), np.nan)
        if i + 1 + horizon < len(days):
            w.frontier = days[i + 1 + horizon]
            for j, s in enumerate(symbols):
                bars = w.get_bars(s, days[i + 1], days[i + 1 + horizon])
                if len(bars) == 1 + horizon:
                    a, b = bars[0], bars[-1]
                    y[j] = (b.open * adjusted_price(b) / b.close) / (
                        a.open * adjusted_price(a) / a.close
                    ) - 1
            valid = np.isfinite(y)
            y[valid] = ranks(y[valid])
        blocks.append((str(days[i]), symbols, x, y))
    return blocks


def arrays(blocks, seed=None):
    xs, ys = [], []
    for day, _, x, y in blocks:
        mask = np.isfinite(y)
        if mask.sum() < 10:
            continue
        ys.append(
            y[mask]
            if seed is None
            else np.random.default_rng([seed, int(day.replace("-", ""))]).permutation(y[mask])
        )
        xs.append(x[mask])
    return np.vstack(xs), np.concatenate(ys)


def fit(train, valid, width, profile, seed):
    import torch

    torch.manual_seed(seed)
    drop, decay, lr = PROFILES[profile]
    model = torch.nn.Sequential(
        torch.nn.Linear(9, width),
        torch.nn.Tanh(),
        torch.nn.Dropout(drop),
        torch.nn.Linear(width, 1),
    )
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=decay)
    best = float("inf")
    for epoch in range(40):
        model.train()
        opt.zero_grad()
        loss = ((model(train[0]).flatten() - train[1]) ** 2).mean()
        loss.backward()
        opt.step()
        model.eval()
        with torch.no_grad():
            score = float(((model(valid[0]).flatten() - valid[1]) ** 2).mean())
        if score < best - 1e-6:
            best = score
            chosen = epoch
            state = [v.detach().numpy().copy() for v in model.parameters()]
        elif epoch - chosen >= 6:
            break
    return state, chosen + 1, best


def predict(state, x):
    w, b, v, c = state
    return (np.tanh(x @ w.T + b) @ v.T + c).ravel()


def train():
    import torch

    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    CACHE.mkdir(exist_ok=True, parents=True)
    panels = {y: panel(y) for y in range(1996, 2026)}
    for year in YEARS:

        def tensors(blocks, seed=None):
            return tuple(torch.as_tensor(a, dtype=torch.float32) for a in arrays(blocks, seed))

        valid = tensors(panels[year - 1])
        trained = {}
        info = []
        for history in (5, 10):
            blocks = [b for yr in range(year - history - 1, year - 1) for b in panels[yr]]
            actual = tensors(blocks)
            for seed in SEEDS:
                shuffled = tensors(blocks, seed)
                for width, profile in itertools.product((8, 24), PROFILES):
                    for label, source in (("fit", actual), ("null", shuffled)):
                        state, epoch, error = fit(source, valid, width, profile, seed)
                        key = f"{history}-{width}-{profile}-{seed}-{label}"
                        for j, param in enumerate(state):
                            trained[key + "-" + str(j)] = param
                        info.append(
                            dict(year=year, key=key, epoch=epoch, val_loss=error, n=len(source[1]))
                        )
        np.savez(CACHE / f"weights-{year}.npz", **trained)
        (CACHE / f"train-{year}.json").write_text(json.dumps(info))
        print(year, len(info), "fits", flush=True)


if __name__ == "__main__":
    train()
