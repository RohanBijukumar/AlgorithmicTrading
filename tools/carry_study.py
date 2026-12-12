"""Carry accounts, outstanding orders and risk across annual basket changes."""

import csv
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import date

import numpy as np

from algotrading.activity import rank_activity
from algotrading.backtest import STRATEGIES, StrategyContext
from algotrading.simulation import SimulationBroker, adjusted_price
from algotrading.strategy_config import validate_parameters
from tools.concentration import POS
from tools.order_study import execute, ticket
from tools.rank_study import OUT, YEARS, write
from tools.robustness import SEEDS, MarketWindow, RecentDB

BATCH = ("equal", "default", "positive", "positive70", "risk", "brake", "spy")


def configure(policy, guarded):
    rule = "buffered-momentum"
    params = dict(POS)
    if policy == "risk":
        rule = "risk-momentum"
        params.pop("positive_only")
        params.update(volatility_target_pct=20, volatility_days=63)
    elif policy == "positive70":
        params["cash_reserve_pct"] = 30
    elif policy in ("default", "equal", "spy"):
        rule = "momentum" if policy == "default" else "equal-weight"
        params = {}
    if guarded:
        params.update(commission=2, slippage_bps=25)
    return type(STRATEGIES[rule])(), validate_parameters(rule, params)


def carry(window, calendar, baskets, policy, capital, guarded, seed, excluded=()):
    strategy, params = configure(policy, guarded)
    broker = SimulationBroker(window, 0, policy, capital, params)
    queue = []
    counter = defaultdict(int)
    wealth = [capital]
    exposure = []
    stale = 0
    early_end = None
    for i, day in enumerate(calendar):
        window.frontier = day
        if guarded:
            queue = execute(queue, broker, i, day, seed, counter)
        else:
            broker.execute(queue, day)
            queue = []
        value = broker.value(policy, day)
        wealth.append(value.total_value)
        exposure.append(value.market_value / value.total_value)
        stale += int(
            any(
                window.get_bar_on_or_before(s, day).trading_date != day
                for s in value.holding_values
            )
        )
        if day.year == 2019:
            early_end = value.total_value
        if i == len(calendar) - 1:
            break
        # New signal schedule each January. Existing positions must be sold via orders.
        if i == 0 or day.year != calendar[i - 1].year:
            first = i
            active = (
                ["SPY"] if policy == "spy" else [s for s in baskets[day.year] if s not in excluded]
            )
        if (i - first) % params["rebalance_days"]:
            continue
        if queue:
            counter["superseded"] += len(queue)
            queue = []
        if policy == "brake":
            spy = window.contiguous_bars("SPY", day)
            if len(spy) < 200:
                raise ValueError("SPY warm-up")
            params["cash_reserve_pct"] = (
                50 if adjusted_price(spy[-1]) < sum(map(adjusted_price, spy[-200:])) / 200 else 0
            )
        c = StrategyContext(
            window,
            broker,
            policy,
            day,
            active,
            calendar[first],
            calendar[-1],
            params,
            fixed_basket=True,
        )
        orders = strategy.generate_orders(c)
        if guarded:
            for o in orders:
                bars = window.contiguous_bars(o.symbol, day)
                if len(bars) < 20:
                    counter["blocked"] += 1
                    continue
                queue.append(ticket(o, bars, min(i + 3, len(calendar) - 1), 0.02))
        else:
            queue = orders
    wealth[-1] -= sum(
        min(v, params["commission"] + v * params["slippage_bps"] / 10000)
        for v in value.holding_values.values()
    )
    returns = np.diff(wealth) / wealth[:-1]
    return dict(
        policy=policy,
        capital=capital,
        excluded=len(excluded),
        guarded=guarded,
        seed=seed,
        growth=(wealth[-1] / capital) ** (1 / 19) - 1,
        later=(wealth[-1] / early_end) ** (1 / 6) - 1,
        drawdown=min(wealth / np.maximum.accumulate(wealth)) - 1,
        exposure=np.mean(exposure),
        sharpe=returns.mean() / returns.std(ddof=1) * np.sqrt(252),
        trades=len(broker.trades),
        stale=stale,
        blocked=counter["blocked"],
        expired=counter["expired"],
        superseded=counter["superseded"],
    )


def batch(group):
    db = RecentDB(2007)
    baskets = {y: rank_activity(db, date(y, 1, 1), "liquid", 100)[0] for y in YEARS}
    symbols = sorted(set().union(*baskets.values(), {"SPY"}))
    w = MarketWindow(db, symbols, date(2025, 12, 31))
    dates = w.trading_dates(date(2007, 1, 1), date(2025, 12, 31), ["SPY"])
    with (OUT / "exclusions.csv").open() as f:
        order = [r["omitted"] for r in sorted(csv.DictReader(f), key=lambda r: float(r["change"]))]
    rows = []
    for policy in group:
        for capital in (10000, 100000, 1000000):
            rows.append(carry(w, dates, baskets, policy, capital, False, 42))
            for seed in SEEDS:
                rows.append(carry(w, dates, baskets, policy, capital, True, seed))
        if policy != "spy":
            for k in (5, 10):
                rows.append(carry(w, dates, baskets, policy, 100000, False, 42, order[:k]))
        print(policy, flush=True)
    return rows


if __name__ == "__main__":
    with ProcessPoolExecutor(max_workers=2) as pool:
        write("carry.csv", [r for rows in pool.map(batch, [BATCH[::2], BATCH[1::2]]) for r in rows])
