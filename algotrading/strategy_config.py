"""One strategy catalog and parameter contract for the CLI and the web UI."""

from math import isfinite

PARAMETERS = {
    "transition_pct": (float, 1, 100),
    "short_window": (int, 1, 2520),
    "long_window": (int, 2, 2520),
    "lookback_days": (int, 1, 2520),
    "rebalance_days": (int, 1, 2520),
    "top_n": (int, 1, 1000),
    "sector_count": (int, 1, 30),
    "research_interval_days": (int, 1, 2520),
    "agent_max_researches": (int, 1, 20),
    "agent_online_research": (int, 0, 1),
    "seed": (int, 0, 2147483647),
    "commission": (float, 0, 10000),
    "slippage_bps": (float, 0, 1000),
    "max_position_pct": (float, 1, 100),
    "cash_reserve_pct": (float, 0, 95),
    "rebalance_tolerance_pct": (float, 0, 20),
    "risk_free_rate": (float, 0, 1),
    "skip_days": (int, 0, 252),
    "exit_after_days": (int, 0, 2520),
    "ridge_risk_pct": (float, 0, 100),
    "switch_bps": (float, 0, 1000),
    "rank_buffer": (int, 0, 1000),
    "market_window": (int, 2, 2520),
    "weak_cash_pct": (float, 0, 95),
    "positive_only": (int, 0, 1),
    "volatility_days": (int, 2, 2520),
    "volatility_target_pct": (float, 0.1, 100),
}

CATALOG = {
    "buy-and-hold": ("Buy & hold", "Baseline", {"symbols": "SPY"}),
    "equal-weight": ("Equal weight", "Allocation", {"rebalance_days": 21}),
    "moving-average": (
        "Moving average",
        "Trend",
        {"symbols": "SPY", "short_window": 50, "long_window": 200},
    ),
    "momentum": (
        "Relative momentum",
        "Momentum",
        {"lookback_days": 126, "rebalance_days": 21, "top_n": 10},
    ),
    "buffered-momentum": (
        "Buffered momentum",
        "Experimental",
        {
            "lookback_days": 126,
            "skip_days": 21,
            "rebalance_days": 21,
            "top_n": 10,
            "rank_buffer": 5,
            "positive_only": 0,
        },
    ),
    "regime-rotation": (
        "Regime rotation",
        "Experimental",
        {
            "symbols": "@liquid100",
            "rebalance_days": 10,
            "top_n": 8,
            "rank_buffer": 4,
            "volatility_target_pct": 20.0,
            "transition_pct": 25.0,
        },
    ),
    "market-brake": (
        "SPY trend brake",
        "Experimental",
        {
            "lookback_days": 189,
            "skip_days": 21,
            "top_n": 5,
            "rebalance_days": 10,
            "rank_buffer": 5,
            "positive_only": 1,
            "market_window": 200,
            "weak_cash_pct": 50.0,
        },
    ),
    "risk-momentum": (
        "Volatility-targeted momentum",
        "Experimental",
        {
            "lookback_days": 126,
            "skip_days": 21,
            "rebalance_days": 21,
            "top_n": 10,
            "rank_buffer": 5,
            "volatility_days": 42,
            "volatility_target_pct": 15.0,
        },
    ),
    "efficient-trend": (
        "Trend efficiency",
        "Short term",
        {"lookback_days": 20, "rebalance_days": 5, "top_n": 4, "rank_buffer": 8},
    ),
    "trend-pullback": (
        "Trend pullback",
        "Short term",
        {"lookback_days": 20, "rebalance_days": 5, "top_n": 4, "rank_buffer": 8},
    ),
    "short-ridge": (
        "Short-term ridge",
        "Short term",
        {
            "ridge_risk_pct": 0.0,
            "exit_after_days": 0,
            "switch_bps": 50.0,
            "symbols": "SPY QQQ IWM TLT GLD XLE XLF XLI XLK XLP XLU XLV XLY",
            "lookback_days": 252,
            "rebalance_days": 5,
            "top_n": 4,
        },
    ),
    "mean-reversion": (
        "Short-term reversal",
        "Experimental",
        {"lookback_days": 21, "rebalance_days": 5, "top_n": 10},
    ),
    "low-volatility": (
        "Low volatility",
        "Defensive",
        {"lookback_days": 63, "rebalance_days": 21, "top_n": 10},
    ),
    "breakout": (
        "Price breakout",
        "Trend",
        {"lookback_days": 55, "rebalance_days": 5, "top_n": 10},
    ),
    "trend-following": (
        "Trend following",
        "Trend",
        {"lookback_days": 126, "rebalance_days": 21, "top_n": 10},
    ),
    "rsi-strength": (
        "RSI strength",
        "Momentum",
        {"lookback_days": 14, "rebalance_days": 21, "top_n": 10},
    ),
    "dual-momentum": (
        "Dual momentum",
        "Trend",
        {
            "symbols": "SPY QQQ IWM EFA EEM TLT GLD",
            "lookback_days": 252,
            "skip_days": 21,
            "rebalance_days": 21,
            "top_n": 3,
        },
    ),
    "multi-horizon-trend": (
        "Three-horizon trend",
        "Experimental",
        {"symbols": "SPY TLT GLD SHY", "lookback_days": 252, "rebalance_days": 21},
    ),
    "time-series-momentum": (
        "Time-series momentum",
        "Trend",
        {"symbols": "SPY EFA EEM TLT GLD", "lookback_days": 252, "rebalance_days": 21},
    ),
    "inverse-volatility": (
        "Inverse volatility",
        "Allocation",
        {"symbols": "SPY TLT GLD", "lookback_days": 63, "rebalance_days": 21},
    ),
    "hybrid": (
        "Adaptive ensemble",
        "Experimental",
        {"lookback_days": 63, "rebalance_days": 21, "top_n": 10, "seed": 42},
    ),
    "nn-pattern": (
        "Neural patterns",
        "Experimental",
        {"lookback_days": 63, "rebalance_days": 21, "top_n": 10},
    ),
    "nn-sector-rotation": (
        "Neural sector rotation",
        "Experimental",
        {"lookback_days": 63, "rebalance_days": 21, "top_n": 10, "sector_count": 3},
    ),
    "nn-risk-adjusted": (
        "Neural risk-adjusted",
        "Experimental",
        {"lookback_days": 63, "rebalance_days": 21, "top_n": 10},
    ),
    "agentic-research": (
        "Stock discovery",
        "Experimental",
        {
            "symbols": "SPY",
            "lookback_days": 63,
            "research_interval_days": 63,
            "agent_max_researches": 4,
            "top_n": 5,
        },
    ),
}


