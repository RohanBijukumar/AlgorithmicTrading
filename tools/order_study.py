"""Order feasibility stress. All quantities and collars are set before the open."""

import random
from collections import defaultdict
from dataclasses import dataclass, replace
from math import floor

from algotrading.backtest import STRATEGIES, StrategyContext, _weighted_orders, retained_leaders
from algotrading.simulation import SimulationBroker, adjusted_price
from algotrading.strategy_config import validate_parameters
from tools.grid_study import FAMILIES
from tools.rank_study import YEARS, universe, write
from tools.robustness import CAPITAL, SEEDS
from tools.robustness_report import stats


@dataclass(frozen=True)
class Intent:
    order: object
    limit: float
    capacity: int
    expires: int


def ticket(order, bars, last, collar, participation=0.001):
    if len(bars) < 20:
        raise ValueError("insufficient volume history")
    ref = adjusted_price(bars[-1])
    limit = ref * (1 + collar if order.side == "buy" else 1 - collar)
    adv = sum(b.close * b.volume for b in bars[-20:]) / 20
    return Intent(order, limit, floor(participation * adv / ref), last)


def preallocate(queue, cash, fee):
    buys = [q for q in queue if q.order.side == "buy"]
    total = sum(min(q.capacity, q.order.shares) * q.limit for q in buys)
    factor = min(1, max(0, cash - fee * len(buys)) / total) if total else 0
    return [
        replace(
            q.order,
            shares=floor(
                min(q.capacity, q.order.shares) * (factor if q.order.side == "buy" else 1)
            ),
        )
        for q in queue
    ]


