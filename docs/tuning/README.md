# Strategy defaults and chronological tests

**Short-term ridge showed the more consistent improvement.** Regime rotation passed both selection windows but lost its advantage on July starts and in the partial 2026 check. Its new settings are an experimental choice for comparison. The two selections were frozen before the final check. No settings were changed in response to those results.

In Strategy Lab, choose a strategy directly for its current defaults. **More strategy presets** includes **Original ETF ridge** and **Original rotation**. To compare, keep the same dates, cash, basket and costs. The CLI uses the same numerical defaults. Explicit overrides take precedence.

| Setting | Original | Current |
|---|---|---|
| Short-term ridge training window | 126 sessions | 252 sessions |
| Forecast bonus for existing holdings | 0 | 50 basis points |
| Rotation review interval | 5 sessions | 10 sessions |
| Transition toward new mix | 50% | 25% |
| Rotation stock leader count | 5 | 8 |
| Extra ranks allowed before replacement | 5 | 4 |
| Annual volatility target for risk-scaled momentum | 15% | 20% |

Ridge still forecasts five sessions ahead with four positions. The longer window supplies training examples. The switch bonus reduces turnover. The rotation volatility target applies to part of the allocation and does not bound total portfolio risk.

## Paired results

Each cell shows **original → current**. Returns are geometric averages of net annual account returns, with equal weight for years and seeds. The last row reports the actual eleven-month period return. The July comparison uses overlapping market history with different start dates and reranked baskets.

| Window | Ridge | Ridge stressed | Rotation | Rotation stressed |
|---|---:|---:|---:|---:|
| 2007–2018 search | −1.99% → 7.27% | −14.23% → 5.85% | 14.36% → 15.90% | 11.56% → 13.05% |
| 2019–2022 validation | 6.96% → 18.05% | −5.23% → 15.22% | 7.54% → 8.70% | 2.98% → 5.52% |
| 2023–2025 confirmation | 2.22% → 20.38% | −5.21% → 19.30% | 26.18% → 36.79% | 19.56% → 29.05% |
| July 2007–June 2025 check | 1.34% → 8.99% | −8.12% → 8.47% | 18.32% → 14.68% | 14.88% → 11.92% |
| January–November 2026 holdout | 9.91% → 8.16% | −4.76% → 3.46% | 79.71% → 46.09% | 76.38% → 41.48% |

In the holdout the worst drawdown across ordinary and stressed runs went from 15.33% to 14.55% for ridge and from 41.93% to 43.48% for rotation. The unusually high rotation returns came with large losses from the peak. Neither strategy improved ordinary returns in this period.

## How the defaults were selected

The search compared 131 configurations including the incumbents across 25 strategies. It generated 4,932 annual or partial-year accounts plus 432 shifted accounts. The grid varies signal length, review frequency, position count and strategy-specific controls. It samples combinations and makes no claim of a global optimum.

1. **Screen 2007–2018.** Score each four-year block by average log growth less one quarter of average annual maximum drawdown magnitude. Ordinary and stressed execution have equal weight. Require higher overall growth and a better score in at least two of three blocks. Pick the largest positive average of mean and median block improvements. Use one rotating stress seed each year from 7, 19, 42, 71 and 113.
2. **Validate 2019–2022.** Compare the single nominee with its incumbent under ordinary fills and all five stress seeds in every year. Require better ordinary growth, positive median paired stress growth improvement, better combined growth and score, and no more than five percentage points of added average drawdown.
3. **Confirm 2023–2025.** Repeat the same criteria with seeds 131, 157, 199, 233 and 269. Freeze the selections.
4. **Report only.** Evaluate January–November 2026 with seeds 307, 353, 397, 431 and 491. Repeat the two selected comparisons in 18 July-to-June windows using 509, 563, 601, 641 and 683. Neither check enters selection.

| Last stage reached | Strategies |
|---|---|
| No signal parameters | Buy and hold |
| No challenger cleared the screen | Low volatility, RSI strength, three-horizon trend, inverse volatility, neural risk-adjusted, stock discovery |
| Failed validation | Moving average, relative momentum, trend following, breakout, reversal, trend efficiency, SPY trend brake, dual momentum, neural patterns, adaptive ensemble |
| Failed confirmation | Equal weight, trend pullback, buffered momentum, volatility-targeted momentum, time-series momentum, neural sector rotation |
| Changed defaults | Regime rotation, short-term ridge |

Each account starts at $100,000 and includes liquidation costs. Ordinary orders use the next open, $1 commission and five basis points of slippage. Stress adds one session of delay, $2 commission, 25 basis points of slippage, 5% missed orders and 10% half fills when at least two shares are ordered. Matched order shocks use the same seed, date, symbol and side. The hybrid's initial choice also varies. The existing walk-forward neural ensembles remain fixed. Seeds test execution sensitivity and do not create independent market histories or new neural fits.

Stock strategies use the top 100 by prior 30-session dollar volume at each year's start unless the catalog specifies a basket. Discovery uses its offline curated list. The 2026 replay uses [audited stock and SPY prices](../round2/README.md) to avoid mixed price scales in the original archive. Missing WBD prices after September 4 can leave stale valuations in some controls. Neither selected pair had stale marks. The annual resets, incomplete delisting coverage, prior studies on the same years and repeated comparisons all limit inference. A continuous forward paper test with fixed settings remains necessary.

## Reproduction

Run `python3 -m tools.tune_defaults` then `python3 -m tools.check_tuned_windows` from the project root. These use the original [research snapshot and yearly baskets](../robustness/README.md), the [VIX history](../regimes/README.md), the local audited quote database at `data/research/round2/quotes.db` and the app's walk-forward model registry. The committed results can be checked without those local inputs with `python3 -m unittest discover -s tests -p test_tuned_defaults.py`.

[Grid, index zero is the original](grid.json) · [Validated choices](locked.json) · [Final indices](final.json) · [Summary by phase](summary.csv) · [Individual log returns and drawdowns](runs.csv) · [July simple returns](july.csv)
