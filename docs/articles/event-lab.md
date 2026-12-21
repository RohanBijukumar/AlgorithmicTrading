# Event studies in Strategy Lab

Run `python3 -m algotrading ui serve` from the repository and open [Event studies](http://127.0.0.1:8000/#events). The earnings and article samples ship with the app. Minute prices and forward observations come from the local collector.

1. Select **Strategy Lab → Event studies → Earnings surprise**. Start with the defaults and compare **Signal only** with **With filters**.
2. Change the holding time, costs or market filters. The comparison updates when a field changes. Dates filter decision days, so exits can occur later.
3. Choose **Full-article classifier** to test the 20- and 60-session models on the same stock-days. Switch to **Minute execution** to isolate opening price drift or **Forward observations** to follow newly captured signals.
4. Use **Export CSV** to inspect every selected event, including unsettled cases. Reset filters clears dates and restores defaults for the selected experiment.

```mermaid
flowchart LR
    A[Historical articles] --> B[Monthly training on settled labels]
    B --> C[Held-out stock-day scores]
    D[First-seen stories] --> E[Freeze before open]
    E --> F[Wait for observed exit]
    G[Yahoo minute bars] --> F
    C --> H[Compare signal and filters]
    F --> H
    G --> I[Compare entry times]
```

## What the numbers mean

Each event has equal weight. A 10 bp cost per side subtracts 0.20 percentage points from each stock return. Excess return subtracts the corresponding SPY return. Overlapping events share market exposure. These averages omit capital constraints, order queues and portfolio sizing. The separate **Portfolio backtest** tab runs the portfolio simulator.

[All 24 comparisons](event-results.csv) include costs of 0, 10 and 25 bp per side. Values below are mean excess returns in basis points at 10 bp per side. A positive month has positive mean excess across its selected events.

| Rule | Holding | Selected | Signal alone | With filters | Positive months |
|---|---:|---:|---:|---:|---:|
| EPS beat | 1 session | 549 | −16.62 | −23.63 | 3/20 |
| EPS beat | 5 sessions | 549 | −7.45 | −4.76 | 6/20 |
| Text, 20-session training | 1 session | 565 | −16.89 | −16.27 | 1/5 |
| Text, 20-session training | 5 sessions | 565 | −16.63 | −22.31 | 1/5 |
| Text, 60-session training | 1 session | 647 | −16.35 | −19.02 | 1/5 |
| Text, 60-session training | 5 sessions | 647 | −15.03 | −21.97 | 1/5 |

**Market filters** require a nonnegative five-session adjusted gain, at most 3% daily volatility over 20 sessions and at least $100 million in average daily dollar volume over 20 sessions. All use completed data through the decision close. Missing history excludes the case.

**Earnings** use explicit reported EPS and estimate pairs. The normalized difference uses a $0.10 denominator floor. Conflicting surprises on one stock-day are omitted. There were 1,403 observations, including 1,184 beats, from May 2018 through December 2019. This broader sample includes tracked stocks with valid histories and differs from the [annual liquidity screen](README.md). Five-session filtered excess averaged +15.24 bp before costs. Even this best result was positive in only half of months before costs.

**Text** uses 10,033 matched full articles. We hash words and adjacent word pairs into 65,536 bins and count each bin once per stock-day. A locally fitted, smoothed naive Bayes classifier scores the direction of five-session excess return. Scores are average log likelihood ratios. Each monthly fit uses the preceding 20 or 60 sessions, requires 100 settled observations and both classes, and excludes outcomes exiting on or after the first calendar day of the test month. There are 2,180 scored stock-days from February through early June 2018. One-session evaluation uses the same predictions. This is a deterministic model with no pretrained weights or stochastic seed.

Both archives impose a two-calendar-day lag before the decision session, followed by entry at the next open. Historical timestamps, revisions, ambiguous company matches, overlapping outcomes, retrospective security coverage and repeated experimentation limit these comparisons.

**Minute execution** uses actual Yahoo one-minute bar opens for eight stocks over December 14–18, 2026. Across 40 matched stock-days, buying at 9:30, 9:35 and 9:45 ET and selling at 10:00 gave −13.87, −11.01 and −38.22 bp of mean net excess. SPY uses matching timestamps. This is unconditional execution research. It cannot establish fills for historical news or predict future slippage. Missing paired bars are excluded from both means.

## Forward collection

The existing six-hour local schedule runs `python3 -m tools.article_capture`. The schedule belongs to this device. For a separate checkout install the articles extra, then schedule the command from the repository root. The collector also stores Yahoo price samples for AAPL, MSFT, NVDA, TSLA, AMZN, GOOGL, META, AMD and SPY. Only watched symbols qualify for forward signals. The workspace reads `research/articles/testing.db` beside its market database. Hosted workspaces without a collector show an empty state. The active collector views refresh on return and every 15 minutes when the form is idle.

- Retain first-seen records. Exclude publications predating the first observation for each source type and ticker, and stories over 24 hours old when received.
- Aggregate fresh observations first seen in the 24 hours ending at 6 pm New York time on a completed US trading day. This deliberately skips some weekend and holiday news. Freeze once before 9:25 am the following calendar day. Missed decisions stay missing.
- Record one- and five-session outcomes only after the exit session is complete. Entry timing can be shifted by five or fifteen minutes using the ratio to the 9:30 bar for both stock and benchmark. Missing prices stay unresolved. Stored signals and settled outcomes are immutable.
- Keep initial backlog and historical research separate. At the first capture there were 526 ticker-linked observations, 20 fresh observations and zero locked decisions. There was no forward performance to report.

To rebuild historical cases, prepare the [original archives and price snapshot](README.md), run `python3 -m tools.event_training`, then `python3 -m tools.event_report`. The latter uses the current local minute sample, which grows over time. The app reads the bundled chronological scores without retraining on user-selected dates.
