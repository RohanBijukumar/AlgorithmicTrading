"""Close-only regime signals and long-only allocation targets for the next session."""

from collections import Counter
from math import sqrt
from statistics import fmean, stdev

from .simulation import adjusted_price

FUNDS = ("SPY", "TLT", "GLD")
REFERENCES = (*FUNDS, "SHY", "^VIX")


def returns(prices):
    return [b / a - 1 for a, b in zip(prices, prices[1:])]


def correlation(histories):
    """Average pair correlation via the squared norm of summed unit vectors."""
    sums = [0.0] * 20
    n = 0
    for prices in histories:
        daily = returns(prices[-21:])
        avg = fmean(daily)
        centered = [x - avg for x in daily]
        norm = sqrt(sum(x * x for x in centered))
        if norm > 1e-10:
            n += 1
            for i, x in enumerate(centered):
                sums[i] += x / norm
    return (sum(x * x for x in sums) - n) / (n * (n - 1)) if n > 1 else None


def indicators(spy, stocks, vix):
    current = spy[-1]
    eligible = [p for p in stocks.values() if len(p) >= 55]
    breadth = fmean(p[-1] > fmean(p[-50:]) for p in eligible) if eligible else None
    prior = fmean(p[-6] > fmean(p[-55:-5]) for p in eligible) if eligible else None
    return dict(
        above20=current > fmean(spy[-20:]),
        above50=current > fmean(spy[-50:]),
        above200=current > fmean(spy[-200:]),
        realized=stdev(returns(spy[-21:])) * sqrt(252),
        vix=vix,
        breadth=breadth,
        eligible=len(eligible),
        breadth_change=breadth - prior if eligible else None,
        correlation=correlation(eligible),
        drawdown=current / max(spy[-252:]) - 1,
        recovery=current / spy[-6] - 1,
    )


def classify(f):
    breadth = f["breadth"]
    stressed = (f["vix"] or 0) >= 35 or f["realized"] >= 0.35
    crowded = (f["correlation"] or 0) >= 0.60
    if stressed or (f["drawdown"] <= -0.15 and (crowded or f["recovery"] <= -0.03)):
        return "Severe stress"
    if breadth is None:
        return "Bearish"
    if (
        (not f["above200"] or f["drawdown"] <= -0.08)
        and f["recovery"] >= 0.025
        and f["breadth_change"] >= 0.10
    ):
        return "Recovery"
    if not f["above200"] and not f["above50"]:
        return "Bearish"
    if (
        not f["above200"]
        or not f["above50"]
        or breadth < 0.4
        or f["breadth_change"] <= -0.12
        or f["realized"] >= 0.22
        or (f["vix"] or 0) >= 25
        or crowded
    ):
        return "Weakening"
    if f["above20"] and breadth >= 0.60 and f["drawdown"] > -0.05:
        return "Strong bullish"
    return "Moderate bullish"


def blend(previous, regime, rate):
    # Smooth the choice of strategy, not its prices or its individual exit rules.
    result = {key: value * (1 - rate) for key, value in previous.items()}
    result[regime] = result.get(regime, 0) + rate
    result = {k: v for k, v in result.items() if v >= 0.001}
    total = sum(result.values())
    return {k: v / total for k, v in result.items()}


