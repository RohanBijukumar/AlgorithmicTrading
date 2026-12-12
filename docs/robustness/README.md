# Which strategies deserve a paper trial?

**Correction for 2026 only.** The original partial-year rows use a mixed Yahoo price scale for SNDK. Use the [revised diagnostic](../round2/partial.csv) for 2026. The 2007–2025 comparison ends before that boundary.

**No return strategy cleared all the tests.** Relative momentum made the strongest case for further testing. Inverse volatility on SPY, TLT and GLD had the most stable defensive results. Equal weighting those same three funds captured most of the drawdown reduction. Keep both controls in any prospective trial.

[Open the interactive comparison](compare.html) locally to switch strategies, controls, charts and sorting. GitHub users can download the standalone HTML file and open it offline. The [evaluation plan](protocol.md) was committed before measuring results. The shifted-start, candidate-order, additional shuffled fits and revised discovery checks are exploratory follow-ups.

## What the numbers mean

Each January from 2007 to 2025, start a $100,000 account. Link the 19 yearly returns, including estimated terminal costs. This measures an annually restarted procedure. Continuous holdings are tested separately below. **CAGR** is compound annual growth, **drawdown** is the worst fall from a prior daily closing peak. The last three columns are stressed CAGRs.

* **Base** uses signals after the close, execution at the next adjusted open, $1 per fill and 5 basis points of adverse price movement on each side.
* **Cost** raises the fee to $2 and movement to 25 basis points. **Delay** uses the second open with base costs.
* **Combined** uses both stresses plus a 5% chance of missing an order and a further 10% chance of half size rounded down for orders of at least two units. Each cell is the median CAGR over five paths. An unfilled order expires. Only a new signal can replace it. Even SPY can sit out a year if its one entry fails. Look at cost and delay separately for this reason.

| Strategy or control | CAGR | Drawdown | Cost | Delay | Combined |
|---|---:|---:|---:|---:|---:|
| buy-and-hold | 10.2% | -56.0% | 9.8% | 10.3% | 8.9% |
| equal-weight | 10.2% | -57.0% | 8.7% | 10.3% | 8.8% |
| moving-average | 8.1% | -33.3% | 7.6% | 8.0% | 7.5% |
| momentum | 17.2% | -59.2% | 14.6% | 16.4% | 13.8% |
| mean-reversion | 7.8% | -71.1% | -2.7% | 7.1% | -2.2% |
| low-volatility | 9.4% | -36.5% | 7.6% | 9.8% | 8.2% |
| breakout | -3.8% | -65.3% | -18.1% | -1.9% | -13.1% |
| trend-following | 13.9% | -63.9% | 11.3% | 13.2% | 10.8% |
| rsi-strength | 10.2% | -60.7% | 5.4% | 9.8% | 5.7% |
| dual-momentum | 7.7% | -30.9% | 6.2% | 7.8% | 6.8% |
| time-series-momentum | 5.7% | -25.5% | 4.6% | 5.5% | 4.5% |
| inverse-volatility | 8.7% | -21.3% | 8.0% | 8.9% | 8.1% |
| hybrid | 8.9% | -63.8% | 3.2% | 9.5% | 2.8% |
| nn-pattern | 10.5% | -71.4% | 6.5% | 11.5% | 8.1% |
| nn-sector-rotation | 7.2% | -68.5% | 3.0% | 7.5% | 4.2% |
| nn-risk-adjusted | 9.4% | -35.0% | 5.9% | 9.8% | 6.9% |
| agentic-research | 11.0% | -75.2% | 10.2% | 11.0% | 10.3% |
| stock-hold | 11.5% | -55.0% | 10.9% | 11.6% | 9.9% |
| monthly-trend | 7.5% | -35.8% | 6.9% | 8.0% | 7.7% |
| equal:dual-momentum | 8.3% | -42.0% | 7.8% | 8.5% | 7.8% |
| equal:time-series-momentum | 6.9% | -37.7% | 6.3% | 7.0% | 6.5% |
| equal:inverse-volatility | 8.3% | -22.2% | 7.8% | 8.5% | 7.9% |

