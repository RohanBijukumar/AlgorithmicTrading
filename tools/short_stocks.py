"""Follow-up on trailing liquidity selections. Keep accounts across January refreshes."""

import csv
from concurrent.futures import ProcessPoolExecutor
from datetime import date

from algotrading.activity import rank_activity
from algotrading.market_window import MarketWindow
from tools.robustness import RecentDB
from tools.short_study import END, OUT, START, cases, replay


class StockWindow(MarketWindow):
    def contiguous_bars(self, symbol, current, limit=None):
        # Longest fit uses 252 + 20 + 10 + 2 observations.
        return super().contiguous_bars(symbol, current, limit or 284)


def batch(configs, costs_only=False):
    db = RecentDB(2007)
    baskets = {y: rank_activity(db, date(y, 1, 1), "liquid", 100)[0] for y in range(2007, 2026)}
    w = StockWindow(db, sorted(set().union(*baskets.values(), {"SPY"})), END)
    days = w.trading_dates(START, END, ["SPY"])
    rows = []
    for case in configs:
        rows.extend(replay(case, (w, days, baskets), costs_only))
        print(case, flush=True)
    return rows


if __name__ == "__main__":
    import sys

    if "--costs-only" in sys.argv:
        results = batch(
            [
                ("short-ridge", 5, 252),
                ("market-brake", 5, 20),
                ("risk-momentum", 5, 20),
                ("equal-weight", 21, 0),
            ],
            True,
        )
        with OUT.with_name("costs.csv").open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=results[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(results)
        sys.exit(0)

    configs = [c for c in cases() if c[1] in (5, 10, 21) and c[2] != 63]
    with ProcessPoolExecutor(max_workers=2) as pool:
        blocks = list(pool.map(batch, [configs[::2], configs[1::2]]))
    with OUT.with_name("stocks.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=blocks[0][0], lineterminator="\n")
        writer.writeheader()
        for block in blocks:
            writer.writerows(block)
