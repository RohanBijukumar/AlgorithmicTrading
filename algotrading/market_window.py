"""Read each price series once; expose only bars at or before the simulation clock."""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from datetime import date

from .db import Database


class MarketWindow:
    def __init__(self, db: Database, symbols: list[str], end: date):
        from .nn_models import sector_for_symbol

        self.source = db
        self.sectors = {
            row["symbol"]: sector_for_symbol(row["symbol"], row["sector"])
            for row in db.list_symbols(active_only=False)
        }
        self.end = end
        self.frontier = end
        self.series = {}
        self.dates = {}
        self.calendars = {}
        self.contiguous_starts = {}
        with db.read_snapshot() as conn:
            self.listings = {
                r["symbol"]: (
                    date.fromisoformat(r["listed_on"]) if r["listed_on"] else None,
                    date.fromisoformat(r["exit_on"]) if r["exit_on"] else None,
                    r["exit_price"],
                )
                for r in conn.execute("SELECT * FROM listing_periods")
            }
            for symbol in symbols:
                self.reload(symbol)

    def __getattr__(self, name):
        return getattr(self.source, name)

    def reload(self, symbol):
        listed, exit_on, _ = self.listings.get(symbol, (None, None, None))
        bars = self.source.get_bars(symbol, listed or date.min, self.end)
        if exit_on:
            bars = [bar for bar in bars if bar.trading_date < exit_on]
        self.series[symbol] = bars
        self.dates[symbol] = [bar.trading_date for bar in bars]
        self.calendars.clear()
        self.contiguous_starts.clear()

    def contiguous_bars(self, symbol, current, limit=None):
        if current > self.frontier:
            return []
        if symbol not in self.series:
            self.reload(symbol)
        end = bisect_right(self.dates[symbol], current)
        if not end or self.dates[symbol][end - 1] != current:
            return []
        if symbol == "^VIX":
            # Index-only holidays must not introduce gaps in tradable histories.
            return self.series[symbol][end - 1 : end]
        if symbol not in self.contiguous_starts:
            sessions = self.calendars.get("reference")
            if sessions is None:
                sessions = {
                    d: i
                    for i, d in enumerate(
                        sorted({d for s, dates in self.dates.items() if s != "^VIX" for d in dates})
                    )
                }
                self.calendars["reference"] = sessions
            starts = []
            beginning = 0
            previous = None
            for i, day in enumerate(self.dates[symbol]):
                index = sessions[day]
                if previous is not None and index != previous + 1:
                    beginning = i
                starts.append(beginning)
                previous = index
            self.contiguous_starts[symbol] = starts
        start = self.contiguous_starts[symbol][end - 1]
        if limit is not None:
            start = max(start, end - limit)
        return self.series[symbol][start:end]

    def get_bars(self, symbol, start, end, **kwargs):
        if symbol not in self.series:
            self.reload(symbol)
        dates = self.dates[symbol]
        return self.series[symbol][
            bisect_left(dates, start) : bisect_right(dates, min(end, self.frontier))
        ]

    def get_bar_on_or_before(self, symbol, target_date, **kwargs):
        if symbol not in self.series:
            self.reload(symbol)
        index = bisect_right(self.dates[symbol], min(target_date, self.frontier)) - 1
        return self.series[symbol][index] if index >= 0 else None

    def trading_dates(self, start, end, symbols=None, **kwargs):
        key = tuple(sorted(symbols or self.series))
        if key not in self.calendars:
            for symbol in key:
                if symbol not in self.series:
                    self.reload(symbol)
            self.calendars[key] = sorted({d for s in key for d in self.dates[s]})
        dates = self.calendars[key]
        return dates[bisect_left(dates, start) : bisect_right(dates, min(end, self.frontier))]
