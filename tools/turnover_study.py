"""Matched weekly decisions on five staggered calendars with independent ledgers."""

import csv
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path

import numpy as np

from algotrading.activity import rank_activity
from algotrading.backtest import (
    StrategyContext,
    _weighted_orders,
    retained_leaders,
    volatility_scale,
)
from algotrading.market_window import MarketWindow
from algotrading.short_ridge import forecast
from algotrading.short_signals import path_scores, threshold_leaders
from algotrading.simulation import SimulationBroker, adjusted_price
from tools.order_study import execute, ticket
from tools.robustness import SEEDS, RecentDB
from tools.short_study import BASKET, END, START

OUT = Path("docs/turnover")
# (score, holdings, incumbent hurdle in bps or extra ranks, rebalance band in %)
CASES = [
    ("ridge", 4, 0, 0),
    ("ridge", 4, 0, 2),
    ("ridge", 4, 50, 2),
    ("ridge", 4, 100, 2),
    ("ridge", 4, 200, 2),
    ("ridge", 10, 100, 2),
    *[
        (signal, n, 2 * n, 2)
        for signal in ("momentum", "efficient", "pullback", "quiet")
        for n in (4, 10)
    ],
]
CAPITAL = 100000


def signals(w, day, symbols):
    histories = {s: w.contiguous_bars(s, day, 279) for s in symbols}
    ridge, audit = forecast(histories, day, 252, 5)
    if not audit or audit["last_label"] >= str(day):
        raise ValueError("Incomplete or leaked fit")
    scores = dict(ridge=ridge, efficient={}, pullback={}, quiet={}, momentum={})
    for s, bars in histories.items():
        if len(bars) < 21:
            continue
        p = list(map(adjusted_price, bars[-21:]))
        scores["momentum"][s] = p[-1] / p[0] - 1
        scores["efficient"][s], scores["pullback"][s], scores["quiet"][s] = path_scores(p)
    return scores


def account(w, days, baskets, plans, case, seed, *, max_age=0, target=0, reserve=0, measure=False):
    signal, n, buffer, band = case
    p = dict(
        commission=2 if seed else 1, slippage_bps=25 if seed else 5, rebalance_tolerance_pct=band
    )
    p["cash_reserve_pct"] = reserve
    b = SimulationBroker(w, 0, signal, CAPITAL, p)
    q = []
    counters = defaultdict(int)
    values = [CAPITAL]
    stale = 0
    entered = {}
    durations = []
    invested = aged = 0.0
    for i, day in enumerate(days):
        w.frontier = day
        if q:
            if seed > 0:
                q = execute(q, b, i, day, seed, counters)
            else:
                b.execute(q, day)
                q = []
        value = b.value(signal, day)
        values.append(value.total_value)
        stale += any(
            w.get_bar_on_or_before(s, day).trading_date != day for s in value.holding_values
        )
        if measure or max_age:
            for s in list(entered):
                if s not in value.holding_values:
                    durations.append(i - entered.pop(s))
            for s, v in value.holding_values.items():
                age = i - entered.setdefault(s, i) + 1
                invested += v / value.total_value
                if age > 10:
                    aged += v / value.total_value
        if i not in plans:
            continue
        q = []
        scores = plans[i][signal]
        held = b.ledger.holdings
        if max_age:
            scores = {
                s: v for s, v in scores.items() if s not in entered or i - entered[s] + 1 < max_age
            }
        if signal == "ridge":
            leaders = threshold_leaders(scores, held, n, buffer)
        else:
            ranking = sorted(scores, key=lambda s: (-scores[s], s))
            leaders = retained_leaders(ranking, held, n, buffer)
        c = StrategyContext(w, b, signal, day, baskets[day.year], days[0], days[-1], p)
        scale = 1.0
        if target and leaders:
            returns = []
            for symbol in leaders:
                prices = [adjusted_price(b) for b in w.contiguous_bars(symbol, day, 21)]
                returns.append([b / a - 1 for a, b in zip(prices, prices[1:])])
            scale = volatility_scale(returns, target)
        orders = _weighted_orders(c, {s: scale / n for s in leaders})
        if seed > 0:
            for o in orders:
                bars = w.contiguous_bars(o.symbol, day, 20)
                if len(bars) == 20:
                    q.append(ticket(o, bars, i + 3, 0.02))
                else:
                    counters["blocked"] += 1
        else:
            q = orders
    wealth = np.array(values)
    years = days[-1].year - days[0].year + 1
    split = 2020 if days[0].year < 2020 <= days[-1].year else days[0].year + years // 2
    cut = next(i for i, d in enumerate(days) if d.year == split) if years > 1 else len(days) // 2
    first_years = split - days[0].year
    diagnostics = {}
    if measure:
        diagnostics.update(
            median_sessions=float(np.median(durations)) if durations else 0,
            after_ten=aged / invested if invested else 0,
            exposure=invested / len(days),
        )
    return dict(
        **diagnostics,
        signal=signal,
        n=n,
        buffer=buffer,
        band=band,
        seed=seed,
        growth=(wealth[-1] / CAPITAL) ** (1 / years) - 1,
        drawdown=min(wealth / np.maximum.accumulate(wealth)) - 1,
        early=(wealth[cut] / CAPITAL) ** (1 / first_years) - 1 if years > 1 else None,
        later=(wealth[-1] / wealth[cut]) ** (1 / (years - first_years)) - 1 if years > 1 else None,
        turnover=sum(t.shares * t.execution_price for t in b.trades) / wealth.mean() / years,
        fills=len(b.trades),
        stale=stale,
        blocked=counters["blocked"],
    )


def panel(market):
    db = RecentDB(2007)
    baskets = {
        y: (rank_activity(db, date(y, 1, 1), "liquid", 100)[0] if market == "stocks" else BASKET)
        for y in range(2007, 2026)
    }
    w = MarketWindow(db, sorted(set().union(*baskets.values(), {"SPY"})), END)
    days = w.trading_dates(START, END, ["SPY"])
    return w, days, baskets


def study(task):
    market, phase = task
    w, days, baskets = panel(market)
    plans = {}
    for i, day in enumerate(days[:-1]):
        w.frontier = day
        if not i or day.year != days[i - 1].year:
            first = i
        if (i - first) % 5 == phase:
            plans[i] = signals(w, day, baskets[day.year])
    print(market, phase, len(plans), flush=True)
    rows = [
        dict(market=market, phase=phase, **account(w, days, baskets, plans, case, seed))
        for case in CASES
        for seed in (0, -1, *SEEDS)
    ]
    with (OUT / f"{market}-{phase}.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(market, phase, "complete", flush=True)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(max_workers=4) as pool:
        list(pool.map(study, [(m, i) for i in [0, 2, 1, 3, 4] for m in ("stocks", "etfs")]))
