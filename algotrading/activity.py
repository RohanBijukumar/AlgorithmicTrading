"""Fixed baskets from a common window of daily Yahoo prices and volumes."""

from datetime import timedelta

SESSIONS = 30


def activity_window(db, start):
    # A bounded range lets SQLite use the existing (symbol, trading_date) index.
    if start.toordinal() <= 60:
        raise ValueError("Choose a later start date for a 30-session ranking.")
    first = start - timedelta(days=60)
    with db.read_snapshot() as conn:
        candidates = {
            row["symbol"]: row["listed_on"]
            for row in conn.execute(
                """SELECT symbol, listed_on FROM symbols LEFT JOIN listing_periods USING(symbol)
                   WHERE asset_type='equity' AND (active=1 OR listing_periods.symbol IS NOT NULL)
                   AND (listed_on IS NULL OR listed_on < ?)
                   AND (exit_on IS NULL OR exit_on > ?) ORDER BY symbol""",
                (str(start), str(start)),
            )
        }
        sessions = set()
        history = {}
        for symbol in [*candidates, "SPY"]:
            rows = conn.execute(
                """SELECT trading_date, close, volume FROM market_bars
                   WHERE symbol=? AND trading_date>=? AND trading_date<?
                   AND provider='yahoo' AND interval='1d'""",
                (symbol, max(str(first), candidates.get(symbol) or ""), str(start)),
            )
            series = {day: (close, volume) for day, close, volume in rows}
            sessions.update(series)
            if symbol in candidates:
                history[symbol] = series
    days = sorted(sessions)[-SESSIONS:]
    return first, days, history


def activity_downloads(db, start):
    first, days, history = activity_window(db, start)
    required = set(days)
    missing = [
        symbol
        for symbol, series in history.items()
        if len(days) < SESSIONS
        or days[-1] < str(start - timedelta(days=7))
        or not required.issubset(series)
    ]
    return {"symbols": missing, "from": str(first), "to": str(start - timedelta(days=1))}


def rank_activity(db, start, kind, count):
    if count < 1:
        raise ValueError("Ranking size must be a positive integer.")
    _, days, history = activity_window(db, start)
    if len(days) < SESSIONS or days[-1] < str(start - timedelta(days=7)):
        raise ValueError(
            "Need 30 recent trading sessions before the start date. Check Yahoo price coverage."
        )
    scores = []
    for symbol, series in history.items():
        if not all(day in series for day in days):
            continue
        bars = [series[day] for day in days]
        if any(close <= 0 or volume < 0 for close, volume in bars):
            continue
        total = sum(close * volume if kind == "liquid" else volume for close, volume in bars)
        if total > 0:
            scores.append((symbol, total / SESSIONS))
    selector = f"@{kind}{count}"
    if len(scores) < count:
        raise ValueError(
            f"{selector} needs {count} stocks but only {len(scores)} of {len(history)} qualify with 30 sessions before {start}."
        )
    scores.sort(key=lambda item: (-item[1], item[0]))
    metric = "dollar volume" if kind == "liquid" else "share volume"
    return [symbol for symbol, _ in scores[:count]], {
        "selector": selector,
        "as_of": days[-1],
        "from": days[0],
        "source": "Yahoo Finance",
        "metric": metric,
        "sessions": SESSIONS,
        "eligible": len(scores),
        "candidates": len(history),
    }
