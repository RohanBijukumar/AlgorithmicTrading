"""Short-horizon event diagnostics. Keep signals independent of outcome availability."""

import gzip
import json
import sqlite3
from collections import defaultdict
from contextlib import closing
from datetime import date
from functools import lru_cache
from pathlib import Path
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


@lru_cache(maxsize=1)
def archive():
    with gzip.open(Path(__file__).with_name("models") / "events.json.gz") as f:
        return json.load(f)


def prospective(path):
    if not path or not path.is_file():
        return [], {}, {}
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        latest = db.execute(
            "SELECT checked,errors FROM cycles ORDER BY checked DESC LIMIT 1"
        ).fetchone()
        if not latest:
            return [], {}, {}
        n, fresh = db.execute("SELECT count(*),sum(eligible) FROM observations").fetchone()
        meta = dict(
            checked=latest[0], errors=json.loads(latest[1]), observations=n, fresh=fresh or 0
        )
        minutes = defaultdict(dict)
        for s, d, m, p in db.execute("SELECT symbol,day,delay,price FROM minutes"):
            minutes[s, d][m] = p
        forward = {
            (s, d): json.loads(info)
            for s, d, info in db.execute("SELECT symbol,day,features FROM signals")
        }
        for s, d, outcome in db.execute("SELECT symbol,day,result FROM outcomes"):
            forward[s, d].update(json.loads(outcome))
        meta["locked"] = len(forward)
        return list(forward.values()), minutes, meta


def intraday(minutes, delay):
    # Fixed 10:00 exit on both paths. No interpolation or synthetic fills.
    rows = []
    for (s, d), quotes in sorted(minutes.items()):
        if s == "SPY":
            continue
        spy = minutes.get(("SPY", d), {})
        row = dict(symbol=s, day=d)
        if all(k in series for k in (0, delay, 30) for series in (quotes, spy)):
            stock = quotes[30] / quotes[delay] - 1
            row.update(
                stock1=stock,
                edge1=stock - (spy[30] / spy[delay] - 1),
                drift=quotes[delay] / quotes[0] - 1,
                entry=d,
                exit1=d,
            )
        rows.append(row)
    return rows


def delayed_entry(row, minutes, delay, h):
    """Scale adjusted entry prices by same-day minute ratios and leave exits unchanged."""
    stock_key, edge_key = f"stock{h}", f"edge{h}"
    if not delay or edge_key not in row:
        return row
    result = row.copy()
    stock = result.pop(stock_key)
    benchmark = stock - result.pop(edge_key)
    quotes = minutes.get((row["symbol"], row["entry"]), {})
    spy = minutes.get(("SPY", row["entry"]), {})
    if not all(k in series for series in (quotes, spy) for k in (0, delay)):
        result["missing"] = True
        return result
    result[stock_key] = (1 + stock) * quotes[0] / quotes[delay] - 1
    index = (1 + benchmark) * spy[0] / spy[delay] - 1
    result[edge_key] = result[stock_key] - index
    return result


def summarize(rows, h, cost):
    settled = [r for r in rows if f"edge{h}" in r]
    edge = [r[f"edge{h}"] - cost for r in settled]
    return dict(
        selected=len(rows),
        n=len(settled),
        stock=mean(r[f"stock{h}"] - cost for r in settled) if settled else None,
        excess=mean(edge) if edge else None,
        wins=mean(v > 0 for v in edge) if edge else None,
    )


def study(params, path=None):
    mode = params.get("mode", "earnings")
    if mode not in ("earnings", "language", "forward", "minute"):
        raise ValueError("Unknown event study")

    def number(key, default, lo, hi):
        v = float(params.get(key, default))
        if not lo <= v <= hi:
            raise ValueError(f"{key} outside range")
        return v

    h = int(params.get("horizon", 5))
    delay = int(params.get("delay", 5 if mode == "minute" else 0))
    window = int(params.get("window", 60))
    if h not in (1, 5) or delay not in (0, 5, 15) or window not in (20, 60):
        raise ValueError("Invalid timing")
    cost = 2 * number("bps", 10, 0, 500) / 10000
    threshold = number("beat", 0, -100, 1000) / 100
    momentum = number("momentum", 0, -100, 1000) / 100
    volatility = number("volatility", 3, 0, 100) / 100
    liquidity = number("liquidity", 100, 0, 1000000) * 1e6
    symbol = str(params.get("symbol", "")).strip().upper()
    start, end = params.get("start") or "0001-01-01", params.get("end") or "9999-12-31"
    start, end = date.fromisoformat(start).isoformat(), date.fromisoformat(end).isoformat()
    if start > end:
        raise ValueError("Start must come before end")
    meta = {}
    if mode in ("forward", "minute"):
        rows, minutes, meta = prospective(path)
        if mode == "minute":
            rows = intraday(minutes, delay)
            h = 1
        else:
            rows = [delayed_entry(r, minutes, delay, h) for r in rows]
    else:
        rows = archive()
    key = {
        "earnings": "eps",
        "language": f"model{window}",
        "forward": ("eps" if params.get("signal") == "eps" else "tone"),
    }.get(mode)
    pool = [
        r
        for r in rows
        if (not key or key in r)
        and (not symbol or r["symbol"] == symbol)
        and start <= r["day"] <= end
    ]
    if key:
        base = [r for r in pool if r[key] > (threshold if key == "eps" else 0)]
        chosen = [
            r
            for r in base
            if r["momentum"] >= momentum
            and r["volatility"] <= volatility
            and r["liquidity"] >= liquidity
        ]
    else:
        chosen = pool
        matched = {(v["symbol"], v["day"]) for v in pool if "drift" in v}
        base = [r for r in intraday(minutes, 0) if (r["symbol"], r["day"]) in matched]
    details = []
    for r in sorted(chosen, key=lambda r: (r["day"], r["symbol"]), reverse=True):
        ready = f"edge{h}" in r
        details.append(
            dict(
                day=r["day"],
                symbol=r["symbol"],
                signal=r.get(key or "drift"),
                entry=r.get("entry"),
                exit=r.get(f"exit{h}"),
                net=r[f"stock{h}"] - cost if ready else None,
                edge=r[f"edge{h}"] - cost if ready else None,
                momentum=r.get("momentum"),
                volatility=r.get("volatility"),
                liquidity=r.get("liquidity"),
                training=r.get(f"n{window}") if mode == "language" else None,
                status="settled"
                if ready
                else ("missing bar" if mode == "minute" or r.get("missing") else "pending"),
            )
        )
    return dict(
        meta=meta,
        coverage=len(pool),
        first=min((r["day"] for r in pool), default=None),
        last=max((r["day"] for r in pool), default=None),
        baseline=summarize(base, h, cost),
        result=summarize(chosen, h, cost),
        details=details,
    )
