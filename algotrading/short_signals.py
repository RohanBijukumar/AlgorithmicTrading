"""Relative scores calculated only from the supplied trailing closes."""

from math import fsum, sqrt


def threshold_leaders(scores, held, count, hurdle_bps):
    """Require an outsider to beat an incumbent by the forecast hurdle."""
    hurdle = hurdle_bps / 10000

    def priority(symbol):
        keep = symbol in held
        return (-(scores[symbol] + hurdle * keep), not keep if hurdle else False, symbol)

    return sorted(scores, key=priority)[:count]


def path_scores(prices):
    """Return signed path efficiency, a pullback score and negative realized volatility."""
    changes = [b - a for a, b in zip(prices, prices[1:])]
    length = fsum(map(abs, changes))
    efficiency = (prices[-1] - prices[0]) / length if length else 0.0
    returns = [delta / price for delta, price in zip(changes, prices)]
    avg = fsum(returns) / len(returns)
    vol = sqrt(fsum((r - avg) ** 2 for r in returns) / len(returns))
    # Prefer earlier strength followed by recent weakness, scaled by daily volatility.
    pullback = ((prices[-4] / prices[0] - 1) - (prices[-1] / prices[-4] - 1)) / max(vol, 0.005)
    return efficiency, pullback, -vol
