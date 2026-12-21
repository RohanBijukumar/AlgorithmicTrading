"""Repeatable, offline strategy study. Run from project root with python -m tools.robustness."""

import json
import random
import sqlite3
from argparse import ArgumentParser
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from datetime import date
from pathlib import Path

from algotrading.activity import rank_activity
from algotrading.backtest import STRATEGIES, StrategyContext, _weighted_orders
from algotrading.db import Database
from algotrading.market_window import MarketWindow
from algotrading.simulation import SimulationBroker, adjusted_price
from algotrading.strategy_config import CATALOG, validate_parameters
from algotrading.training import _fit, build_samples, split_samples
from algotrading.walk_forward import load_registry

ROOT = Path("data/research")
SNAPSHOT = ROOT / "snapshot.db"
SEEDS = (7, 19, 42, 71, 113)
YEARS = range(2007, 2027)


def freeze(source):
    ROOT.mkdir(parents=True, exist_ok=True)
    if SNAPSHOT.exists():
        raise FileExistsError("Use a fresh research directory to avoid mixing runs")
    with (
        sqlite3.connect(f"file:{source}?mode=ro", uri=True) as db,
        sqlite3.connect(SNAPSHOT) as dest,
    ):
        db.backup(dest)


def train():
    import torch

    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    samples = build_samples(Database(SNAPSHOT), date(2000, 1, 1), date(2025, 12, 31))
    for year in YEARS:
        train_rows, valid, _ = split_samples(samples, year, 5)
        assert max(s["label_end"] for s in train_rows) < date(year - 1, 1, 1)
        assert max(s["label_end"] for s in valid) < date(year, 1, 1)
        fitted = {str(seed): _fit(train_rows, valid, seed, 40) for seed in SEEDS}
        targets = [s["target"] for s in train_rows]
        random.Random(42).shuffle(targets)
        shuffled = [dict(s, target=t) for s, t in zip(train_rows, targets)]
        fitted["shuffled"] = _fit(shuffled, valid, 42, 40)
        (ROOT / f"fit-{year}.json").write_text(json.dumps(fitted))
        print(year, len(train_rows), len(valid), flush=True)


CAPITAL = 100000
ETF_RULES = ("dual-momentum", "time-series-momentum", "inverse-volatility")
NEURAL = ("nn-pattern", "nn-risk-adjusted", "nn-sector-rotation")
SINGLE = ("buy-and-hold", "moving-average", "monthly-trend")


class MonthlyTrend:
    def __init__(self, period=200):
        self.period = period

    def generate_orders(self, context):
        calendar = context.db.trading_dates(context.start, context.current_date, ["SPY"])
        if len(calendar) > 1 and calendar[-2].month == calendar[-1].month:
            return []
        bars = context.db.contiguous_bars("SPY", context.current_date)[-self.period :]
        invest = (
            len(bars) == self.period
            and adjusted_price(bars[-1]) > sum(map(adjusted_price, bars)) / self.period
        )
        return _weighted_orders(context, {"SPY": 1} if invest else {})


class RecentDB(Database):
    """The longest catalog signal needs 253 sessions. Avoid materializing decades."""

    def __init__(self, year):
        super().__init__(SNAPSHOT)
        self.lower = date(year - 2, 1, 1)

    def get_bars(self, symbol, start, end, **kwargs):
        return super().get_bars(symbol, max(self.lower, start), end, **kwargs)


def scenarios(rule):
    yield "base", 42
    yield "cost", 42
    yield "delay", 42
    for seed in SEEDS:
        yield "friction", seed
    if rule == "hybrid":
        for seed in SEEDS:
            if seed != 42:
                yield "initial", seed
    if rule in NEURAL:
        for seed in (*SEEDS, "shuffled"):
            yield "refit", seed