The [annual records](annual.csv) include 4,220 replays, of which 211 are a partial 2026 diagnostic through November. The table excludes those 211. WBD has only 170 of 229 sessions in that diagnostic, leaving 59 stale marks for stock equal weight. This is a concrete failure mode for any strategy assuming unlimited ability to exit. All selected assets had full in-year counts in the 19 primary years. [Inspect coverage](coverage.csv).

## What held up

### Relative momentum warrants a return experiment

The rule buys the ten strongest 126-session returns every 21 sessions from the 100 most liquid eligible stocks chosen at the start of the year. It beat the same basket rebalanced equally in 12 of 19 years. Annualized relative wealth growth was 6.30%, with a **joint 95% interval from −3.78% to +17.43%**. The result is promising and imprecise. Even the worst of five combined paths beat its paired equal-weight path by 4.1 percentage points of CAGR. Holding all 100 stocks without monthly rebalancing returned 11.5% in the base case.

* Annualized relative growth versus equal weight was 1.0%, 6.3% and 11.8% in 2007–12, 2013–19 and 2020–25. Removing the strongest relative year, 2020, leaves 4.5% across the other 18 years. In 2009 momentum lost 0.9% while equal weight gained 37.0%.
* Moving the annual basket refresh to April, July or October gave 14.2–17.7% growth over 18 overlapping one-year cohorts per schedule. Each schedule beat both stock controls. The comparable January run returned 15.5%. A 101- or 151-session lookback gave 16.7% or 15.1%. Holding 20 names reduced growth to 11.7%. Five names raised growth to 20.2% with a 63.3% drawdown. Keep the original ten names for any trial. Choosing the best variant now would exploit hindsight. [All sensitivity runs](sensitivity.csv)
* Narrowing the universe to 50 reduced growth from 17.2% to 13.4%, against 11.0% for equal weighting 50. Across annual runs, gross traded value averaged 10.4 times equity including exits. The 59.2% base drawdown is incompatible with many risk budgets. A preliminary trial should measure that risk without committing money.

### Defensive results depend on the assets

Continuous accounts from 2007 through 2025 show what changes when positions, capital and the rebalance clock carry across New Year. These are the [continuous results](continuous.csv), including lookback perturbations.

| Continuous rule | CAGR | Worst drawdown | Sharpe | Cost CAGR |
|---|---:|---:|---:|---:|
| dual-momentum | 10.10% | -26.61% | 0.72 | 9.01% |
| time-series-momentum | 6.69% | -26.35% | 0.60 | 5.88% |
| inverse-volatility | 9.09% | -22.08% | 1.00 | 8.85% |
| buy-and-hold | 10.66% | -55.14% | 0.61 | 10.64% |
| moving-average | 8.34% | -33.69% | 0.64 | 8.12% |
| monthly-trend | 7.70% | -36.33% | 0.60 | 7.36% |
| equal:dual-momentum | 8.82% | -41.95% | 0.63 | 8.68% |
| equal:time-series-momentum | 7.35% | -37.45% | 0.60 | 7.21% |
| equal:inverse-volatility | 8.77% | -22.92% | 0.92 | 8.65% |

Inverse volatility uses the reciprocal of 63-session volatility, normalized across SPY, TLT and GLD, every 21 sessions. Using 50 or 76 sessions gave 9.14% or 8.98% growth. The equal-weight control was close without estimates or timing signals. Annual-reset relative growth turned negative in 2020–25, and the full joint interval spans zero. Diversification is the stronger finding. The three ETFs were selected with hindsight and future stock, bond and gold correlations can differ.

