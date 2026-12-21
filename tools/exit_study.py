"""Bounded delisting stress. Hypothetical losses never modify the market cache."""

import random
from bisect import bisect_left
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import date

from algotrading.backtest import STRATEGIES
from algotrading.simulation import adjusted_price
from tools.concentration import POS
from tools.rank_study import CACHE, YEARS, universe, write
from tools.robustness import CAPITAL, SEEDS, Database, replay
from tools.robustness_report import stats

POLICIES = {
    "positive": ("buffered-momentum", POS),
    "positive70": ("buffered-momentum", {**POS, "cash_reserve_pct": 30}),
    "ten": ("buffered-momentum", {**POS, "top_n": 10}),
    "brake": ("market-brake", {}),
    "ten-brake": ("market-brake", {"top_n": 10}),
    "risk": (
        "risk-momentum",
        dict(
            lookback_days=189,
            skip_days=21,
            rank_buffer=5,
            top_n=5,
            rebalance_days=10,
            volatility_days=63,
            volatility_target_pct=20,
        ),
    ),
    "reference": ("momentum", {}),
    "equal": ("equal-weight", {}),
}


def end_series(w, symbol, day, recovery):
    # Listing becomes nontradable on day. Only the scenario knows the event.
    cutoff = bisect_left(w.dates[symbol], day)
    w.series[symbol] = w.series[symbol][:cutoff]
    w.dates[symbol] = w.dates[symbol][:cutoff]
    w.listings[symbol] = (None, day, recovery)
    w.contiguous_starts.clear()
    w.calendars.clear()


class Shock:
    def __init__(self, rule, day, exit_day, seed):
        self.rule = type(STRATEGIES[rule])()
        self.day = day
        self.exit_day = exit_day
        self.seed = seed
        self.victim = None
        self.loss = 0

    def generate_orders(self, c):
        orders = self.rule.generate_orders(c)
        if c.current_date == self.day and c.portfolio.ledger.holdings:
            val = c.portfolio.value(c.portfolio_name, self.day)
            names = sorted(val.holding_values)
            s = random.Random(f"{self.seed}-{self.day}").choice(names)
            self.loss = val.holding_values[s] / val.total_value
            self.victim = s
            end_series(c.db, s, self.exit_day, 0)
        return orders


def trials(year):
    w, days, stocks = universe(year)
    runs = []
    for policy, (rule, p) in POLICIES.items():
        base = replay(w, days, stocks, rule, "base", 42, {}, overrides=p)
        runs.append((policy, "base", 42, base, 0))
        if year % 4:
            continue
        for seed in SEEDS:
            day = random.Random(f"{seed}/{year}").randrange(42, len(days) - 21)
            shock = Shock(rule, days[day], days[day + 1], seed)
            r = replay(w, days, stocks, rule, "base", 42, {}, overrides=p, strategy_override=shock)
            runs.append((policy, "shock", seed, r, shock.loss))
            if shock.victim:
                del w.listings[shock.victim]
                w.reload(shock.victim)
    return runs


def audited_quotes(w, days, stocks):
    # Use a coherent single fetch per stock. WBD only exists in the historical copy.
    fresh = Database(CACHE / "quotes.db")
    for symbol in [*stocks, "SPY"]:
        if symbol == "WBD":
            continue
        bars = fresh.get_bars(symbol, date(2024, 11, 4), days[-1])
        if [bar.trading_date for bar in bars if bar.trading_date >= days[0]] != days:
            raise ValueError(f"Check fresh prices for {symbol}")
        w.series[symbol] = bars
        w.dates[symbol] = [b.trading_date for b in bars]
    w.calendars.clear()
    w.contiguous_starts.clear()
    # Require exactly the single documented gap before applying this particular stress.
    missing = [s for s in stocks if len(w.get_bars(s, days[0], days[-1])) != len(days)]
    if missing != ["WBD"]:
        raise ValueError(
            "Partial-year coverage changed; review missing series before applying scenarios."
        )


def partial():
    w, days, stocks = universe(2026)
    audited_quotes(w, days, stocks)
    last = w.get_bar_on_or_before("WBD", days[-1])
    cutoff = days.index(last.trading_date) + 1
    rows = []
    for scenario in ("common", "carry", "zero", "last-close"):
        if scenario in ("zero", "last-close"):
            end_series(w, "WBD", days[cutoff], 0 if scenario == "zero" else adjusted_price(last))
        period = days[:cutoff] if scenario == "common" else days
        for policy, (rule, p) in {**POLICIES, "SPY": ("buy-and-hold", {})}.items():
            r = replay(
                w, period, stocks if policy != "SPY" else ["SPY"], rule, "base", 42, {}, overrides=p
            )
            rows.append(
                dict(
                    scenario=scenario,
                    through=period[-1],
                    policy=policy,
                    period_return=r["values"][-1] / CAPITAL - 1,
                    drawdown=stats([r], 1)["drawdown"],
                    stale=r["stale"],
                )
            )
    write("partial.csv", rows)


if __name__ == "__main__":
    data = defaultdict(dict)
    with ProcessPoolExecutor(max_workers=4) as pool:
        for group in pool.map(trials, YEARS):
            for policy, case, seed, r, loss in group:
                data[policy, case, seed][r["year"]] = (r, loss)
    results = []
    for (policy, case, seed), group in data.items():
        merged = {**data[policy, "base", 42], **group}
        series = [merged[y][0] for y in YEARS]
        results.append(
            dict(
                policy=policy,
                scenario=case,
                seed=seed,
                **stats(series, 19),
                incidents=sum(loss > 0 for _, loss in merged.values()),
                worst_writeoff=max(loss for _, loss in merged.values()),
            )
        )
    write("shock.csv", results)
    partial()
