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


def update_plan(db: Database, now: datetime, request: dict):
    """Return a per-symbol start, common end and count waiting for another batch."""
    target = daily_target(now)
    selected = None
    if request:
        symbols = request.get("symbols")
        if not isinstance(symbols, list) or not 1 <= len(symbols) <= 100:
            raise ValueError("Select 1–100 symbols per update")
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

    # Indexed boundary lookups avoid scanning millions of stored bars on every check.
    with db.connect() as conn:
        rows = conn.execute("""
            SELECT s.symbol,
              (SELECT trading_date FROM market_bars WHERE symbol=s.symbol
               AND provider='yahoo' AND interval='1d' ORDER BY trading_date LIMIT 1) AS first,
              (SELECT trading_date FROM market_bars WHERE symbol=s.symbol
               AND provider='yahoo' AND interval='1d' ORDER BY trading_date DESC LIMIT 1) AS last
            FROM symbols s WHERE active=1 ORDER BY s.symbol
        """).fetchall()
        recent = conn.execute(
            """
            SELECT symbol, requested_start FROM provider_fetches
            WHERE provider='yahoo' AND requested_end >= ? AND fetched_at >= ?
        """,
            (target.isoformat(), (now - timedelta(hours=2)).isoformat()),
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
        if last and last >= target and not backfill:
            continue
        since = start if not last or backfill else last - timedelta(days=7)
        if symbol in attempted and (not backfill or attempted[symbol] <= since.isoformat()):
            continue
        pending[symbol] = since

    limit = 100 if selected else BATCH_SIZE
    batch = dict(list(pending.items())[:limit])
    return batch, target, len(pending) - len(batch)