Dual momentum's CAGR rose from 7.7% with resets to 10.1% continuously. Treat its rebalance timing as a source of risk. The moving-average, monthly SPY trend and time-series rules all softened peak losses versus SPY at a cost to growth. The monthly challenger checks SPY's close against its 200-session mean on the first session of each month. Low-volatility stocks were a simpler defensive alternative to the neural risk-adjusted signal.

### What failed the checks

* **Breakout and mean reversion** turned over the portfolio heavily. Mean reversion went from +7.8% to −2.7% under higher charges. Breakout already lost money at base costs. RSI strength was roughly level with equal weight before stress. Trend following showed some upside, with a 63.9% drawdown and losses versus the control in the earliest era.
* **Hybrid** returned 7.7–9.1% across initial seeds and only 2.8% in median combined stress using the default initialization. Its internal shadow accounts still assume next-open fills. A mismatch with actual delayed and incomplete fills is part of this test.
* **Discovery** examines candidates sequentially. The same annual stocks in five [different orders](discovery_order.csv) gave 0.58–11.96% growth, versus identical momentum outcomes. At one midyear checkpoint it held nearly all wealth in one security. An [experimental replacement](ranked_discovery.csv) scores the entire fixed basket every 63 sessions, takes up to five positive scores, caps target weights at 20% and holds any unallocated balance in cash. Its daily paths matched across all five permutations. Growth was only 8.71% with a 69.68% drawdown. It remains outside the live strategy catalog.
* **Neural rules** share one model family. Both the sector and stock scores can inherit survivor selection. The risk-adjusted version also directly penalizes volatility. A lower drawdown alone does not establish predictive skill.

| Neural rule | Shipped CAGR | Five refits, min to max | Median refit | Median shuffled | Real beats paired shuffle |
|---|---:|---:|---:|---:|---:|
| nn-pattern | 10.47% | 9.61%–12.88% | 10.75% | 14.80% | 1/5 |
| nn-sector-rotation | 7.25% | 2.45%–11.15% | 4.59% | 5.32% | 2/5 |
| nn-risk-adjusted | 9.36% | 7.95%–9.40% | 8.61% | 8.85% | 1/5 |

All five seeds (7, 19, 42, 71, 113) used identical annual five-year training windows, previous-year validation, purged 21-session outcomes, 40 maximum epochs and the existing early stopping procedure. Shuffles permute the two training targets together across training rows, preserving the validation set and model seed. All 19 training and validation datasets matched the original refit fingerprints before shuffling. Real validation labels still guide early stopping. The control tests whether fitting the intended mapping helped. It cannot prove leakage or rule out chance, common factor exposure or indirect selection. Five runs are too few to infer a reliable probability. Shipped ensembles additionally use expanding and ten-year histories, so the controlled comparison is between paired single networks. [Seed results](scenarios.csv) · [Shuffled controls](null_replay.csv)

## What could invalidate these findings?

