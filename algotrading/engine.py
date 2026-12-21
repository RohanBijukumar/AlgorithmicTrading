"""Daily next-open backtesting, persisted reports, and reproducible execution metadata."""

from __future__ import annotations

import uuid
from math import isfinite
from time import perf_counter

from .analytics import monthly_returns, performance_metrics
from .market_window import MarketWindow
from .regimes import REFERENCES
from .simulation import BacktestCancelled, SimulationBroker, adjusted_price
from .strategy_config import validate_parameters

ENGINE_VERSION = "2.0-next-open"


def preflight(service, strategy_name, symbols, start, end, starting_cash=100000, parameters=None):
    from .backtest import STRATEGIES

    if strategy_name not in STRATEGIES:
        raise ValueError(f"unknown strategy: {strategy_name}")
    if start >= end:
        raise ValueError("start date must be before end date")
    if not isfinite(starting_cash) or starting_cash <= 0:
        raise ValueError("starting cash must be positive and finite")
    params = validate_parameters(strategy_name, parameters)
    selected, ranking = service.resolve_selection(symbols, start, end)
    if not selected:
        raise ValueError("select at least one active symbol")
    if strategy_name == "multi-horizon-trend" and set(selected) == {"SHY"}:
        raise ValueError("Select at least one asset besides the SHY reserve")
    if strategy_name == "moving-average" and len(selected) != 1:
        raise ValueError("moving-average requires exactly one symbol")
    coverage = {r["symbol"]: r for r in service.db.coverage_report()}
    with service.db.connect() as conn:
        counts = {
            r["symbol"]: dict(r)
            for r in conn.execute(
                """SELECT symbol, SUM(trading_date < ?) AS warmup_sessions,
            SUM(trading_date BETWEEN ? AND ?) AS test_sessions, MAX(trading_date) AS last_session
            FROM market_bars LEFT JOIN listing_periods USING(symbol)
            WHERE provider='yahoo' AND interval='1d' AND trading_date<=?
              AND (listed_on IS NULL OR trading_date>=listed_on)
              AND (exit_on IS NULL OR trading_date<exit_on)
            GROUP BY symbol""",
                (str(start), str(start), str(end), str(end)),
            )
        }
    available = [s for s in selected if counts.get(s, {}).get("test_sessions", 0) > 0]
    missing = [s for s in selected if s not in available]
    ready = (
        any(counts[s]["test_sessions"] >= 2 for s in available)
        or len({counts[s]["last_session"] for s in available}) >= 2
    )
    warnings = []
    if available and not ready:
        warnings.append("At least two trading sessions are required for next-open execution.")
    lookback = max(
        params.get("lookback_days", params.get("long_window", 0)), params.get("volatility_days", 0)
    )
    if strategy_name == "regime-rotation":
        lookback = 252
        warnings.append(
            "Regime rotation may trade SPY, TLT, GLD and SHY outside the stock list. Missing defensive allocations remain in cash."
        )
    if strategy_name == "short-ridge":
        from .short_ridge import FEATURE_DAYS

        lookback += FEATURE_DAYS + params["rebalance_days"] + 1
        warnings.append(
            "Rolling ridge uses only labels ending before each decision. Assets need complete "
            "history through that close. Missing slots stay in cash. Basket choice can still bias results."
        )
    warmup_missing = [s for s in available if counts[s]["warmup_sessions"] < lookback]
    if warmup_missing:
        warnings.append(
            f"{len(warmup_missing)} symbols lack {lookback} pre-start warm-up sessions; their signals will wait for sufficient contiguous history."
        )
    if missing:
        warnings.append(f"{len(missing)} selected symbols have no prices in this window.")
    reference_error = None
    if strategy_name == "regime-rotation":
        spy = counts.get("SPY", {})
        if not any(s not in REFERENCES for s in selected):
            reference_error = (
                "Choose a stock basket such as @liquid100 alongside the automatic defensive funds."
            )
        elif (
            not spy.get("test_sessions")
            or spy.get("warmup_sessions", 0) + spy.get("test_sessions", 0) < 200
        ):
            reference_error = "Regime rotation needs SPY prices and 200 sessions of history."
        elif not any(
            s not in REFERENCES and counts[s]["warmup_sessions"] + counts[s]["test_sessions"] >= 55
            for s in available
        ):
            reference_error = (
                "Regime rotation needs at least 55 sessions for a stock in the basket."
            )
        missing_funds = [s for s in REFERENCES[1:-1] if not counts.get(s, {}).get("test_sessions")]
        if missing_funds:
            warnings.append("Missing defensive prices for " + ", ".join(missing_funds) + ".")

    if strategy_name == "market-brake":
        reference = counts.get("SPY", {})
        if (
            not reference.get("test_sessions")
            or reference.get("warmup_sessions", 0) + reference.get("test_sessions", 0)
            < params["market_window"]
        ):
            reference_error = (
                "The trend brake requires SPY prices and enough history for its moving average."
            )
        elif reference.get("warmup_sessions", 0) < params["market_window"] - 1:
            warnings.append("The SPY trend brake will wait for complete moving-average history.")
    if strategy_name == "multi-horizon-trend":
        if "SHY" in available:
            warnings.append(
                "SHY is a traded reserve. Its value can fall. Unpriced allocations stay in cash."
            )
        else:
            warnings.append(
                "Unused trend allocations stay in cash because SHY is absent or unpriced."
            )
        if available == ["SHY"]:
            reference_error = "At least one non-reserve asset must have prices."
    if strategy_name == "short-ridge" and len(set(available)) < 2:
        reference_error = "Short-term ridge needs prices for at least two distinct assets."
    if reference_error:
        ready = False
        warnings.append(reference_error)
    if ranking:
        if "metric" in ranking:
            warnings.append(
                f"{ranking['selector']} fixed by 30-session average {ranking['metric']} "
                f"from {ranking['from']} through {ranking['as_of']} (Yahoo Finance). "
                f"{ranking['eligible']} of {ranking['candidates']} tracked stocks qualified. "
                "Missing histories and delisted stocks may bias results. No replacements."
            )
        else:
            warnings.append(
                f"{ranking['selector']} fixed at the start using {ranking['as_of']} USD market caps ({ranking['source']}). No replacements."
            )
        if missing:
            ready = False
            warnings.append(
                "Cannot run the complete starting basket until every member has prices."
            )
    else:
        warnings.append(
            "Coverage depends on the available listings and may have survivorship bias."
        )
    warnings.append(
        "Adjusted-price simulation: share counts are normalized units. Dividends and splits are embedded in prices, not posted as cash or share events."
    )
    if strategy_name.startswith("nn-") or strategy_name == "hybrid":
        from .walk_forward import audit_registry

        audit = audit_registry()
        missing_years = sorted(set(range(start.year, end.year + 1)) - set(audit["fold_years"]))
        warnings.append(
            "Neural models use purged, pre-year walk-forward ensembles. Repeated research and surviving-universe bias still limit performance claims."
        )
        if missing_years:
            warnings.append(
                f"No eligible neural folds for {missing_years}; neural signals stay in cash in those years. Train older/newer folds offline with 'model train'."
            )
    if strategy_name == "agentic-research":
        warnings.append(
            "Discovery is an OHLCV screen on a curated candidate list, not an LLM or historical news researcher. Online mode only fetches Yahoo bars."
        )
    return {
        "ready": ready,
        "reference_error": reference_error,
        "reference_symbols": list(REFERENCES)
        if strategy_name == "regime-rotation"
        else ["SPY"]
        if strategy_name == "market-brake"
        else [],
        "ranking": ranking,
        "requested_symbols": selected,
        "symbols": available,
        "missing_symbols": missing,
        "warmup_missing": warmup_missing,
        "warmup_sessions": lookback,
        "warnings": warnings,
        "parameters": params,
        "coverage": [{**coverage[s], **counts.get(s, {})} for s in selected if s in coverage],
    }


