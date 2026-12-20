"""Cross-sectional ridge fitted from scratch at every decision close."""

from math import fsum

from .simulation import adjusted_price

FEATURE_DAYS = 20


def features(bars, i):
    # Ratios cancel common price rebasing. No subsequent observations or metadata.
    bar = bars[i]
    price = adjusted_price(bar)
    return (
        *(price / adjusted_price(bars[i - lag]) - 1 for lag in (1, 5, 20)),
        bar.close / bar.open - 1,
        (bar.high - bar.low) / bar.close,
    )


def opening(bar):
    return bar.open * adjusted_price(bar) / bar.close


def fit(rows):
    """Solve centered ridge normal equations. Scale solely on training observations."""
    xs, ys = zip(*rows)
    columns = list(zip(*xs))
    n = len(ys)
    means = [fsum(c) / n for c in columns]
    scales = [max(1e-8, (fsum((x - m) ** 2 for x in c) / n) ** 0.5) for c, m in zip(columns, means)]
    z = [[(x - m) / s for x in c] for c, m, s in zip(columns, means, scales)]
    # Positive penalty of one per observation keeps the system positive definite.
    matrix = [[fsum(a * b for a, b in zip(u, v)) for v in [*z, ys]] for u in z]
    for i, row in enumerate(matrix):
        row[i] += n
    for i, row in enumerate(matrix):
        pivot = row[i]
        row[:] = [x / pivot for x in row]
        for j, other in enumerate(matrix):
            if i != j:
                other[:] = [x - other[i] * y for x, y in zip(other, row)]
    return tuple(row[-1] / s for row, s in zip(matrix, scales))


def forecast(histories, day, lookback, horizon):
    """Only use contiguous histories ending today. Leave today's open out of labels."""
    size = lookback + FEATURE_DAYS + horizon + 2
    panel = {
        s: b[-size:] for s, b in histories.items() if len(b) >= size and b[-1].trading_date == day
    }
    if len(panel) < 2:
        return {}, None
    dates = [b.trading_date for b in next(iter(panel.values()))]
    if any(a >= b for a, b in zip(dates, dates[1:])) or any(
        [bar.trading_date for bar in bars] != dates for bars in panel.values()
    ):
        raise ValueError("Ridge requires aligned, strictly chronological sessions")
    rows = []
    # Non-overlapping open-to-open labels. Newest exit is yesterday.
    for i in range(size - horizon - 3, FEATURE_DAYS - 1, -horizon):
        outcomes = [opening(b[i + 1 + horizon]) / opening(b[i + 1]) - 1 for b in panel.values()]
        center = fsum(outcomes) / len(outcomes)
        rows.extend((features(b, i), y - center) for b, y in zip(panel.values(), outcomes))
    weights = fit(rows)
    scores = {
        s: fsum(w * x for w, x in zip(weights, features(b, size - 1))) for s, b in panel.items()
    }
    return scores, dict(
        decision=str(day),
        last_label=str(max(b[-2].trading_date for b in panel.values())),
        rows=len(rows),
        coefficients=weights,
    )