def execute(queue, broker, i, day, seed, counters):
    # Reserve buys before considering sale proceeds, partial fills or opening prices.
    submitted = preallocate(queue, broker.ledger.cash, broker.parameters["commission"])
    next_queue = []
    for q, o in zip(queue, submitted, strict=True):
        filled = 0
        if o.shares:
            bars = broker.market.get_bars(o.symbol, day, day)
            buy = o.side == "buy"
            if not bars:
                counters["no_bar"] += 1
            else:
                b = bars[0]
                price = (
                    b.open
                    * adjusted_price(b)
                    / b.close
                    * (1 + (1 if buy else -1) * broker.parameters["slippage_bps"] / 10000)
                )
                u = random.Random(f"{seed}/{day}/{o.symbol}/{o.side}").random()
                if (buy and price > q.limit) or (not buy and price < q.limit):
                    counters["collar"] += 1
                elif u < 0.05:
                    counters["miss"] += 1
                else:
                    if u < 0.15 and o.shares >= 2:
                        o = replace(o, shares=o.shares // 2)
                        counters["partial"] += 1
                    n = len(broker.trades)
                    broker.execute([o], day)
                    if len(broker.trades) > n:
                        filled = broker.trades[-1].shares
        else:
            counters["unfunded"] += 1
        if filled < q.order.shares:
            if i < q.expires:
                next_queue.append(
                    replace(q, order=replace(q.order, shares=q.order.shares - filled))
                )
            else:
                counters["expired"] += 1
    return next_queue


class FixedPositive:
    def generate_orders(self, c):
        p = c.parameters
        if (len(c.db.trading_dates(c.start, c.current_date, c.symbols)) - 1) % p["rebalance_days"]:
            return []
        scores = []
        for s in c.symbols:
            bars = c.db.contiguous_bars(s, c.current_date)
            if len(bars) <= p["lookback_days"]:
                continue
            score = (
                adjusted_price(bars[-1 - p["skip_days"]])
                / adjusted_price(bars[-1 - p["lookback_days"]])
                - 1
            )
            if score > 0:
                scores.append((score, s))
        selected = retained_leaders(
            [s for _, s in sorted(scores, reverse=True)],
            c.portfolio.ledger.holdings,
            p["top_n"],
            p["rank_buffer"],
        )
        return _weighted_orders(c, {s: 1 / p["top_n"] for s in selected})


def setup(policy):
    if policy.startswith("risk") or policy.startswith("positive"):
        rule, extra = FAMILIES["risk20w63"]
        p = dict(extra, lookback_days=189, top_n=5, rebalance_days=10)
    elif policy == "skip":
        rule, p = (
            "buffered-momentum",
            dict(skip_days=21, rank_buffer=0, top_n=5, lookback_days=105, rebalance_days=10),
        )
    elif policy == "fast":
        rule, p = "momentum", dict(top_n=5, lookback_days=105, rebalance_days=10)
    elif policy == "equal":
        rule, p = "equal-weight", {}
    else:
        rule, p = "momentum", {}
    if policy.endswith("70"):
        p["cash_reserve_pct"] = 30
    strategy = FixedPositive() if policy.startswith("positive") else type(STRATEGIES[rule])()
    return strategy, validate_parameters(rule, p)


def simulate(args, policy, ttl, collar, seed):
    market, days, stocks = args
    strategy, p = setup(policy)
    if ttl:
        p.update(slippage_bps=25, commission=2)
    broker = SimulationBroker(market, 0, policy, CAPITAL, p)
    queue = []
    values = []
    counters = defaultdict(int)
    exposure = 0
    for i, day in enumerate(days):
        market.frontier = day
        if ttl:
            queue = execute(queue, broker, i, day, seed, counters)
        else:
            broker.execute(queue, day)
            queue = []
        value = broker.value(policy, day)
        values.append(value.total_value)
        exposure += value.market_value / value.total_value
        if i + 1 == len(days):
            break
        c = StrategyContext(
            market, broker, policy, day, stocks, days[0], days[-1], p, fixed_basket=True
        )
        orders = strategy.generate_orders(c)
        if orders:
            if queue:
                raise ValueError("rebalance overlaps pending orders")
            counters["requests"] += len(orders)
            if ttl:
                queue = [
                    ticket(
                        o,
                        market.contiguous_bars(o.symbol, day),
                        min(i + ttl, len(days) - 1),
                        collar,
                    )
                    for o in orders
                ]
            else:
                queue = orders
    values[-1] -= sum(
        min(v, p["commission"] + v * p["slippage_bps"] / 10000)
        for v in value.holding_values.values()
    )
    turnover = (sum(t.execution_price * t.shares for t in broker.trades) + value.market_value) / (
        sum(values) / len(values)
    )
    return dict(
        policy=policy,
        ttl=ttl,
        collar_pct=collar * 100,
        seed=seed,
        values=values,
        turnover=turnover,
        exposure=exposure / len(values),
        counts=dict(counters),
    )


def one_year(year):
    args = universe(year)
    results = []
    for policy in (
        "risk",
        "positive",
        "positive70",
        "default",
        "default70",
        "fast",
        "skip",
        "equal",
    ):
        results.append(simulate(args, policy, 0, 0, 42))
        for ttl, collar in ((1, 0.02), (3, 0.02), (3, 0.05)):
            for seed in SEEDS:
                results.append(simulate(args, policy, ttl, collar, seed))
    return results


def main():
    from concurrent.futures import ProcessPoolExecutor

    groups = defaultdict(list)
    with ProcessPoolExecutor(max_workers=4) as pool:
        for rows in pool.map(one_year, YEARS):
            for r in rows:
                groups[r["policy"], r["ttl"], r["collar_pct"], r["seed"]].append(r)
    records = []
    for (policy, ttl, collar, seed), group in groups.items():
        records.append(
            dict(
                policy=policy,
                ttl=ttl,
                collar_pct=collar,
                seed=seed,
                **stats(group, 19),
                later=stats(group[13:], 6)["growth"],
                **{
                    k: sum(r["counts"].get(k, 0) for r in group)
                    for k in (
                        "requests",
                        "unfunded",
                        "expired",
                        "collar",
                        "partial",
                        "miss",
                        "no_bar",
                    )
                },
            )
        )
    write("orders.csv", records)


if __name__ == "__main__":
    main()
