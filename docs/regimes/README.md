# Regime rotation

This page describes the original settings. The [current defaults](../tuning/README.md) review every ten sessions and move 25% toward the new mix.

In Strategy Lab, select **More strategy presets → Original rotation** and review the dates before running. The preset ranks 100 stocks by trailing 30-session dollar volume at the start. That list stays fixed for one app run. The strategy can also trade SPY, TLT, GLD and SHY. VIX is a signal only.

The first review selects a strategy outright. Every five SPY sessions after that, the default transition moves halfway toward the latest choice. Two reviews under a new regime take its share from zero to 50% to 75%. Set **Transition per review** to 100% for an immediate switch. The mix applies to strategies, so changing stock rankings can still trigger full exits. Even severe stress can leave substantial stock exposure.

Open **Full report → Market regime decisions** to inspect the closing signals, strategy mix and target cash. Fills begin at the next open and depend on price, available cash and whole shares.

## Decision rules

Read from the top and use the first matching row. Breadth counts the fraction of eligible stocks above their 50-session average. Its change compares the same stocks over five sessions. Volatility uses 20 daily SPY returns, annualized. Correlation averages pairwise stock correlations over that window. Drawdown uses the most recent 252 closes or available history.

| Regime | Trigger | Allocation before blending |
|---|---|---|
| Severe stress | VIX ≥35 or volatility ≥35%, or a drawdown of at least 15% with correlation ≥0.60 or a five-session loss ≥3% | Half cash, half split by inverse 63-session volatility among available SPY, TLT and GLD |
| Bearish fallback | No stock with 55 consecutive closes | Same as bearish below |
| Recovery | SPY at or below its 200-session average or down ≥8% from peak, plus a five-session gain ≥2.5% and breadth up ≥10 percentage points | 75% weakening strategy, 25% recent five-session losers |
| Bearish | SPY at or below both 50- and 200-session averages | SPY, TLT and GLD each get one ninth per positive 63-, 126- or 252-session return. Failed votes go to SHY |
| Weakening | SPY at or below either longer average, breadth below 40% or down ≥12 points, volatility ≥22%, VIX ≥25 or correlation ≥0.60 | Positive 126-session momentum scaled down to target 15% annualized volatility using 42 returns |
| Strong bullish | SPY above its 20-session average, breadth ≥60% and drawdown under 5% | Positive 189-session momentum. Halve any remaining share of this strategy if SPY later falls to or below its 200-session average |
| Moderate bullish | Remaining cases | Buffered 126-session momentum |

Momentum skips the last 21 sessions. The default selects five leaders and retains eligible holdings within five extra ranks. Vacant slots stay in cash. Missing VIX disables its triggers. Incomplete SPY history skips reviews until 200 consecutive closes are available. Missing trend histories or unavailable SHY leave those slices in cash.

## Historical comparison, 2007–2025

| Strategy | Annualized growth | Worst drawdown | Median growth with execution stress | Beat SPY in down years | Beat SPY in up years |
|---|---:|---:|---:|---:|---:|
| SPY trend brake | 25.16% | −41.82% | 20.35% | 2/3 | 12/16 |
| Relative momentum | 17.18% | −59.23% | 13.77% | 1/3 | 9/16 |
| Regime rotation | 14.66% | −46.43% | 10.80% | 2/3 | 7/16 |
| Risk-targeted momentum | 11.69% | −34.91% | 9.82% | 3/3 | 8/16 |
| SPY account | 10.21% | −55.98% | 8.92% | — | — |
| Inverse volatility | 8.70% | −21.31% | 8.13% | 3/3 | 4/16 |
| Three-horizon trend | 5.76% | −14.31% | 5.17% | 3/3 | 2/16 |

The simpler SPY trend brake beat rotation on growth and drawdown. Only 2008, 2018 and 2022 were negative SPY account years. These labels summarize outcomes after the fact and never enter the signal. A 25% transition produced 15.20% growth, an immediate transition 12.40% and omitting VIX 14.99%. These comparisons use the same sample that motivated the strategy. Keep the defaults fixed for forward testing.

Each January starts a new $100,000 simulation with a fresh liquid stock basket, a reset mix and prior price history. Annual returns compound across years. The SPY control pays the same trading costs, unlike the app's cost-free benchmark. Base costs are $1 plus 5 basis points per fill with year-end liquidation costs. Stress uses $2 plus 25 basis points, one extra session of delay, 5% missed and 10% partial order probabilities across five execution seeds. Changing execution seeds does not test different market histories.

The tracked universe lacks complete delisting coverage and can favor survivors. Annual resets, historical price revisions and simulated fills also limit comparisons with a continuous live account. No live orders are placed.

[Annual observations](annual.csv) · [All scenarios](summary.csv) · [Replay code](../../tools/regime_study.py)

Run `python3 -m tools.regime_study` from the repository root with the original local research inputs under `data/research` including `snapshot.db`, yearly `year-YYYY.json` archives and `yahoo_features/2026-12-18.csv`. The replay uses VIX levels by their closing date (`as_of`). The archived inputs are local and the published CSVs can be read without them.
