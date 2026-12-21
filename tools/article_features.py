"""Extract signed events from text, retaining no verbatim content in research results."""

import csv
import hashlib
import json
import re
from collections import Counter
from urllib.parse import urlsplit

from algotrading.db import Database
from tools.text_signals import OUT as TEXT_OUT
from tools.text_signals import ROOT, fingerprint, read, sentiment

CACHE = ROOT.parent / "articles"
OUT = TEXT_OUT.parent / "articles"
PRICE = r"\(?-?\$?-?\d{1,3}\.\d{1,3}\)?"
EPS = re.compile(
    rf"\b(?:eps|earnings per share)\s*(?:of|was|were|:)?\s*({PRICE})\s*(?:,?\s*(?:beats?|miss(?:ed|es)?|vs\.?|versus|compared (?:with|to)))\s*(?:the |analyst[s’']* |consensus |estimate[s]? |of )*({PRICE})(?![\d%])",
    re.I,
)
GUIDE = re.compile(
    r"\b(rais(?:e|es|ed|ing)|lift(?:s|ed)?|boost(?:s|ed)?|increase[ds]?|lower(?:s|ed)?|cut[s]?|slash(?:es|ed)?|reduce[ds]?)\b(?:\s+[\w’'&.-]+){0,7}\s+(guidance|outlook|forecast)\b",
    re.I,
)
FUTURE = re.compile(
    r"\b(?:sees|guidance|outlook|forecasts?|expects?|predicts?|targets?|projected|estimates? for)\b",
    re.I,
)
TOPICS = [
    re.compile(r, re.I)
    for r in (
        r"\b(?:earnings|eps|profits?|sales|revenue)\b",
        r"\b(?:lawsuit|regulator|probe|fine|antitrust|fraud)\b",
        r"\b(?:merger|acquisition|acquire|takeover|buyout)\b",
        r"\b(?:launch|product|unveils?|patent|approval)\b",
        r"\b(?:dividend|buyback|repurchase|offering)\b",
    )
]


def money(token):
    return float(token.strip("()").replace("$", "")) * (-1 if token.startswith("(") else 1)


def extract(text):
    sentences = re.split(r"(?<=[.!?])\s+|\n+", text)
    tones = []
    guides = set()
    gaps = set()
    for sentence in sentences:
        if not sentence.strip():
            continue
        tones.append(sentiment(sentence))
        for m in GUIDE.finditer(sentence):
            if re.search(
                r"\b(?:not|may|might|could|analysts?|expected to|likely to|plans to)\b",
                sentence[: m.start()][-65:],
                re.I,
            ):
                continue
            guides.add(1 if m[1].lower().startswith(("rais", "lift", "boost", "increas")) else -1)
        for m in EPS.finditer(sentence):
            if FUTURE.search(sentence[: m.start()][-85:]) or not re.search(
                r"estimat|consensus|analyst", sentence[max(0, m.start() - 25) : m.end() + 25], re.I
            ):
                continue
            actual, expected = money(m[1]), money(m[2])
            gaps.add(round((actual - expected) / max(0.1, abs(expected)), 5))
    topics = sum((1 << i) for i, p in enumerate(TOPICS) if p.search(text))
    return (
        round(sum(tones) / max(1, len(tones)), 5),
        sum(guides),
        gaps.pop() if len(gaps) == 1 else None,
        topics,
    )


def publisher(url):
    host = (urlsplit(url).hostname or "").lower()
    return ".".join(host.split(".")[-2:])


def aliases(db):
    names = {}
    for r in db.list_symbols(active_only=False):
        name = re.split(
            r"\s+(?:class|common|ordinary|inc\b|corporation|corp\b|company|ltd\b|plc\b|holdings|limited|group|american depositary)",
            r["asset_name"] or "",
            maxsplit=1,
            flags=re.I,
        )[0].strip(" ,.")
        if len(name) >= 5 and name.lower() not in {
            "target",
            "general",
            "united",
            "american",
            "international",
            "capital",
            "first",
            "global",
            "energy",
            "national",
            "public",
            "western",
            "eastern",
            "financial",
            "health",
            "markets",
            "service",
            "resources",
            "common",
            "partners",
            "consumer",
            "universal",
            "enterprise",
        }:
            name = name.casefold()
            names[name] = r["symbol"] if name not in names else None
    names.update(
        {
            "google": "GOOGL",
            "alphabet": "GOOGL",
            "facebook": "META",
            "netflix": "NFLX",
            "amazon": "AMZN",
            "walmart": "WMT",
            "tesla": "TSLA",
            "apple": "AAPL",
            "boeing": "BA",
            "disney": "DIS",
            "coca-cola": "KO",
            "wells fargo": "WFC",
            "goldman sachs": "GS",
            "jpmorgan": "JPM",
            "intel": "INTC",
        }
    )
    return names


def full(db, writer, stats):
    names = aliases(db)
    match = re.compile(
        r"\b(?:" + "|".join(map(re.escape, sorted(names, key=len, reverse=True))) + r")\b"
    )
    seen = set()
    csv.field_size_limit(5000000)
    with (CACHE / "us.csv").open() as f:
        for row in csv.DictReader(f):
            title, body, day = row["title"], row["text"], row["date"]
            stats["article_rows"] += 1
            if not "2018-01-01" <= day < "2018-06-01" or len(body.split(None, 80)) < 80:
                continue
            symbols = {names[n] for n in match.findall(title.casefold())}
            if len(symbols) != 1 or None in symbols:
                continue
            s = symbols.pop()
            key = fingerprint(re.sub(r"^(?:update \d+-|rpt-)", "", title.lower()))
            if (day, key) in seen:
                continue
            seen.add((day, key))
            writer.writerow([day, s, "body", sentiment(title), *extract(body)])
            stats["bodies"] += 1


def historical():
    CACHE.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    db = Database(ROOT.parent / "snapshot.db")
    symbols = {r["symbol"] for r in db.list_symbols(active_only=False)}
    stats = Counter()
    with (CACHE / "us.csv").open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    if digest != "1360e2d50bbddc2c1b8ed98bc51b7296d6695f5f6fde3e42faa5f6391487de00":
        raise ValueError("Unexpected full text snapshot")
    with (CACHE / "features.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            ["date", "symbol", "source", "headline", "tone", "guidance", "eps", "topics"]
        )
        full(db, writer, stats)
        print(stats, flush=True)
        seen = {}
        for member in ["raw_analyst_ratings", "raw_partner_headlines"]:
            for r in read(ROOT / "miguelaenlle.zip", member):
                day, s, title = r["date"][:10], r["stock"].upper().strip(), r["headline"].strip()
                if not "2010-01-01" <= day < "2020-01-01" or not title:
                    continue
                key = fingerprint(day + " " + title)
                if key in seen:
                    if seen[key] and seen[key][1] != s:
                        seen[key] = None
                    continue
                seen[key] = (day, s, publisher(r["url"]), title) if s in symbols else None
        for item in seen.values():
            if item and item[2]:
                day, s, source, title = item
                t, g, e, k = extract(title)
                writer.writerow([day, s, source, sentiment(title), t, g, e, k])
                stats["headlines"] += 1
    (OUT / "coverage.json").write_text(json.dumps(dict(stats, sha256=digest), indent=2) + "\n")


if __name__ == "__main__":
    historical()
