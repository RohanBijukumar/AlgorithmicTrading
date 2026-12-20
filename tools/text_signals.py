"""Aggregate title signals locally. No pretrained models, votes or post bodies."""

import csv
import hashlib
import io
import json
import re
import shutil
import urllib.request
from collections import Counter, defaultdict
from datetime import UTC, date, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZipFile

from algotrading.db import Database

ROOT = Path("data/research/text")
OUT = Path("docs/sentiment")
SOURCES = {
    "miguelaenlle": "massive-stock-news-analysis-db-for-nlpbacktests",
    "gpreda": "reddit-wallstreetsbets-posts",
}
POS = set(
    "beat beats beating better bullish bull outperforms outperform upgraded upgrades upgrade raised raises higher growth grows profit profits profitable record rally rallies rebound rebounds gain gains strong stronger jump jumps surge surges soared soars positive wins win approval approved buy buys buyback dividend upside undervalued long calls moon tendies rocket squeeze".split()
)
NEG = set(
    "miss missed misses worse bearish bear underperform underperforms downgraded downgrades downgrade lowered lowers lower cut cuts loss losses decline declines falling falls fell drop drops plunge plunges weak weaker warning warns negative slumps crash crashes sell sells downside overpriced overvalued short puts fraud probe lawsuit lawsuits bankruptcy recall recalls dilution default".split()
)
AMBIGUOUS = set(
    "ALL ONE NOW ARE CAN ANY FOR THE NEW CEO SEC USA ETF GDP DD YOLO RAM BIG LOW HIGH GOOD LOVE IT BUY SELL HOLD PUT CALL TAX HAS RIP IMO WOW TOP OUT DAY WAY TOO END RUN MAX PRO PLAY OPEN LIFE FREE HOT SAFE FUN BRO GOLD OIL BANK LONG SHORT LIVE NEXT REAL GO UP MOON RED CAR LAND PAY".split()
)


def sentiment(title):
    words = re.findall("[a-z]+", title.lower())
    value = 0
    for i, w in enumerate(words):
        direction = int(w in POS) - int(w in NEG)
        if any(t in {"not", "no", "never", "without"} for t in words[max(0, i - 2) : i]):
            direction *= -1
        value += direction
    value += int("🚀" in title) - int("📉" in title)
    return (value > 0) - (value < 0)


def mention(title, symbols):
    matches = set()
    for token in re.findall(r"(?<![\w])\$?[A-Za-z]{1,5}(?![\w])", title):
        s = token.lstrip("$").upper()
        if s in symbols and (
            token.startswith("$") or (token.isupper() and len(s) >= 3 and s not in AMBIGUOUS)
        ):
            matches.add(s)
    return next(iter(matches)) if len(matches) == 1 else None


def archive(owner):
    path = ROOT / f"{owner}.zip"
    if not path.exists():
        url = f"https://www.kaggle.com/api/v1/datasets/download/{owner}/{SOURCES[owner]}"
        with (
            urllib.request.urlopen(url, timeout=90) as res,
            NamedTemporaryFile(dir=ROOT, delete=False) as f,
        ):
            shutil.copyfileobj(res, f)
        with ZipFile(f.name) as z:
            if z.testzip():
                raise ValueError("Corrupt title archive")
        Path(f.name).replace(path)
    return path


def read(path, member):
    with ZipFile(path) as z, z.open(member + ".csv") as f:
        yield from csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig", errors="replace"))


def fingerprint(title):
    return hashlib.blake2b(" ".join(title.casefold().split()).encode(), digest_size=16).digest()


def main():
    ROOT.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    symbols = {
        r["symbol"]
        for r in Database(Path("data/research/snapshot.db")).list_symbols(active_only=False)
    }
    counts = defaultdict(Counter)
    stats = {}
    paths = {name: archive(name) for name in SOURCES}
    for source, member in [
        ("news", "raw_analyst_ratings"),
        ("partner", "raw_partner_headlines"),
        ("forum", "reddit_wsb"),
    ]:
        seen = {}
        total = 0
        for row in read(paths["gpreda" if source == "forum" else "miguelaenlle"], member):
            total += 1
            if source == "forum":
                title = row["title"].strip()
                day = datetime.fromtimestamp(float(row["created"]), tz=UTC).date().isoformat()
                s = mention(title, symbols)
                if not s:
                    continue
            else:
                day = row["date"][:10]
                title = row["headline"].strip()
                s = row["stock"].strip().upper()
            if not title or not ("2009-01-01" <= day < "2022-01-01"):
                continue
            key = fingerprint(day + " " + title)
            if key in seen:
                if seen[key] and seen[key][1] != s:
                    seen[key] = None
            else:
                seen[key] = (day, s, sentiment(title)) if s in symbols else None
        stats[source] = dict(raw=total, retained=0)
        for item in seen.values():
            if item:
                day, s, score = item
                counts[(source, date.fromisoformat(day), s)][score] += 1
                stats[source]["retained"] += 1
        del seen
        print(source, stats[source], flush=True)
    with (ROOT / "daily.csv").open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["source", "day", "symbol", "positive", "negative", "neutral"])
        for key, c in sorted(counts.items()):
            writer.writerow([*key, c[1], c[-1], c[0]])
    for name, path in paths.items():
        with path.open("rb") as f:
            stats[name] = hashlib.file_digest(f, "sha256").hexdigest()
    (OUT / "coverage.json").write_text(json.dumps(stats, indent=2) + "\n")


if __name__ == "__main__":
    main()
