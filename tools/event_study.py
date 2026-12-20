"""Fresh positions on every five-session decision. Retrying fills may extend exposure."""

import csv
import random
from concurrent.futures import ProcessPoolExecutor
from statistics import pstdev

from tools.turnover_study import OUT, SEEDS, account, adjusted_price, panel

RULES = ("volatile", "shock", "dip", "breakout", "rebound", "panic", "random")


def triggers(prices, market_fall):
    prior = prices[:-1]
    change = prices[-1] / prices[-2] - 1
    vol = pstdev(b / a - 1 for a, b in zip(prior, prior[1:]))
    z = change / max(0.005, vol)
    scores = {"volatile": vol}
    if z >= 2:
        scores["shock"] = z
    if z <= -2 and prior[-1] > prior[0]:
        scores["dip"] = -z
    if prices[-1] > max(prior):
        scores["breakout"] = prices[-1] / max(prior) - 1
    if prices[-1] < min(prior):
        scores["rebound"] = 1 - prices[-1] / min(prior)
    if market_fall and z <= -1:
        scores["panic"] = -z
    return scores


def batch(phase):
    w, days, baskets = panel("stocks")
    plans = {}
    for i, day in enumerate(days[:-1]):
        w.frontier = day
        if not i or day.year != days[i - 1].year:
            first = i
        if (i - first) % 5 != phase:
            continue
        scores = {k: {} for k in RULES}
        spy = w.contiguous_bars("SPY", day, 6)
        falling = adjusted_price(spy[-1]) / adjusted_price(spy[0]) <= 0.97
        for s in baskets[day.year]:
            bars = w.contiguous_bars(s, day, 22)
            if len(bars) == 22:
                for key, v in triggers(list(map(adjusted_price, bars)), falling).items():
                    scores[key][s] = v
        plans[i] = scores
    rows = []
    for seed in (0, -1, *SEEDS):
        rng = random.Random(seed if seed > 0 else 42)
        for scores in plans.values():
            scores["random"] = {s: rng.random() for s in scores["volatile"]}
        for rule in RULES:
            rows.append(
                dict(
                    phase=phase,
                    **account(
                        w, days, baskets, plans, (rule, 4, 0, 0), seed, max_age=1, measure=True
                    ),
                )
            )
    return rows


if __name__ == "__main__":
    with ProcessPoolExecutor(max_workers=3) as pool:
        rows = [r for block in pool.map(batch, range(5)) for r in block]
    with (OUT / "events.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