def degrade(orders, day, seed):
    # Key each draw to the order, so the same exposure gets the same shock across rules.
    fills = []
    missed = partial = 0
    for o in orders:
        draw = random.Random(f"{seed}/{day}/{o.symbol}/{o.side}").random()
        if draw < 0.05:
            missed += 1
        elif draw < 0.15 and o.shares >= 2:
            fills.append(replace(o, shares=o.shares // 2))
            partial += 1
        else:
            fills.append(o)
    return fills, missed, partial


def replay(
    window,
    dates,
    stocks,
    rule,
    case,
    seed,
    models,
    period=None,
    overrides=None,
    strategy_override=None,
):
    expensive = case in ("cost", "friction")
    lag = 2 if case in ("delay", "friction") else 1
    actual = (
        "buy-and-hold"
        if rule == "stock-hold"
        else "equal-weight"
        if rule.startswith("equal:")
        else rule
    )
    strategy = strategy_override or (
        MonthlyTrend(period or 200) if actual == "monthly-trend" else type(STRATEGIES[actual])()
    )
    params = validate_parameters(
        "buy-and-hold" if actual == "monthly-trend" else actual,
        {
            "seed": seed if case == "initial" else 42,
            "commission": 2 if expensive else 1,
            "slippage_bps": 25 if expensive else 5,
        },
    )
    if period and rule != "monthly-trend":
        key = "long_window" if rule == "moving-average" else "lookback_days"
        params = validate_parameters(rule, {**params, key: period})
    if overrides:
        params = validate_parameters(rule, {**params, **overrides})
    broker = SimulationBroker(window, 0, rule, CAPITAL, params)
    window.neural_registry = load_registry()
    if case == "refit":
        window.neural_registry = {
            "folds": [{"test_year": dates[0].year, "members": [models[str(seed)]]}]
        }
    pending = {}
    values = []
    missed = partial = attempts = stale = 0
    exposure = 0
    mid_loss = 0
    for i, day in enumerate(dates):
        window.frontier = day
        orders = pending.pop(i, [])
        attempts += len(orders)
        if case == "friction":
            orders, m, p = degrade(orders, day, seed)
            missed += m
            partial += p
        for s in list(broker.ledger.holdings):
            event = window.listings.get(s)
            if event and event[1] == day:
                broker.settle_exit(s, day, event[2])
        broker.execute(orders, day)
        val = broker.value(rule, day)
        stale += int(
            any(window.get_bar_on_or_before(s, day).trading_date != day for s in val.holding_values)
        )
        exposure += val.market_value / val.total_value if val.total_value else 0
        values.append(val.total_value)
        if i == len(dates) // 2:
            mid_loss = (
                max(val.holding_values.values(), default=0) / val.total_value
                if val.total_value
                else 0
            )
        if i + lag < len(dates):
            ctx = StrategyContext(
                window,
                broker,
                rule,
                day,
                stocks,
                dates[0],
                dates[-1],
                params,
                fixed_basket=rule not in SINGLE,
            )
            inflight = {o.symbol for batch in pending.values() for o in batch}
            pending[i + lag] = [
                o for o in strategy.generate_orders(ctx) if o.symbol not in inflight
            ]
    exit_cost = sum(
        min(v, params["commission"] + v * params["slippage_bps"] / 10000)
        for v in val.holding_values.values()
    )
    values[-1] -= exit_cost
    turnover = (sum(t.execution_price * t.shares for t in broker.trades) + val.market_value) / (
        sum(values) / len(values)
    )
    return dict(
        period=period,
        rule=rule,
        case=case,
        seed=seed,
        year=dates[0].year,
        values=values,
        exposure=exposure / len(dates),
        mid_loss=mid_loss,
        turnover=turnover,
        trades=len(broker.trades),
        attempts=attempts,
        rejected=len(broker.rejections),
        missed=missed,
        partial=partial,
        stale=stale,
        fees=sum(t.fees + t.slippage for t in broker.trades) + exit_cost,
    )


def evaluate_year(year):
    db = RecentDB(year)
    first = date(year, 1, 1)
    last = date(year, 11, 30) if year == 2026 else date(year, 12, 31)
    stocks, meta = rank_activity(db, first, "liquid", 100)
    etfs = {key: CATALOG[key][2]["symbols"].split() for key in ETF_RULES}
    assets = list(dict.fromkeys(stocks + sum(etfs.values(), [])))
    window = MarketWindow(db, assets, last)
    dates = window.trading_dates(first, last, ["SPY"])
    coverage = {s: len(window.get_bars(s, first, last)) for s in assets}
    if min(coverage.values()) == 0:
        raise ValueError(f"Missing {year} prices: {coverage}")
    models = json.loads((ROOT / f"fit-{year}.json").read_text())
    rules = {
        rule: etfs.get(rule, ["SPY"] if rule in SINGLE else stocks)
        for rule in (*CATALOG, "stock-hold", "monthly-trend")
        if rule
        not in {
            "buffered-momentum",
            "market-brake",
            "regime-rotation",
            "risk-momentum",
            "multi-horizon-trend",
        }  # Preserve the first study roster.
    }
    rules.update({"equal:" + key: basket for key, basket in etfs.items()})
    results = []
    for rule, basket in rules.items():
        for case, seed in scenarios(rule):
            results.append(replay(window, dates, basket, rule, case, seed, models))
        if basket is stocks:
            results.append(replay(window, dates, stocks[:50], rule, "narrow", 42, models))
    output = dict(
        dates=list(map(str, dates)), stocks=stocks, meta=meta, coverage=coverage, results=results
    )
    (ROOT / f"year-{year}.json").write_text(json.dumps(output))
    print(year, len(results), flush=True)


def continuous():
    db = RecentDB(2007)
    first, last = date(2007, 1, 1), date(2025, 12, 31)
    etfs = {key: CATALOG[key][2]["symbols"].split() for key in ETF_RULES}
    window = MarketWindow(db, etfs["dual-momentum"], last)
    dates = window.trading_dates(first, last, ["SPY"])
    rules = {
        **etfs,
        **{key: ["SPY"] for key in SINGLE},
        **{"equal:" + k: v for k, v in etfs.items()},
    }
    results = []
    for rule, basket in rules.items():
        for case in ("base", "cost", "delay"):
            results.append(replay(window, dates, basket, rule, case, 42, {}))
        if rule in ETF_RULES or rule in ("monthly-trend", "moving-average"):
            period = CATALOG[rule][2]["lookback_days"] if rule in ETF_RULES else 200
            for scale in (0.8, 1.2):
                results.append(
                    replay(
                        window, dates, basket, rule, "sensitivity", 42, {}, round(period * scale)
                    )
                )
    (ROOT / "continuous.json").write_text(
        json.dumps(dict(dates=list(map(str, dates)), results=results))
    )


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("action", choices=["freeze", "train", "evaluate", "continuous"])
    parser.add_argument("--db", default="data/trading_simulator.sqlite3")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--years", type=int, nargs="+", default=list(YEARS))
    args = parser.parse_args()
    if args.action == "freeze":
        freeze(args.db)
    elif args.action == "continuous":
        continuous()
    elif args.action == "train":
        train()
    else:
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            list(pool.map(evaluate_year, args.years))
