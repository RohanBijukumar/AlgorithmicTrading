"""Bulk, timestamped Nasdaq market-cap snapshots; no hand-ranked fallback."""

from __future__ import annotations

import json
import math
import re
import ssl
import urllib.request
from datetime import date, datetime, timedelta

from .db import to_yahoo_symbol, utc_now

URL = "https://api.nasdaq.com/api/screener/stocks?tableonly=true&limit=10000&download=true"
EXCLUDED = {"BK", "PARA"}  # Previously removed at the user's request.
ALTERNATE_CLASSES = {"GOOG": "GOOGL", "BRK.A": "BRK.B", "FOX": "FOXA", "NWS": "NWSA"}


def parse_screener(payload):
    data = payload.get("data") or {}
    rows = data.get("rows")
    if not isinstance(rows, list) or not rows:
        raise ValueError("Nasdaq returned no screener rows")
    stocks = {}
    for row in rows:
        symbol = str(row.get("symbol", "")).strip().upper().replace("/", ".")
        name = str(row.get("name", "")).strip()
        if not re.fullmatch(r"[A-Z]{1,6}(?:\.[A-Z])?", symbol) or symbol in EXCLUDED:
            continue
        if re.search(
            r"\b(warrants?|rights?|units?|preferred|debentures?|notes?|ETF|ETN|fund)\b", name, re.I
        ):
            continue
        try:
            cap = float(str(row.get("marketCap", "")).replace(",", "").replace("$", ""))
        except ValueError:
            continue
        if not math.isfinite(cap) or cap <= 0:
            continue
        stocks[symbol] = {
            "symbol": symbol,
            "name": name,
            "market_cap": cap,
            "sector": str(row.get("sector", "")),
            "currency": "USD",
        }
    if not stocks:
        raise ValueError("Nasdaq returned no usable positive market caps")
    return sorted(stocks.values(), key=lambda row: (-row["market_cap"], row["symbol"]))