def run_backtest(
    service,
    strategy_name,
    symbols,
    start,
    end,
    starting_cash,
    parameters,
    benchmark_symbol,
    progress,
    cancelled,
):
    from .backtest import STRATEGIES, BacktestResult, StrategyContext, _strategy_model_names

    service.db.initialize()
    check = preflight(service, strategy_name, symbols, start, end, starting_cash, parameters)
    if check["reference_error"]:
        raise LookupError(check["reference_error"])
    if check["ranking"] and check["missing_symbols"]:
        raise LookupError(
            "Missing prices for ranked members: " + ", ".join(check["missing_symbols"])
        )
    if not check["ready"] and check["symbols"]:
        raise LookupError(
            "at least two stored trading sessions are required for next-open execution"
        )
    if not check["ready"]:
        raise LookupError(
            "no selected symbols have market data in the requested window; sync data first"
        )
    params = check["parameters"]
    selected = check["symbols"]
    benchmark_symbol = benchmark_symbol.strip().upper()
    clock_start = perf_counter()
    window = MarketWindow(
        service.db,
        list(dict.fromkeys(selected + [benchmark_symbol] + check["reference_symbols"])),
        end,
    )
    if _strategy_model_names(strategy_name):
        from .walk_forward import audit_registry, load_registry

        window.neural_registry = load_registry() or {}
        window.neural_audit = audit_registry(window.neural_registry)
    dates = window.trading_dates(
        start,
        end,
        symbols=selected + list(REFERENCES[:-1])
        if strategy_name == "regime-rotation"
        else selected,
    )
    exits = {}
    for symbol, (listed, exit_on, price) in window.listings.items():
        if (
            (
                symbol in selected
                or (strategy_name == "regime-rotation" and symbol in REFERENCES[:-1])
            )
            and exit_on
            and start <= exit_on <= end
        ):
            exits.setdefault(exit_on, []).append((symbol, price))
    dates = sorted(set(dates).union(exits))
    if len(dates) < 2:
        raise LookupError(
            "at least two stored trading sessions are required for next-open execution"
        )
    name = f"backtest-{strategy_name}-{uuid.uuid4().hex[:10]}"
    # Keep the simulation private until its complete ledger can be committed.
    broker = SimulationBroker(window, 0, name, starting_cash, params)
    strategy = type(STRATEGIES[strategy_name])()
    emit = progress or (lambda event: None)
    pending = []
    points = []
    stale = set()
    warnings = list(check["warnings"])
    previous = starting_cash
    benchmark_entry = window.get_bars(benchmark_symbol, dates[1], dates[1])
    benchmark_price = (
        benchmark_entry[0].open * adjusted_price(benchmark_entry[0]) / benchmark_entry[0].close
        if benchmark_entry
        else None
    )
    benchmark_points = []
    emit(
        {
            "type": "started",
            "timeline": {
                "starting_cash": starting_cash,
                "sessions": len(dates),
                "ticks": [
                    {"index": i, "date": str(dates[i])}
                    for i in sorted({round(j * (len(dates) - 1) / 4) for j in range(5)})
                ],
            },
            "message": f"Running {strategy_name} across {len(selected)} symbols; next-session open, ${params['commission']:.2f} commission, {params['slippage_bps']:g} bps slippage",
        }
    )
    for index, current in enumerate(dates):
        if cancelled and cancelled():
            raise BacktestCancelled("Backtest cancelled")
        window.frontier = current
        if _strategy_model_names(strategy_name) and (
            index == 0 or current.year != dates[index - 1].year
        ):
            from .walk_forward import fold_for_date

            fold = fold_for_date(current, window.neural_registry)
            message = (
                (
                    f"Neural fold {current.year}: {len(fold['members'])} pre-year models; validation outcomes end "
                    + max(m["last_validation_label_date"] for m in fold["members"])
                )
                if fold
                else f"No neural fold for {current.year}; no neural selections until an eligible fold"
            )
            emit({"type": "model_fold", "date": str(current), "message": message})
        for symbol, price in exits.get(current, []):
            if broker.settle_exit(symbol, current, price):
                warnings.append(f"{current}: {symbol} exited at {price:g} USD per adjusted unit.")
        broker.execute(pending, current, emit)
        valuation = broker.value(name, current)
        for symbol in broker.ledger.holdings:
            if not window.get_bars(symbol, current, current):
                stale.add(symbol)
        point = {
            "date": str(current),
            "cash": broker.ledger.cash,
            "market_value": valuation.market_value,
            "total_value": valuation.total_value,
            "realized_pnl": broker.ledger.realized_pnl,
            "unrealized_pnl": valuation.unrealized_pnl,
            "holding_values": valuation.holding_values,
        }
        points.append(point)
        benchmark_bar = window.get_bars(benchmark_symbol, current, current)
        bvalue = (
            starting_cash
            if index == 0
            else (
                starting_cash * adjusted_price(benchmark_bar[0]) / benchmark_price
                if benchmark_bar and benchmark_price
                else None
            )
        )
        benchmark_points.append({"date": str(current), "total_value": bvalue})
        daily = {
            **point,
            "type": "daily_return",
            "total_return": valuation.total_value / starting_cash - 1,
            "day_return": valuation.total_value / previous - 1 if previous else 0,
            "completed_days": index + 1,
            "total_days": len(dates),
            "trades_executed": len(broker.trades),
            "benchmark_value": bvalue,
            "benchmark_return": bvalue / starting_cash - 1 if bvalue is not None else None,
        }
        daily["message"] = (
            f"{current} RETURN day {daily['day_return']:.2%} total {daily['total_return']:.2%} value ${valuation.total_value:,.2f}"
        )
        emit(daily)
        previous = valuation.total_value
        context = StrategyContext(
            window,
            broker,
            name,
            current,
            selected,
            start,
            end,
            params,
            progress,
            fixed_basket=bool(check["ranking"]),
        )
        pending = strategy.generate_orders(context) if index < len(dates) - 1 else []
    if cancelled and cancelled():
        raise BacktestCancelled("Backtest cancelled")
    if strategy_name == "short-ridge" and strategy.skipped:
        warnings.append(f"Insufficient contiguous histories at {strategy.skipped} ridge decisions.")
    if strategy_name == "market-brake" and strategy.skipped:
        warnings.append(
            f"Skipped {strategy.skipped} rebalance decisions because SPY history was incomplete."
        )
    if strategy_name == "regime-rotation":
        if strategy.skipped:
            warnings.append(f"Skipped {strategy.skipped} reviews with incomplete SPY history.")
        missing_vix = sum(r["signals"]["vix"] is None for r in strategy.history)
        if missing_vix:
            warnings.append(
                f"VIX missing at {missing_vix} reviews. Used realized volatility without a VIX signal."
            )
    if stale:
        warnings.append(
            f"Held symbols marked at previous available prices on missing sessions: {', '.join(sorted(stale))}. These marks may understate losses or drawdowns."
        )
    if len(broker.trades) == 0:
        warnings.append(
            "No fills. Check indicator warm-up, available cash, position caps, and strategy filters."
        )
    if any(p["total_value"] is None for p in benchmark_points):
        warnings.append(
            "Benchmark has missing sessions or no entry-session open. Benchmark return is unavailable."
        )
        benchmark_return = None
    else:
        benchmark_return = benchmark_points[-1]["total_value"] / starting_cash - 1
    metrics = performance_metrics(points, starting_cash, params["risk_free_rate"])
    metrics.update(
        {
            "fees": broker.ledger.fees,
            "slippage": broker.ledger.slippage,
            "cash_pct": broker.ledger.cash / metrics["end_value"] if metrics["end_value"] else 0,
            "average_exposure": sum(
                p["market_value"] / p["total_value"] if p["total_value"] else 0 for p in points
            )
            / len(points),
            "win_rate": sum(p > 0 for p in broker.ledger.sell_pnls) / len(broker.ledger.sell_pnls)
            if broker.ledger.sell_pnls
            else None,
            "excess_return": metrics["total_return"] - benchmark_return
            if benchmark_return is not None
            else None,
        }
    )
    attribution = []
    for symbol in sorted({t.symbol for t in broker.trades}):
        position = broker.ledger.holdings.get(symbol)
        market_value = valuation.holding_values.get(symbol, 0)
        unrealized = market_value - position.shares * position.average_cost if position else 0
        realized = broker.ledger.realized_by_symbol.get(symbol, 0)
        attribution.append(
            {
                "symbol": symbol,
                "realized_pnl": realized,
                "unrealized_pnl": unrealized,
                "total_pnl": realized + unrealized,
                "contribution": (realized + unrealized) / starting_cash,
                "market_value": market_value,
            }
        )
    summary = {
        **metrics,
        "portfolio_name": name,
        "trades_executed": len(broker.trades),
        "symbols": selected,
        "requested_symbols": check["requested_symbols"],
        "missing_symbols": check["missing_symbols"],
        "benchmark_symbol": benchmark_symbol,
        "benchmark_total_return": benchmark_return,
        "benchmark_points": benchmark_points,
        "warnings": warnings,
        "engine_version": ENGINE_VERSION,
        "execution": "Next session adjusted open; long-only, whole normalized units; no leverage or cash interest",
        "monthly_returns": monthly_returns(points, starting_cash),
        "attribution": sorted(attribution, key=lambda r: r["total_pnl"], reverse=True),
        "rejected_orders": len(broker.rejections),
        "elapsed_seconds": perf_counter() - clock_start,
        "accounting_reconciled": True,
        "actual_start": str(dates[0]),
        "actual_end": str(dates[-1]),
    }
    if _strategy_model_names(strategy_name):
        summary["model_artifacts"] = [window.neural_audit]
    if strategy_name == "regime-rotation":
        summary["regime_history"] = strategy.history
    if strategy_name == "short-ridge":
        summary["rolling_fits"] = strategy.fits
    if check["ranking"]:
        summary["ranking"] = check["ranking"]
        if "metric" not in check["ranking"]:
            summary["market_cap_snapshot"] = check["ranking"]
    if symbols and str(symbols[0]).upper().startswith("@"):
        summary["selector"] = symbols[0]
    with service.db.transaction():
        if cancelled and cancelled():
            raise BacktestCancelled("Backtest cancelled")
        broker.portfolio_id = service.db.create_portfolio(name, starting_cash)
        broker.persist(service.db, points)
        if cancelled and cancelled():
            raise BacktestCancelled("Backtest cancelled")
        run_id = service.db.insert_backtest_run(
            strategy_name,
            start,
            end,
            {
                **params,
                "symbols": selected,
                "starting_cash": starting_cash,
                "benchmark_symbol": benchmark_symbol,
            },
            summary,
        )
    emit({"type": "completed", "run_id": run_id, "message": f"Backtest {run_id} complete"})
    return BacktestResult(
        run_id,
        name,
        strategy_name,
        start,
        end,
        len(broker.trades),
        metrics,
        {"symbol": benchmark_symbol, "total_return": benchmark_return},
    )
