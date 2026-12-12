"""Explore exposure-brake sensitivity without using benchmark returns from the future."""

from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from itertools import product

from algotrading.backtest import BufferedMomentum
from algotrading.simulation import adjusted_price
from tools.concentration import POS
from tools.rank_study import universe, write
from tools.robustness import SEEDS, replay
from tools.robustness_report import stats


class Brake:
    def __init__(self, length, cash, period=10):
        self.length = length
        self.cash = cash
        self.period = period
        self.step = -1
        self.rule = BufferedMomentum()

    def generate_orders(self, c):
        self.step += 1
        if self.step % self.period:
            return []
        bars = c.db.contiguous_bars("SPY", c.current_date)
        if len(bars) < self.length:
            raise ValueError("insufficient SPY data")
        weak = (
            adjusted_price(bars[-1]) < sum(map(adjusted_price, bars[-self.length :])) / self.length
        )
        p = {**c.parameters, "cash_reserve_pct": self.cash if weak else 0}
        c.portfolio.parameters = p
        return self.rule.generate_orders(replace(c, parameters=p))


def evaluate(year):
    args = universe(year)
    rows = []
    for length, cash, n in product((100, 150, 200, 250), (25, 50, 75), (5, 10, 20)):
        for case in ("base", "cost"):
            rows.append(
                (
                    length,
                    cash,
                    n,
                    case,
                    42,
                    replay(
                        *args,
                        "buffered-momentum",
                        case,
                        42,
                        {},
                        overrides={**POS, "top_n": n},
                        strategy_override=Brake(length, cash),
                    ),
                )
            )
    for n in (5, 10, 20):
        for case in ("base", "cost"):
            rows.append(
                (
                    0,
                    0,
                    n,
                    case,
                    42,
                    replay(*args, "buffered-momentum", case, 42, {}, overrides={**POS, "top_n": n}),
                )
            )
        for seed in SEEDS:
            for length, cash in ((0, 0), (200, 50)):
                r = replay(
                    *args,
                    "buffered-momentum",
                    "friction",
                    seed,
                    {},
                    overrides={**POS, "top_n": n},
                    strategy_override=Brake(length, cash) if length else None,
                )
                rows.append((length, cash, n, "friction", seed, r))
    return rows


if __name__ == "__main__":
    groups = defaultdict(list)
    with ProcessPoolExecutor(max_workers=4) as pool:
        for batch in pool.map(evaluate, range(2001, 2026)):
            for *key, r in batch:
                groups[tuple(key)].append(r)
    results = []
    for (length, cash, n, case, seed), runs in groups.items():
        for label, slice_ in (
            ("earlier", runs[:6]),
            ("primary", runs[6:]),
            ("later", runs[-6:]),
            ("all", runs),
        ):
            results.append(
                dict(
                    length=length,
                    cash=cash,
                    positions=n,
                    case=case,
                    seed=seed,
                    period=label,
                    **stats(slice_, len(slice_)),
                )
            )
    write("brake.csv", results)
