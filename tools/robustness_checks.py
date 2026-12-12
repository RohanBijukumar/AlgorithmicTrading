"""Exploratory checks motivated by initial results. Do not pool with primary tests."""

import json
import random
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import date, timedelta

from algotrading.activity import rank_activity
from algotrading.backtest import _agentic_research_score, _weighted_orders
from algotrading.training import _fingerprint, _fit, build_samples, split_samples
from tools.robustness import NEURAL, ROOT, SEEDS, SNAPSHOT, Database, MarketWindow, RecentDB, replay


class PreSupplement(Database):
    def list_symbols(self):
        return [s for s in super().list_symbols() if s["symbol"] not in ("EFA", "EEM")]


def shuffled():
    import torch

    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    db = Database(SNAPSHOT)
    samples = build_samples(db, date(2000, 1, 1), date(2025, 12, 31))
    # The published run filled two missing ETF series between refitting and trading.
    original = json.loads((ROOT / "fit-2007.json").read_text())["42"]
    if _fingerprint(split_samples(samples, 2007, 5)[0]) != original["training_data_sha256"]:
        samples = build_samples(PreSupplement(SNAPSHOT), date(2000, 1, 1), date(2025, 12, 31))
    for year in range(2007, 2026):
        train, valid, _ = split_samples(samples, year, 5)
        fitted = json.loads((ROOT / f"fit-{year}.json").read_text())
        # Compare on identical inputs. EFA/EEM were added after the original training.
        if year == 2007:
            print(len(train), fitted["42"]["training_samples"], flush=True)
        if (
            _fingerprint(train) != fitted["42"]["training_data_sha256"]
            or _fingerprint(valid) != fitted["42"]["validation_data_sha256"]
        ):
            raise ValueError(f"Data changed since original fit for {year}")
        out = {}
        for seed in SEEDS:
            if seed == 42:
                out["42"] = fitted["shuffled"]
                continue
            targets = [s["target"] for s in train]
            random.Random(seed).shuffle(targets)
            shuffled_rows = [dict(s, target=t) for s, t in zip(train, targets)]
            member = _fit(shuffled_rows, valid, seed, 40)
            assert member["validation_data_sha256"] == fitted["42"]["validation_data_sha256"]
            out[str(seed)] = member
        (ROOT / f"null-{year}.json").write_text(json.dumps(out))
        print(year, flush=True)


def sensitivity(year):
    rows = []
    db = RecentDB(year)
    for month in (1, 4, 7, 10):
        first = date(year, month, 1)
        end = date(year + 1, month, 1) - timedelta(days=1)
        stocks, _ = rank_activity(db, first, "liquid", 100)
        window = MarketWindow(db, stocks + ["SPY"], end)
        dates = window.trading_dates(first, end, ["SPY"])
        for rule in ("momentum", "stock-hold", "equal-weight"):
            r = replay(window, dates, stocks, rule, "base", 42, {})
            rows.append((f"start-month-{month}", rule, r))
        if month != 1:
            continue
        for key, value in (
            ("lookback_days", 101),
            ("lookback_days", 151),
            ("top_n", 5),
            ("top_n", 20),
            ("rebalance_days", 17),
            ("rebalance_days", 25),
        ):
            r = replay(window, dates, stocks, "momentum", "base", 42, {}, overrides={key: value})
            rows.append((f"{key}-{value}", "momentum", r))
    return rows


def null_replay(year):
    db = RecentDB(year)
    stocks = json.loads((ROOT / f"year-{year}.json").read_text())["stocks"]
    window = MarketWindow(db, stocks + ["SPY"], date(year, 12, 31))
    dates = window.trading_dates(date(year, 1, 1), date(year, 12, 31), ["SPY"])
    models = json.loads((ROOT / f"null-{year}.json").read_text())
    return [
        (f"shuffle-{seed}", rule, replay(window, dates, stocks, rule, "refit", seed, models))
        for seed in SEEDS
        for rule in NEURAL
    ]


def discovery_order(year):
    db = RecentDB(year)
    stocks = json.loads((ROOT / f"year-{year}.json").read_text())["stocks"]
    window = MarketWindow(db, stocks + ["SPY"], date(year, 12, 31))
    dates = window.trading_dates(date(year, 1, 1), date(year, 12, 31), ["SPY"])
    rows = []
    for seed in SEEDS:
        order = random.Random(f"{seed}:{year}").sample(stocks, len(stocks))
        for rule in ("agentic-research", "momentum"):
            rows.append((f"order-{seed}", rule, replay(window, dates, order, rule, "base", 42, {})))
    return rows


class RankedDiscovery:
    """Quarterly full cross-section. Keep any unfilled slots in cash."""

    def generate_orders(self, context):
        days = context.db.trading_dates(context.start, context.current_date, context.symbols)
        if (len(days) - 1) % context.parameters["research_interval_days"]:
            return []
        scores = []
        lookback = context.parameters["lookback_days"]
        for symbol in context.symbols:
            bars = context.db.contiguous_bars(symbol, context.current_date)
            if len(bars) <= lookback:
                continue
            score = _agentic_research_score(bars, lookback)
            if score > 0:
                scores.append((-score, symbol))
        n = context.parameters["top_n"]
        return _weighted_orders(context, {s: 1 / n for _, s in sorted(scores)[:n]})


def ranked_discovery(year):
    db = RecentDB(year)
    stocks = json.loads((ROOT / f"year-{year}.json").read_text())["stocks"]
    window = MarketWindow(db, stocks + ["SPY"], date(year, 12, 31))
    dates = window.trading_dates(date(year, 1, 1), date(year, 12, 31), ["SPY"])
    rows = []
    reference = None
    for case in ("base", "cost", "delay", "friction"):
        for seed in SEEDS if case in ("base", "friction") else [42]:
            order = random.Random(f"{seed}:{year}").sample(stocks, len(stocks))
            r = replay(
                window,
                dates,
                order,
                "agentic-research",
                case,
                seed,
                {},
                overrides={"max_position_pct": 20},
                strategy_override=RankedDiscovery(),
            )
            if case == "base":
                if reference is None:
                    reference = r["values"]
                if r["values"] != reference:
                    raise AssertionError("Ranking depends on input order")
            rows.append((f"{case}-{seed}", "ranked-discovery", r))
    return rows


def aggregate(fn):
    from tools.robustness_report import stats, write

    groups = defaultdict(list)
    with ProcessPoolExecutor(max_workers=3) as pool:
        for rows in pool.map(fn, range(2007, 2025 if fn == sensitivity else 2026)):
            for variant, rule, r in rows:
                groups[variant, rule].append(r)
    write(
        fn.__name__ + ".csv",
        [
            dict(
                variant=v,
                rule=k,
                years=len(rows),
                **stats(rows, len(rows)),
                stale=sum(r["stale"] for r in rows),
            )
            for (v, k), rows in groups.items()
        ],
    )


if __name__ == "__main__":
    aggregate(sensitivity)
    aggregate(null_replay)
    aggregate(discovery_order)
    aggregate(ranked_discovery)
