"""Download an isolated, lagged Yahoo market panel for short-horizon research."""

import argparse
import csv
import hashlib
import json
from datetime import UTC, date, datetime
from math import isfinite
from pathlib import Path
from tempfile import NamedTemporaryFile

from algotrading.providers import YahooChartMarketDataProvider
from algotrading.simulation import adjusted_price
from algotrading.updates import daily_target

SYMBOLS = ("SPY", "QQQ", "IWM", "TLT", "GLD", "^VIX", "^TNX")
COLUMNS = (
    "spy_5",
    "tech_spread_5",
    "small_spread_5",
    "bond_5",
    "gold_5",
    "vix_level",
    "vix_5",
    "yield_delta_5",
)
ROOT = Path("data/research/yahoo_features")
START = date(2005, 1, 1)
END = date(2025, 12, 31)


def panel(series):
    """Emit only past-session observations. Never backfill from a future close."""
    if any(series[s].keys() - series["SPY"].keys() for s in ("QQQ", "IWM", "TLT", "GLD")):
        raise ValueError("Missing SPY reference session")
    calendar = sorted(series["SPY"])
    history = []
    rows = []
    for i, day in enumerate(calendar):
        if i >= 6:
            prev, base = history[-1], history[-6]

            def ret(s):
                return prev[s] / base[s] - 1

            market = ret("SPY")
            values = (
                market,
                ret("QQQ") - market,
                ret("IWM") - market,
                ret("TLT"),
                ret("GLD"),
                prev["^VIX"],
                ret("^VIX"),
                prev["^TNX"] - base["^TNX"],
            )
            rows.append(
                dict(
                    decision=str(day),
                    as_of=str(calendar[i - 1]),
                    yield_as_of=str(
                        calendar[i - 1] if calendar[i - 1] in series["^TNX"] else calendar[i - 2]
                    ),
                    **dict(zip(COLUMNS, values, strict=True)),
                )
            )
        close = {}
        for s in SYMBOLS:
            v = series[s].get(day)
            if v is None and s == "^TNX" and i:
                v = series[s].get(calendar[i - 1])
            if v is None or not isfinite(v) or v <= 0:
                raise ValueError(f"Missing or invalid {s} observation on {day}")
            close[s] = v
        history.append(close)
    return rows


def download(end):
    provider = YahooChartMarketDataProvider()
    series = {}
    meta = {}
    for s in SYMBOLS:
        r = provider.fetch_daily(s, START, end)
        if not r.success or not r.bars:
            raise ValueError(f"{s}: {r.error_message or 'empty response'}")
        prices = {
            b.trading_date: adjusted_price(b) for b in r.bars if START <= b.trading_date <= end
        }
        if (
            len(prices) != len(r.bars)
            or (end - max(prices)).days > 5
            or (min(prices) - START).days > 5
        ):
            raise ValueError(f"Incomplete or duplicate history for {s}")
        series[s] = prices
        meta[s] = dict(
            first=str(min(prices)),
            last=str(max(prices)),
            sessions=len(prices),
            fetched=str(r.fetched_at),
        )
    rows = panel(series)
    if not rows:
        raise ValueError("Insufficient feature history")
    ROOT.mkdir(parents=True, exist_ok=True)
    path = ROOT / f"{end}.csv"
    with NamedTemporaryFile("w", dir=ROOT, delete=False, newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    Path(f.name).replace(path)
    manifest = dict(
        source="Yahoo Finance",
        series=meta,
        rows=len(rows),
        yield_carries=sum(r["as_of"] != r["yield_as_of"] for r in rows),
        sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
    )
    path.with_suffix(".json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def load(end=END):
    path = ROOT / f"{end}.csv"
    if not path.exists() or not path.with_suffix(".json").exists():
        download(end)
    meta = json.loads(path.with_suffix(".json").read_text())
    if hashlib.sha256(path.read_bytes()).hexdigest() != meta["sha256"]:
        raise ValueError("Market panel does not match its download manifest")
    data = {}
    with path.open() as f:
        for r in csv.DictReader(f):
            day = date.fromisoformat(r["decision"])
            if not r["yield_as_of"] <= r["as_of"] < r["decision"] or day in data:
                raise ValueError("Invalid feature timing")
            data[day] = tuple(float(r[k]) for k in COLUMNS)
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--through", type=date.fromisoformat, default=daily_target(datetime.now(UTC))
    )
    print(json.dumps(download(parser.parse_args().through), indent=2))
