"""As-of text events and matched, fresh five-session stock portfolios."""

import csv
from bisect import bisect_left
from collections import Counter, defaultdict
from datetime import date, timedelta
from statistics import mean, median

from algotrading.short_ridge import opening
from tools.article_features import CACHE, OUT
from tools.turnover_study import (
    SEEDS,
    MarketWindow,
    RecentDB,
    account,
    adjusted_price,
    rank_activity,
)

START = date(2012, 1, 1)
END = date(2019, 12, 31)
RULES = (
    "tone",
    "guidance",
    "reversal",
    "guidance_gap",
    "surprise",
    "spread",
    "divergence",
    "weighted",
)
BODY = ("headline", "body", "body_guidance", "body_divergence")


def available(days, publication):
    return bisect_left(days, publication + timedelta(days=2))


def breadth(records, i):
    # Independent domains are a proxy. Count only once per topic and publisher.
    best = 0
    for bit in (1, 2, 4, 8, 16):
        recent = {src for j, src, t in records if i - 2 <= j <= i and t & bit}
        prior = {src for j, src, t in records if i - 5 <= j < i - 2 and t & bit}
        if len(recent) >= 2:
            best = max(best, len(recent) - len(prior))
    return best


def credibility(hits, total):
    return (hits + 10) / (total + 20)


def make_plans(days, baskets, w):
    events = defaultdict(lambda: defaultdict(list))
    ids = set().union(*baskets.values())
    with (CACHE / "features.csv").open() as f:
        for r in csv.DictReader(f):
            s = r["symbol"]
            if s not in ids:
                continue
            i = available(days, date.fromisoformat(r["date"]))
            if 0 < i < len(days):
                events[i][s].append(
                    (
                        r["source"],
                        int(r["headline"]),
                        float(r["tone"]),
                        int(r["guidance"]),
                        float(r["eps"]) if r["eps"] else None,
                        int(r["topics"]),
                        float(r["guidance_gap"]) if r["guidance_gap"] else None,
                    )
                )
    counts = Counter()
    hits = Counter()
    prior = {}
    topics = defaultdict(list)
    pending = defaultdict(list)
    plans = {}
    for i, day in enumerate(days):
        w.frontier = day
        # At i, only settle labels whose exit was yesterday. Require an actual open.
        for j, s, src, sign in pending.pop(i, []):
            excess = relative(w, s, days[j + 1], days[i - 1])
            if excess is not None:
                counts[src] += 1
                hits[src] += int(excess * sign > 0)
        p = {rule: {} for rule in RULES + BODY}
        for s, rows in events[i].items():
            if s not in baskets[day.year]:
                continue
            bars = w.contiguous_bars(s, day, 6)
            if len(bars) < 6:
                continue
            change = adjusted_price(bars[-1]) / adjusted_price(bars[0]) - 1
            source = defaultdict(list)
            guidance = set()
            surprise = set()
            gaps = set()
            bodies = []
            topics[s] = [x for x in topics[s] if x[0] >= i - 5]
            for src, title, tone, g, e, k, gap in rows:
                if src == "body":
                    bodies.append((title, tone, g))
                    continue
                if gap is not None:
                    gaps.add(gap)
                source[src].append(title)
                topics[s].append((i, src, k))
                if g:
                    guidance.add(g)
                if e is not None:
                    surprise.add(max(-1, min(1, e)))
            if bodies:
                head, body, guide = map(mean, zip(*bodies))
                p["headline"][s] = head
                p["body"][s] = body
                if guide:
                    p["body_guidance"][s] = guide
                if change * body < 0:
                    p["body_divergence"][s] = body
            if not source:
                continue
            scores = {src: mean(v) for src, v in source.items()}
            p["tone"][s] = tone = mean(scores.values())
            weights = {src: credibility(hits[src], counts[src]) for src in scores}
            p["weighted"][s] = mean(2 * weights[k] * v for k, v in scores.items())
            for src, v in scores.items():
                if v:
                    pending[i + 7].append((i, s, src, v))
            if change * tone < 0:
                p["divergence"][s] = tone
            if len(guidance) == 1:
                g = guidance.pop()
                p["guidance"][s] = g
                if s in prior and i - prior[s][0] <= 252 and g != prior[s][1]:
                    p["reversal"][s] = g
                prior[s] = (i, g)
            if len(gaps) == 1:
                p["guidance_gap"][s] = gaps.pop()
            if len(surprise) == 1:
                p["surprise"][s] = surprise.pop()
            spread = breadth(topics[s], i)
            if spread:
                p["spread"][s] = spread * tone
        plans[i] = p
    return plans


def relative(w, s, a, b):
    prices = []
    for symbol in (s, "SPY"):
        start = w.get_bars(symbol, a, a)
        end = w.get_bars(symbol, b, b)
        if not start or not end:
            return None
        prices.append(opening(end[0]) / opening(start[0]))
    return prices[0] - prices[1]


def write(name, rows):
    with (OUT / name).open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def run():
    db = RecentDB(2012)
    baskets = {y: rank_activity(db, date(y, 1, 1), "liquid", 100)[0] for y in range(2012, 2020)}
    w = MarketWindow(db, sorted(set().union(*baskets.values(), {"SPY"})), END)
    days = w.trading_dates(START, END, ["SPY"])
    plans = make_plans(days, baskets, w)
    stats = []
    for rule in RULES + BODY:
        for horizon in (1, 5):
            signs = defaultdict(list)
            for i, d in enumerate(days[: -(1 + horizon)]):
                for s, v in plans[i][rule].items():
                    diff = relative(w, s, days[i + 1], days[i + 1 + horizon])
                    if diff is not None:
                        signs["positive" if v > 0 else "negative" if v < 0 else "flat"].append(diff)
            for sign, values in signs.items():
                stats.append(
                    dict(
                        rule=rule,
                        horizon=horizon,
                        sign=sign,
                        n=len(values),
                        avg=mean(values),
                        median=median(values),
                    )
                )
    write("events.csv", stats)
    print("events", flush=True)
    rows = []
    for phase in range(5):
        schedule = {}
        for i, d in enumerate(days[:-1]):
            if not i or d.year != days[i - 1].year:
                first = i
            if (i - first) % 5 == phase:
                schedule[i] = {
                    rule: {s: v for s, v in plans[i][rule].items() if v > 0} for rule in RULES
                }
        for rule in RULES:
            for seed in (0, -1, *SEEDS):
                rows.append(
                    dict(
                        phase=phase,
                        **account(
                            w,
                            days,
                            baskets,
                            schedule,
                            (rule, 4, 0, 0),
                            seed,
                            max_age=1,
                            measure=True,
                        ),
                    )
                )
    write("accounts.csv", rows)
    # Include June so the final May signals have time to exit through the order queue.
    rows = []
    subset = [i for i, d in enumerate(days) if date(2018, 1, 1) <= d <= date(2018, 6, 30)]
    for phase in range(5):
        schedule = {
            j: {rule: {s: v for s, v in plans[i][rule].items() if v > 0} for rule in BODY}
            for j, i in enumerate(subset)
            if j % 5 == phase
        }
        for rule in BODY:
            for seed in (0, -1, *SEEDS):
                rows.append(
                    dict(
                        phase=phase,
                        **account(
                            w,
                            [days[i] for i in subset],
                            baskets,
                            schedule,
                            (rule, 4, 0, 0),
                            seed,
                            max_age=1,
                            measure=True,
                        ),
                    )
                )
    write("body-accounts.csv", rows)


if __name__ == "__main__":
    run()
