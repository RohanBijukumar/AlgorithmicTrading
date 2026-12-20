# Do outside market signals improve short-term ridge?

**Keep the new inputs experimental.** VIX and Treasury signals improved median stressed growth with ten-session exit reviews. That comparison still had an 87.77% worst drawdown. Combining all eight signals reduced median growth in both holding regimes.

[280 accounts](results.csv) · [Source coverage and checksum](source.json) · [Original turnover study](../turnover/README.md)

## What the downloader collects

The local CSV has one row per SPY decision session after six initial observations. For decision day t, all market features use closes through t−1 only. Five-session changes compare t−1 with t−6. Yahoo prices are adjusted. ETF returns and spreads are decimals. The Treasury change is in percentage points.

| Column | Source and calculation |
|---|---|
| spy_5 | [SPY](https://finance.yahoo.com/quote/SPY/history/) five-session return |
| tech_spread_5 | [QQQ](https://finance.yahoo.com/quote/QQQ/history/) return minus SPY return |
| small_spread_5 | [IWM](https://finance.yahoo.com/quote/IWM/history/) return minus SPY return |
| bond_5 | [TLT](https://finance.yahoo.com/quote/TLT/history/) return |
| gold_5 | [GLD](https://finance.yahoo.com/quote/GLD/history/) return |
| vix_level | [VIX](https://finance.yahoo.com/quote/%5EVIX/history/) closing level |
| vix_5 | VIX relative change |
| yield_delta_5 | [10-year Treasury yield](https://finance.yahoo.com/quote/%5ETNX/history/) change |

The 2005–2025 research file contains 5,277 usable sessions. Five missing Treasury closes used the immediately preceding session. Longer gaps and missing ETF or VIX closes on SPY dates stop the build. Each row records the decision date, latest permitted source date and effective yield date. The lag guards against same-day timing errors. Yahoo can still revise historical data. These are downloaded historical series, not archived releases as originally published.

## Matched comparisons, 2007–2025

Median annualized growth of continuous $100,000 accounts. Each row uses five calendar offsets. The first two return columns use one deterministic path per offset. The stress column pools five fill seeds per offset. Worst drawdown is the deepest loss in any of those 25 stress accounts. Wins compare each stress run with the same offset, seed and exit rule in the original model. These paths overlap and are not independent samples.

| Extra inputs | Exit review | Baseline | Higher costs | Stress | Worst drawdown | Wins |
|---|---|---:|---:|---:|---:|---:|
| None | No timer | 19.52% | 15.94% | 20.61% | −84.34% | — |
| ETFs | No timer | 18.56% | 13.65% | 14.53% | −83.27% | 4/25 |
| VIX and yield | No timer | 17.47% | 14.09% | 20.60% | −76.78% | 7/25 |
| All | No timer | 16.85% | 12.45% | 15.39% | −85.83% | 5/25 |
| None | 10 sessions | 9.64% | −2.07% | 0.45% | −84.72% | — |
| ETFs | 10 sessions | 12.42% | 0.23% | 0.86% | −85.95% | 15/25 |
| VIX and yield | 10 sessions | 8.25% | −3.41% | 1.67% | −87.77% | 14/25 |
| All | 10 sessions | 11.48% | −0.62% | −0.76% | −85.21% | 8/25 |

Market levels are identical across stocks on each date. To let them affect relative ranks, the model multiplies each ETF feature by the stock's five-session return and each volatility or yield feature by its intraday range divided by close. It refits from scratch every five sessions with the prior study's 252-session training span, four stocks, 50 bps switch threshold, 2% resizing band and January liquidity selection. No pretrained weights enter the comparison. Timed exits require a decision and successful sale. All 50 original stressed paths reproduced the prior study's annualized growth exactly. Older periods were already examined. Missing historical listings, revised prices and simulated execution limit conclusions.

## Reproduce locally

Run from the project root. The first command fetches through the latest completed market day by default. The study uses a separate file ending in 2025 and downloads it automatically if absent. It requires NumPy and the original local stock snapshot at `data/research/snapshot.db`. Each download saves a dated CSV and checksum manifest under `data/research/yahoo_features/`. A fresh download can differ from the recorded checksum if Yahoo revises prices.

```sh
python3 -m tools.yahoo_features
python3 -m tools.market_feature_study
```

Use `python3 -m tools.yahoo_features --through 2025-12-31` to explicitly refresh the study panel. The research scripts leave Strategy Lab defaults, saved backtests and the trading database untouched.
