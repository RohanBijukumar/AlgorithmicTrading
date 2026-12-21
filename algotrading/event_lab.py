"""Short-horizon event diagnostics. Keep signals independent of outcome availability."""

from statistics import mean, pstdev


def context(history, days, i):
    if i < 20:
        return None
    rows = [history.get(day) for day in days[i - 20 : i + 1]]
    if not all(rows):
        return None
    closes = [r[1] for r in rows]
    return dict(
        momentum=round(closes[-1] / closes[-6] - 1, 7),
        volatility=round(pstdev(b / a - 1 for a, b in zip(closes, closes[1:])), 7),
        liquidity=round(mean(r[2] for r in rows[1:])),
    )


def returns(history, benchmark, days, i):
    result = {}
    if i + 1 >= len(days):
        return result
    entry = days[i + 1]
    result["entry"] = entry
    for h in (1, 5):
        if i + 1 + h >= len(days):
            continue
        exit_day = days[i + 1 + h]
        if any(d not in series for series in (history, benchmark) for d in (entry, exit_day)):
            continue
        stock = history[exit_day][0] / history[entry][0] - 1
        index = benchmark[exit_day][0] / benchmark[entry][0] - 1
        result.update(
            {
                f"exit{h}": exit_day,
                f"stock{h}": round(stock, 8),
                f"edge{h}": round(stock - index, 8),
            }
        )
    return result
