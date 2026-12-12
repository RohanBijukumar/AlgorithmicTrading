"""Compare a frozen partial-year basket with a single Yahoo response per ticker."""

from datetime import date
from time import sleep

from algotrading.db import Database
from algotrading.market import MarketService
from algotrading.providers import YahooChartMarketDataProvider
from algotrading.simulation import adjusted_price
from tools.rank_study import CACHE, universe, write

START = date(2024, 11, 4)
END = date(2026, 12, 11)


def refresh():
    baseline, days, stocks = universe(2026)
    db = Database(CACHE / "quotes.db")
    db.initialize()
    service = MarketService(db, YahooChartMarketDataProvider())
    records = []
    for s in [*stocks, "SPY"]:
        if not db.get_coverage(s):
            service.sync([s], START, END, continue_on_error=True)
            if "429" in str(service.errors):
                raise RuntimeError("Rate limited, resume later")
            sleep(0.4)
        old = {b.trading_date: b for b in baseline.get_bars(s, days[0], END)}
        new = {b.trading_date: b for b in db.get_bars(s, days[0], END)}
        shared = sorted(new.keys() & old.keys())
        ratios = [adjusted_price(old[d]) / adjusted_price(new[d]) for d in shared]
        difference = max((abs(a / b - 1) for a, b in zip(ratios, ratios[1:])), default=None)
        records.append(
            dict(
                symbol=s,
                previous=len(old),
                fresh=len(new),
                overlap=len(shared),
                max_ratio_jump=difference,
            )
        )
        print(s, len(old), len(new), difference, flush=True)
    write("quote-audit.csv", records)


if __name__ == "__main__":
    refresh()