def allocation(mix, stocks, funds, held, params, signals):
    from .backtest import retained_leaders, volatility_scale

    weights = Counter()
    n = params["top_n"]
    for regime, portion in mix.items():
        if regime == "Severe stress":
            vol = {
                s: 1 / max(0.001, stdev(returns(funds[s][-64:])))
                for s in FUNDS
                if len(funds[s]) >= 64
            }
            for s, v in vol.items():
                weights[s] += portion * 0.5 * v / sum(vol.values())
            continue
        if regime == "Bearish":
            for s in FUNDS:
                prices = funds[s]
                if len(prices) < 253:
                    continue
                votes = sum(prices[-1] > prices[-1 - h] for h in (63, 126, 252))
                weights[s] += portion * votes / 9
                if funds["SHY"]:
                    weights["SHY"] += portion * (3 - votes) / 9
            continue
        if regime == "Recovery":
            losers = sorted((p[-1] / p[-6], s) for s, p in stocks.items() if len(p) >= 55)
            for _, s in losers[:n]:
                weights[s] += portion * 0.25 / n
            portion *= 0.75
        strong = regime == "Strong bullish"
        risk = regime in ("Weakening", "Recovery")
        length = 189 if strong else 126
        scores = []
        for s, p in stocks.items():
            if len(p) <= length:
                continue
            score = p[-22] / p[-1 - length] - 1
            if score > 0 or not (strong or risk):
                scores.append((score, s))
        leaders = retained_leaders(
            [s for _, s in sorted(scores, reverse=True)], held, n, params["rank_buffer"]
        )
        if risk:
            portion *= volatility_scale(
                [returns(stocks[s][-43:]) for s in leaders], params["volatility_target_pct"]
            )
        if strong and not signals["above200"]:
            portion *= 0.5
        for s in leaders:
            weights[s] += portion / n
    return {s: w for s, w in weights.items() if w > 0}


class RegimeRotation:
    name = "regime-rotation"
    description = "Review SPY, volatility and stock participation. Shift gradually between momentum, defensive funds and a recovery allocation. Can buy SPY, TLT, GLD and SHY outside the stock list."

    def __init__(self):
        self.mix = {}
        self.history = []
        self.skipped = 0

    def generate_orders(self, context):
        from .backtest import _emit, _weighted_orders

        p = context.parameters
        db = context.db
        day = context.current_date
        calendar = db.trading_dates(context.start, day, ["SPY"])
        if not calendar or calendar[-1] != day or (len(calendar) - 1) % p["rebalance_days"]:
            return []

        def history(symbol, limit):
            return [adjusted_price(b) for b in db.contiguous_bars(symbol, day, limit)]

        funds = {s: history(s, 253) for s in REFERENCES}
        if len(funds["SPY"]) < 200:
            self.skipped += 1
            _emit(
                context.progress,
                {
                    "type": "market_regime",
                    "date": str(day),
                    "message": f"{day} · Waiting for 200 contiguous SPY closes",
                },
            )
            return []
        stocks = {s: history(s, 190) for s in context.symbols if s not in REFERENCES}
        signals = indicators(funds["SPY"], stocks, funds["^VIX"][-1] if funds["^VIX"] else None)
        regime = classify(signals)
        self.mix = blend(self.mix, regime, p["transition_pct"] / 100)
        held = context.portfolio.state(context.portfolio_name, through=day).holdings
        weights = allocation(self.mix, stocks, funds, held, p, signals)
        invested = sum(
            min(w * (1 - p["cash_reserve_pct"] / 100), p["max_position_pct"] / 100)
            for w in weights.values()
        )
        record = dict(
            date=str(day), regime=regime, signals=signals, mix=self.mix, target_invested=invested
        )
        self.history.append(record)
        mix = ", ".join(
            f"{k} {v:.0%}" for k, v in sorted(self.mix.items(), key=lambda kv: -kv[1]) if v >= 0.01
        )
        breadth = f"{signals['breadth']:.0%}" if signals["breadth"] is not None else "unavailable"
        vix = f"{signals['vix']:.1f}" if signals["vix"] is not None else "unavailable"
        _emit(
            context.progress,
            dict(
                type="market_regime",
                date=str(day),
                message=(
                    f"{day} · {regime} · SPY {'above' if signals['above200'] else 'below or at'} 200-day average · breadth {breadth} · VIX {vix} · realized volatility {signals['realized']:.0%} · {mix} · target cash {1 - invested:.0%}"
                ),
            ),
        )
        return _weighted_orders(context, weights)
