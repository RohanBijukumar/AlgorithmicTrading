"""Plan bounded daily downloads from the workspace's own cache and fetch history."""

from datetime import UTC, date, datetime, timedelta

from .db import Database
from .universe import normalize_symbol

STARTERS = ("SPY", "QQQ", "TLT", "GLD")
BATCH_SIZE = 50


def daily_target(now: datetime) -> date:
    # Wait until after the US close in both standard and daylight time.
    now = now.astimezone(UTC)
    day = now.date() - timedelta(days=now.hour < 22)
    while day.weekday() >= 5:
        day -= timedelta(days=1)
    return day


def _missing_sessions(conn, selected, start, end):
    """Find gaps even if the first and last prices bracket the requested dates."""

    def sessions(symbol):
        return {
            row[0]
            for row in conn.execute(
                """SELECT trading_date FROM market_bars WHERE symbol=? AND provider='yahoo'
               AND interval='1d' AND trading_date BETWEEN ? AND ?""",
                (symbol, str(start), str(end)),
            )
        }

    # Use observed US sessions, including a second series in case SPY itself has a gap.
    reference = sessions("SPY") | sessions("QQQ")
    missing = {}
    for symbol in selected:
        dates = sessions(symbol)
        if not dates:
            missing[symbol] = start
        elif gap := reference - dates:
            missing[symbol] = date.fromisoformat(min(gap))
    return missing


def update_plan(db: Database, now: datetime, request: dict):
    """Return a per-symbol start, common end and count waiting for another batch."""
    if not isinstance(request, dict):
        raise ValueError("Expected a JSON object")
    now = now.astimezone(UTC)
    target = daily_target(now)
    selected = None
    if request:
        symbols = request.get("symbols")
        if not isinstance(symbols, list) or not 1 <= len(symbols) <= 100:
            raise ValueError("Select 1–100 symbols per update")
        if any(not isinstance(s, str) or len(s) > 32 for s in symbols):
            raise ValueError("Invalid symbol")
        if not all(isinstance(request.get(key), str) for key in ("from", "to")):
            raise ValueError("Specify both update dates")
        selected = {normalize_symbol(s) for s in symbols}
        start = date.fromisoformat(request["from"])
        end = date.fromisoformat(request["to"])
        if not 0 <= (end - start).days <= 36525:
            raise ValueError("Invalid update range")
        target = min(end, target)
        while target.weekday() >= 5:
            target -= timedelta(days=1)
        if start > target:
            return {}, target, 0
    else:
        start = date(target.year - 2, 1, 1)

    if selected and request.get("historical") is True:
        # Keep historical-only listings out of the user's active watchlist.
        with db.connect() as conn:
            conn.executemany(
                """
                INSERT OR IGNORE INTO symbols(symbol,provider_symbol,active)
                SELECT ?,replace(?,'.','-'),0 WHERE EXISTS (
                    SELECT 1 FROM cap_history WHERE symbol=?
                )
            """,
                [(s, s, s) for s in selected],
            )

    # Indexed boundary lookups avoid scanning millions of stored bars on every check.
    with db.read_snapshot() as conn:
        rows = conn.execute("""
            SELECT s.symbol,
              (SELECT trading_date FROM market_bars WHERE symbol=s.symbol
               AND provider='yahoo' AND interval='1d' ORDER BY trading_date LIMIT 1) AS first,
              (SELECT trading_date FROM market_bars WHERE symbol=s.symbol
               AND provider='yahoo' AND interval='1d' ORDER BY trading_date DESC LIMIT 1) AS last
            FROM symbols s WHERE active=1 OR s.symbol='^VIX' ORDER BY s.symbol
        """).fetchall()
        gaps = {}
        if selected:
            if request.get("historical") is True:
                for ticker in selected - {row["symbol"] for row in rows}:
                    if db.historical_symbol(ticker):
                        bounds = conn.execute(
                            """SELECT MIN(trading_date),MAX(trading_date)
                            FROM market_bars WHERE provider='yahoo' AND interval='1d' AND symbol=?""",
                            (ticker,),
                        ).fetchone()
                        rows.append({"symbol": ticker, "first": bounds[0], "last": bounds[1]})
            unknown = selected - {row["symbol"] for row in rows}
            if unknown:
                raise ValueError("Unknown or inactive symbols: " + ", ".join(sorted(unknown)))
            gaps = _missing_sessions(conn, selected, start, target)
        recent = conn.execute(
            """
            SELECT symbol, requested_start FROM provider_fetches
            WHERE provider='yahoo' AND requested_end >= ? AND fetched_at BETWEEN ? AND ?
        """,
            (target.isoformat(), (now - timedelta(hours=2)).isoformat(), now.isoformat()),
        ).fetchall()
    attempted = {}
    for row in recent:
        symbol = row["symbol"]
        attempted[symbol] = min(attempted.get(symbol, "9999"), row["requested_start"])

    pending = {}
    for row in sorted(rows, key=lambda r: r["symbol"] not in STARTERS):
        symbol = row["symbol"]
        if selected is not None and symbol not in selected:
            continue
        if selected is None and not row["last"] and symbol not in STARTERS:
            continue
        first = date.fromisoformat(row["first"]) if row["first"] else None
        last = date.fromisoformat(row["last"]) if row["last"] else None
        # Explicit requests can extend either boundary. Background work only tails
        # existing series, overlapping a week to pick up recent provider revisions.
        backfill = selected is not None and first and start < first
        if last and last >= target and not backfill and symbol not in gaps:
            continue
        if not last or backfill:
            since = start
        elif last >= target:
            since = gaps[symbol]
        else:
            since = last - timedelta(days=min(7, last.toordinal() - 1))
            since = min(since, gaps.get(symbol, since))
        if symbol in attempted and attempted[symbol] <= since.isoformat():
            continue
        pending[symbol] = since

    limit = 100 if selected else BATCH_SIZE
    batch = dict(list(pending.items())[:limit])
    return batch, target, len(pending) - len(batch)