1. **Survivorship and coverage.** The annual ranking uses only prior data, but the symbol list itself is retrospective. Available qualifying stocks jumped from 502 in 2024 to 1,423 in 2025. Missing bankruptcies and acquisition outcomes affect both selection and trained weights. Comparing the same basket reduces some differences but cannot guarantee cancellation. The [delisting bias literature](https://www.tylergshumway.org/Shumway-DelistingBiasCRSP-1997.pdf) explains the missing-return problem. The stock rules need greater skepticism than a direct SPY hold.
2. **A write-off thought experiment.** Remove the largest single holding as a fraction of equity at the most concentrated midyear checkpoint, once in 19 years, then keep subsequent percentage returns unchanged. Momentum growth falls from 17.18% to 16.33%. Discovery falls from 10.97% to −33.31%. This extreme sensitivity calculation does not simulate actual delisting trades or correct historic membership.
3. **Statistical uncertainty.** The [summary](summary.csv) uses the ratio of final wealth to the matched control, annualized. Joint bands resample the same 19 calendar years across 17 non-control comparisons 50,000 times with seed 113. The 95th percentile of the maximum absolute centered mean log-ratio error divided by its original standard error gives a simultaneous cutoff. All bands include zero. This assumes exchangeable years, preserves within-year dependence and ignores dependence across years. It cannot correct for previous research choices or exploratory follow-ups. See [Bailey et al. on backtest overfitting](https://carmamaths.org/resources/jon/backtest2.pdf).
4. **Execution.** These are hypothetical stress settings, with common draws keyed by symbol, side, session and seed. Pending delayed orders suppress duplicate submissions for that symbol. The broker sells first and can resize purchases using open prices, which cannot be known when submitting to an opening auction. Positions use whole adjusted units. Terminal sales charge estimated slippage and commissions on closing marks without modeling a failed liquidation. There is no order book, auction allocation, spread history, real share ledger, settlement restriction, tax model, interest on cash or size-dependent impact. [Investor.gov explains execution uncertainty](https://www.investor.gov/introduction-investing/general-resources/news-alerts/alerts-bulletins/investor-bulletins-14). A realized fill study must precede any live decision.

## Proposed prospective test

Freeze the momentum and inverse-volatility rules above along with equal-weight stocks, passive stock basket, equal-weight three ETFs and SPY. Keep a separate paper account per rule. Use a full twelve months as a minimum operational review, with at least twelve rebalance opportunities. A year of observations cannot establish long-term profitability.

* Save every eligible and excluded security, dated input, end-of-day signal, proposed size, model version and decision timestamp before the next session. Keep securities after they disappear. Flag unresolved exits and stale data, and pause simulated submissions on unresolved prices or corporate actions.
* Record next-open and delayed reference quotes, bid and ask, attempted quantity, partial quantities, failures, cash constraints, costs and elapsed time. Use unadjusted tradable units for any future broker-facing sizing. Never assume access to proceeds or exact opening prices before submission.
* Reconcile positions and cash daily. Review paired after-cost returns, drawdown, exposure, turnover, missed orders and the distribution of fill shortfalls each month. Flag average adverse fill cost above 25 basis points or missed orders above 5% as reasons to revisit the stress model. These thresholds are proposed diagnostics, not validated trading limits.
* Keep changes on a separate track. Do not reset a losing trial. Any unresolved accounting mismatch, unavailable exit, unexplained stale price, or breach of a separately agreed drawdown limit blocks promotion. No broker connection or live order has been added.

## Reproducing the research

From the repository root, use a clean research directory and an environment with the training extra installed. The study used Python 3.13 and PyTorch 2.10 on CPU. The source snapshot had 3,526,754 bars across 1,452 symbols. The bundled registry SHA-256 was `ee82b5b648094355edb141f008553d100828c56636bd455757a4b402f78a2865`. The snapshot, fitted weights and detailed local paths stay in ignored `data/research`. Data revisions can change results. No raw quotes are distributed.

```bash
python3 -m tools.robustness freeze
python3 -m tools.robustness train
# Only if missing, as in this run. Supply the two ETF controls after training.
python3 -m algotrading --db data/research/snapshot.db market sync --symbols EFA EEM --from 2004-01-01 --to 2026-11-30
python3 -m tools.robustness evaluate
python3 -m tools.robustness continuous
python3 -m tools.robustness_report
python3 -c 'from tools.robustness_checks import shuffled; shuffled()'
python3 -m tools.robustness_checks
```

Annual files report fractions, dollar costs, fill counts and stale days. Gross turnover is the sum of buy and sell value plus terminal liquidation divided by mean account equity, annualized. Sharpe uses daily returns, 252 sessions and zero risk-free yield. The drawdown includes entry and exit costs. The fixed-size stock basket uses closing price times volume averaged over the preceding 30 sessions. EFA and EEM were downloaded from Yahoo into the research copy only. The original discovery run used fixed-basket offline mode. No user portfolios or production weights were changed.
