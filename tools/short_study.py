"""Continuous short-horizon accounts with matched execution scenarios."""

import csv
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path

import numpy as np

from algotrading.backtest import STRATEGIES, StrategyContext, _weighted_orders
from algotrading.db import Database
from algotrading.market_window import MarketWindow
from algotrading.short_ridge import forecast
from algotrading.simulation import SimulationBroker
from algotrading.strategy_config import CATALOG, validate_parameters
from tools.order_study import execute, ticket
from tools.robustness import SEEDS, SNAPSHOT

BASKET = CATALOG["short-ridge"][2]["symbols"].split()
START, END = date(2007, 1, 1), date(2025, 12, 31)
OUT = Path("docs/short/accounts.csv")


def cases():
    yield "equal-weight", 21, 0
    yield "buy-and-hold", 0, 0
    for h in [1, 3, 5, 10]:
        for lookback in [63, 126, 252]:
            yield "short-ridge", h, lookback
        for rule in [
            "mean-reversion",
            "momentum",
            "risk-momentum",
            "buffered-momentum",
            "market-brake",
        ]:
            yield rule, h, 5 if rule == "mean-reversion" else 20


def replay(case, panel=None, costs_only=False):
    rule, h, lookback = case
    symbols = ["SPY"] if rule == "buy-and-hold" else BASKET
    if panel:
        w, days, baskets = panel
    else:
        w = MarketWindow(Database(SNAPSHOT), symbols, END)
        days = w.trading_dates(START, END, symbols=symbols)
        if any(w.trading_dates(START, END, symbols=[s]) != days for s in symbols):
            raise ValueError("Incomplete ETF observation panel")
    kwargs = {"rebalance_days": h} if h else {}
    if lookback:
        kwargs.update(top_n=4, lookback_days=lookback)
    if rule in ("risk-momentum", "buffered-momentum", "market-brake"):
        kwargs.update(skip_days=1, rank_buffer=2)
    if rule == "risk-momentum":
        kwargs.update(volatility_days=20, volatility_target_pct=15)
    if rule == "buffered-momentum":
        kwargs.update(positive_only=1, cash_reserve_pct=30)
    if rule == "market-brake":
        kwargs.update(market_window=50)
    accounts = []
    for seed in (0,) if costs_only else (0, *SEEDS):
        params = validate_parameters(rule, kwargs)
        if seed or costs_only:
            params.update(commission=2, slippage_bps=25)
        accounts.append(
            (
                seed,
                params,
                SimulationBroker(w, 0, rule, 100000, params),
                type(STRATEGIES[rule])(),
                [],
                [100000],
                defaultdict(int),
            )
        )
    first = 0
    for i, day in enumerate(days):
        w.frontier = day
        if panel and (not i or day.year != days[i - 1].year):
            symbols = baskets[day.year]
            first = i
        decide = (i - first) % max(1, h) == 0 and i + 1 < len(days) and (h or not i)
        if decide and rule == "short-ridge":
            scores, audit = forecast(
                {s: w.contiguous_bars(s, day) for s in symbols}, day, lookback, h
            )
            if not audit or audit["last_label"] >= str(day):
                raise ValueError("No eligible training sample")
            leaders = sorted(scores, key=lambda s: (-scores[s], s))[:4]
        for seed, params, b, model, q, wealth, counters in accounts:
            if seed:
                q[:] = execute(q, b, i, day, seed, counters)
            else:
                b.execute(q, day)
                q.clear()
            wealth.append(b.value(rule, day).total_value)
            if not decide:
                continue
            q.clear()
            c = StrategyContext(w, b, rule, day, symbols, days[first], END, params)
            orders = (
                _weighted_orders(c, {s: 0.25 for s in leaders})
                if rule == "short-ridge"
                else model.generate_orders(c)
            )
            if seed:
                q.extend(
                    ticket(o, bars, i + min(3, h or 3), 0.02)
                    for o in orders
                    if len(bars := w.contiguous_bars(o.symbol, day, 20)) == 20
                )
            else:
                q.extend(orders)
    results = []
    cut = next(i for i, d in enumerate(days) if d.year >= 2020)
    for seed, _, b, _, _, values, _ in accounts:
        wealth = np.array(values)
        results.append(
            dict(
                rule=rule,
                interval=h,
                lookback=lookback,
                seed=seed,
                cagr=(wealth[-1] / wealth[0]) ** (1 / 19) - 1,
                drawdown=min(wealth / np.maximum.accumulate(wealth)) - 1,
                early=(wealth[cut] / wealth[0]) ** (1 / 13) - 1,
                later=(wealth[-1] / wealth[cut]) ** (1 / 6) - 1,
                fills=len(b.trades),
                turnover=sum(t.execution_price * t.shares for t in b.trades) / wealth.mean() / 19,
            )
        )
    return results


if __name__ == "__main__":
    with ProcessPoolExecutor(max_workers=5) as pool:
        blocks = list(pool.map(replay, cases()))
    with OUT.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=blocks[0][0], lineterminator="\n")
        writer.writeheader()
        for block in blocks:
            writer.writerows(block)
