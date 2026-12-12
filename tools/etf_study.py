"""Continuous asset allocation diagnostics. Supplementary ETFs stay in a separate DB."""

from concurrent.futures import ProcessPoolExecutor
from datetime import date
from itertools import product

import numpy as np

from algotrading.backtest import _weighted_orders
from algotrading.simulation import adjusted_price
from tools.rank_study import CACHE, write
from tools.robustness import SEEDS, Database, MarketWindow, RecentDB, replay
from tools.robustness_report import stats

BASKETS = {
    "core": "SPY TLT GLD",
    "intermediate": "SPY IEF GLD",
    "global": "SPY EFA EEM IEF TIP GLD",
    "sector": "XLE XLF XLI XLB XLP XLV XLK XLY XLU",
}
VARIANTS = ("equal", "inverse", "risk-share", "trend", "risk-share-trend", "breadth")


class SupplementalDB(RecentDB):
    def get_bars(self, symbol, start, end, **kwargs):
        if symbol in ("SHY", "TIP", "IEF"):
            return Database(CACHE / "extra.db").get_bars(
                symbol, max(start, self.lower), end, **kwargs
            )
        return super().get_bars(symbol, start, end, **kwargs)


def equal_risk(cov):
    """Solve x_i (Cx)_i = 1 via cyclic coordinate descent, then normalize."""
    diag = np.diag(cov)
    if not np.isfinite(cov).all() or (diag <= 0).any():
        raise ValueError("positive variance required")
    x = 1 / np.sqrt(diag)
    for _ in range(100):
        for i in range(len(x)):
            cross = cov[i] @ x - diag[i] * x[i]
            x[i] = (np.sqrt(cross * cross + 4 * diag[i]) - cross) / (2 * diag[i])
        if max(abs(x * (cov @ x) - 1)) < 1e-7:
            return x / x.sum()
    raise ArithmeticError("risk weights did not converge")


def weights(prices, method, window):
    r = prices[-window:] / prices[-window - 1 : -1] - 1
    if method.startswith("risk-share"):
        cov = np.atleast_2d(np.cov(r.T))
        cov = 0.75 * cov + 0.25 * np.diag(np.diag(cov)) + np.eye(len(cov)) * 1e-10
        w = equal_risk(cov)
    elif method in ("inverse", "breadth"):
        w = 1 / np.maximum(r.std(0, ddof=1), 0.001)
    else:
        w = np.ones(prices.shape[1])
    w = w / w.sum()
    if "trend" in method or method == "breadth":
        votes = np.mean([prices[-1] > prices[-1 - n] for n in (63, 126, 252)], 0)
        w = w * (votes if method != "breadth" else votes.mean())
    return w


class Allocation:
    def __init__(self, method, window, cadence, offset=0):
        self.method, self.window, self.cadence, self.offset = method, window, cadence, offset
        self.step = -1

    def generate_orders(self, c):
        self.step += 1
        if (self.step - self.offset) % self.cadence:
            return []
        arrays = [c.db.contiguous_bars(s, c.current_date)[-253:] for s in c.symbols]
        if any(len(a) < 253 for a in arrays):
            raise ValueError("incomplete ETF return history")
        prices = np.array([[adjusted_price(b) for b in a] for a in arrays]).T
        w = weights(prices, self.method, self.window)
        target = dict(zip(c.symbols, w, strict=True))
        if 1 - w.sum() > 1e-6:
            target["SHY"] = 1 - w.sum()
        return _weighted_orders(c, target)


def test_basket(name):
    symbols = BASKETS[name].split()
    window = MarketWindow(SupplementalDB(2007), symbols + ["SHY", "SPY"], date(2025, 12, 31))
    days = window.trading_dates(date(2007, 1, 1), date(2025, 12, 31), ["SPY"])
    for symbol in [*symbols, "SHY"]:
        assert window.trading_dates(days[0], days[-1], [symbol]) == days, symbol
    records = []
    for method in VARIANTS:
        for length, cadence in product(
            ((63,) if method in ("equal", "trend") else (21, 63, 126)), (21, 42)
        ):
            cases = [("base", 42, 0)]
            if (length, cadence) == (63, 21):
                cases += [("cost", 42, 0), ("delay", 42, 0), ("base", 42, 7), ("base", 42, 14)]
                cases += [("friction", s, 0) for s in SEEDS]
            for case, seed, offset in cases:
                row = replay(
                    window,
                    days,
                    symbols,
                    "equal-weight",
                    case,
                    seed,
                    {},
                    strategy_override=Allocation(method, length, cadence, offset),
                )
                out = stats([row], 19)
                years = {}
                for y, day in enumerate(days):
                    years[day.year] = row["values"][y]
                later = (years[2025] / years[2019]) ** (1 / 6) - 1
                records.append(
                    dict(
                        basket=name,
                        method=method,
                        window=length,
                        cadence=cadence,
                        offset=offset,
                        case=case,
                        seed=seed,
                        **out,
                        later=later,
                        stale=row["stale"],
                        trades=row["trades"],
                    )
                )
    print(name, len(records), flush=True)
    return records


if __name__ == "__main__":
    with ProcessPoolExecutor(max_workers=4) as pool:
        write("allocation.csv", [r for rows in pool.map(test_basket, BASKETS) for r in rows])