class MarketCapService:
    def __init__(self, db):
        self.db = db

    def refresh(self, payload=None):
        if payload is None:
            request = urllib.request.Request(
                URL, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
            )
            context = ssl.create_default_context()
            try:
                import certifi

                context.load_verify_locations(certifi.where())
            except ImportError:
                pass
            with urllib.request.urlopen(request, timeout=20, context=context) as response:
                payload = json.loads(response.read(8_000_001))
        stocks = parse_screener(payload)
        self.db.initialize()
        fetched = utc_now().isoformat()
        with self.db.transaction():
            with self.db.connect() as conn:
                if not conn.execute(
                    "SELECT 1 FROM cap_history WHERE as_of=? LIMIT 1", (fetched[:10],)
                ).fetchone():
                    conn.executemany(
                        "INSERT INTO cap_history VALUES (?, ?, ?, 'Nasdaq retrieval')",
                        [(fetched[:10], r["symbol"], r["market_cap"]) for r in stocks],
                    )
                conn.execute("DELETE FROM market_cap_snapshot")
                conn.executemany(
                    "INSERT INTO market_cap_snapshot(symbol, asset_name, market_cap, sector, fetched_at, provider_as_of) VALUES (?, ?, ?, ?, ?, ?)",
                    [
                        (
                            r["symbol"],
                            r["name"],
                            r["market_cap"],
                            r["sector"],
                            fetched,
                            str(payload["data"].get("asOf") or "unknown"),
                        )
                        for r in stocks
                    ],
                )
        return self.status()

    def status(self):
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS companies, MAX(fetched_at) AS fetched_at, MAX(provider_as_of) AS provider_as_of FROM market_cap_snapshot"
            ).fetchone()
        return {
            **dict(row),
            "provider": "Nasdaq screener",
            "currency": "USD",
            "scope": "US-listed common shares and ADRs; not worldwide exchange coverage",
        }

    def ensure_current(self):
        status = self.status()
        if not status["fetched_at"] or utc_now() - datetime.fromisoformat(
            status["fetched_at"]
        ) > timedelta(hours=24):
            try:
                self.refresh()
            except Exception as error:
                raise ValueError(
                    "Current market caps unavailable. Run 'market cap-refresh' with internet access; stale/static rankings are not used."
                ) from error

    def ranked(self, count, active_only=True):
        if type(count) is not int or count <= 0:
            raise ValueError("@topN requires a positive integer")
        self.ensure_current()
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT c.* FROM market_cap_snapshot c "
                + (
                    "JOIN symbols s ON s.symbol=c.symbol WHERE s.active=1 AND s.asset_type='equity' "
                    if active_only
                    else ""
                )
                + "ORDER BY c.market_cap DESC, c.symbol"
            ).fetchall()
        eligible = {r["symbol"] for r in rows}
        rows = [dict(r) for r in rows if ALTERNATE_CLASSES.get(r["symbol"]) not in eligible]
        if active_only and count > len(rows):
            raise ValueError(
                f"@top{count} requested, but only {len(rows)} active companies have current caps. Use 'market expand --count {count}' first."
            )
        return rows[:count]

    def expand(self, count=1500):
        rows = self.ranked(count, active_only=False)
        added = 0
        with self.db.transaction():
            with self.db.connect() as conn:
                for row in rows:
                    cursor = conn.execute(
                        "INSERT OR IGNORE INTO symbols(symbol,provider_symbol,asset_name,asset_type,active,sector) VALUES (?,?,?,'equity',1,?)",
                        (
                            row["symbol"],
                            to_yahoo_symbol(row["symbol"]),
                            row["asset_name"],
                            row["sector"],
                        ),
                    )
                    added += cursor.rowcount
                    conn.execute(
                        "UPDATE symbols SET sector=? WHERE symbol=? AND (sector IS NULL OR sector='')",
                        (row["sector"], row["symbol"]),
                    )
        return {
            "added": added,
            "active": len(self.db.list_symbols()),
            "requested": count,
            "ranked_available": len(rows),
            **self.status(),
        }

    def import_history(self, payload):
        """Load complete, dated equity cross-sections and optional listing events."""
        if not isinstance(payload, dict):
            raise ValueError("Expected a historical ranking object")
        source = payload.get("source")
        if not isinstance(source, str) or not source.strip() or len(source) > 200:
            raise ValueError("Include a source for the historical rankings")
        snapshots = payload.get("snapshots", {})
        listings = payload.get("listings", {})
        if (
            not isinstance(snapshots, dict)
            or not isinstance(listings, dict)
            or not (snapshots or listings)
        ):
            raise ValueError("Supply snapshots or listings")

        def ticker(value):
            if not isinstance(value, str) or not re.fullmatch(r"[A-Z0-9][A-Z0-9.-]{0,30}", value):
                raise ValueError("Use uppercase stock tickers")
            return value

        def amount(value, minimum):
            if type(value) not in (int, float) or not math.isfinite(value) or value < minimum:
                raise ValueError("Invalid USD amount in historical data")
            return value

        self.db.initialize()
        with self.db.transaction() as conn:
            for day, caps in snapshots.items():
                if str(date.fromisoformat(day)) != day or not isinstance(caps, dict) or not caps:
                    raise ValueError("Each date needs a complete market-cap snapshot")
                rows = [(day, ticker(s), amount(v, 0.01), source) for s, v in caps.items()]
                conn.execute("DELETE FROM cap_history WHERE as_of=?", (day,))
                conn.executemany("INSERT INTO cap_history VALUES (?,?,?,?)", rows)
            for symbol, event in listings.items():
                ticker(symbol)
                if not isinstance(event, dict):
                    raise ValueError("Invalid listing dates")
                listed = event.get("listed_on")
                exit_on = event.get("exit_on")
                if not listed and not exit_on:
                    raise ValueError("Specify listed_on or exit_on")
                for day in (listed, exit_on):
                    if day is not None and str(date.fromisoformat(day)) != day:
                        raise ValueError("Use ISO listing dates")
                if listed and exit_on and listed >= exit_on:
                    raise ValueError("Exit must follow listing")
                price = event.get("exit_price")
                if exit_on:
                    price = amount(price, 0)
                elif price is not None:
                    raise ValueError("Exit price requires an exit date")
                conn.execute(
                    "INSERT OR REPLACE INTO listing_periods VALUES (?,?,?,?)",
                    (symbol, listed, exit_on, price),
                )
            for s in set(listings).union(*[set(caps) for caps in snapshots.values()]):
                conn.execute(
                    "INSERT OR IGNORE INTO symbols(symbol,provider_symbol,active) VALUES (?,?,0)",
                    (s, to_yahoo_symbol(s)),
                )
        return {"snapshots": len(snapshots), "listings": len(listings)}

    def history_dates(self):
        with self.db.connect() as conn:
            return [
                dict(r)
                for r in conn.execute(
                    "SELECT as_of, source, count(*) AS companies FROM cap_history GROUP BY as_of ORDER BY as_of DESC"
                )
            ]

    def historical(self, count, start):
        if count <= 0:
            raise ValueError("@topN requires a positive integer")
        with self.db.read_snapshot() as conn:
            day = conn.execute(
                "SELECT MAX(as_of) FROM cap_history WHERE as_of<=?", (str(start),)
            ).fetchone()[0]
            if not day or (start - date.fromisoformat(day)).days > 7:
                raise ValueError(
                    f"No market-cap snapshot within 7 days on or before {start}. Import dated rankings or choose another start date."
                )
            rows = conn.execute(
                """
                SELECT h.* FROM cap_history h
                LEFT JOIN listing_periods l USING(symbol)
                LEFT JOIN symbols s USING(symbol)
                WHERE as_of=? AND (listed_on IS NULL OR listed_on<=?)
                  AND (exit_on IS NULL OR exit_on>?) AND coalesce(s.asset_type,'equity')='equity'
                ORDER BY market_cap DESC, h.symbol
            """,
                (day, str(start), str(start)),
            ).fetchall()
        eligible = {r["symbol"] for r in rows}
        selected = [r for r in rows if ALTERNATE_CLASSES.get(r["symbol"]) not in eligible][:count]
        if len(selected) < count:
            raise ValueError(
                f"@top{count} requested but the {day} snapshot has only {len(selected)} eligible companies."
            )
        return [r["symbol"] for r in selected], {
            "as_of": day,
            "source": selected[0]["source"],
            "selector": f"@top{count}",
        }