def validate_parameters(strategy, parameters=None):
    result = {k: v for k, v in CATALOG[strategy][2].items() if k != "symbols"}
    result.update(
        {
            "commission": 1.0,
            "slippage_bps": 5.0,
            "max_position_pct": 100.0,
            "cash_reserve_pct": 0.0,
            "rebalance_tolerance_pct": 0.0,
            "seed": 42,
            "risk_free_rate": 0.0,
        }
    )
    for key, value in (parameters or {}).items():
        if key not in PARAMETERS:
            raise ValueError(f"unknown parameter: {key}")
        if value in (None, ""):
            continue
        kind, minimum, maximum = PARAMETERS[key]
        if isinstance(value, bool):
            raise ValueError(f"{key} must be numeric")
        numeric = float(value)
        if (
            not isfinite(numeric)
            or numeric < minimum
            or numeric > maximum
            or (kind is int and not numeric.is_integer())
        ):
            raise ValueError(
                f"{key} must be {'an integer ' if kind is int else ''}between {minimum} and {maximum}"
            )
        result[key] = kind(numeric)
    if strategy in ("efficient-trend", "trend-pullback") and result["lookback_days"] < 4:
        raise ValueError("Price path strategies require at least four sessions")
    if strategy == "short-ridge" and not (
        60 <= result["lookback_days"] <= 504 and result["rebalance_days"] <= 10
    ):
        raise ValueError(
            "Short-term ridge needs 60–504 training sessions and a 1–10 session horizon"
        )
    if strategy == "multi-horizon-trend" and result["lookback_days"] < 4:
        raise ValueError("Three-horizon trend needs at least four lookback sessions")
    if strategy == "moving-average" and result["short_window"] >= result["long_window"]:
        raise ValueError("moving-average requires short_window < long_window")
    for key in (
        "transition_pct",
        "market_window",
        "weak_cash_pct",
        "positive_only",
        "exit_after_days",
        "ridge_risk_pct",
        "switch_bps",
        "rank_buffer",
        "volatility_days",
        "volatility_target_pct",
    ):
        if key in result and key not in CATALOG[strategy][2]:
            raise ValueError(f"{key} is not supported by {strategy}")
    if (
        strategy in ("dual-momentum", "buffered-momentum", "risk-momentum", "market-brake")
        and result["skip_days"] >= result["lookback_days"]
    ):
        raise ValueError("skip_days must be less than lookback_days")
    if (
        strategy
        in {
            "low-volatility",
            "breakout",
            "trend-following",
            "rsi-strength",
            "inverse-volatility",
            "time-series-momentum",
        }
        and result["lookback_days"] < 2
    ):
        raise ValueError("lookback_days must be at least 2")
    return result
