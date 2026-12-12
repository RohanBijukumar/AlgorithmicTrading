# Second strategy study · running report

**Decision before results** — keep capital off the line. The [first study](../robustness/README.md) found intriguing momentum returns, large drawdowns and unconvincing neural evidence. This round uses the same frozen Yahoo sample, so all findings are retrospective.

## Search plan

1. Use 2007–2014 for initial comparison, 2015–2019 for validation and 2020–2025 as a later audit. These years have been examined before. Freeze each family's parameters without looking at that family's audit scores. Keep the entire grid and quantify selection risk. Compare annual liquid-100 portfolios with their equal-weight and default momentum controls.
2. Test relative momentum, skip-period momentum, rank retention to reduce churn, and exposure limits based on observed volatility. Vary windows, holdings and cadence. Score development using median annual log growth less a penalty for the worst drawdown. Require stable neighboring configurations. Challenge finalists with the existing delayed and impaired execution paths and five common random seeds.
3. Refit stock rankers on prior annual liquidity cohorts. Use within-date ranks of forward returns, features observed through the close, year-bounded targets and previous-year early stopping. Cross 5/10 years of history, 8/24 hidden units and two optimizer/regularization profiles. Fit five seeds and a matched within-date shuffled target control. Compare rank correlations and actual portfolio returns. Keep weights out of production until there is independent evidence.
4. A distribution of good outcomes matters more than the single highest return. Maintain a prospective paper trial as the next gate. Historical grid search cannot establish live profitability or reconstruct missing delistings.

Current checkpoint — protocol fixed, new tests pending.

## Checkpoint 1 · 1,520 networks and 2,736 portfolio replays

Each year's stock ranker uses a new cross-section every 21 sessions. The target is next-open to following-rebalance-open return rank, centered in [−1,1]. A label must mature within that year. The final incomplete rows still get traded, but do not enter training or accuracy metrics. We standardize nine signal-date features across eligible stocks. The original seven technical features are joined by 126- and 252-session returns (zero if unavailable). Training years 1996–2000 have only 47–49 eligible stocks. Subsequent annual cohorts use 100. This coverage change complicates comparisons between history lengths.

Each seed (7, 19, 42, 71, 113) trains an independent single-output tanh network. The light profile uses dropout 0.10, weight decay 0.01 and learning rate 0.01. The strong profile uses 0.35, 0.10 and 0.005. AdamW minimizes mean squared rank error for up to 40 epochs with six-epoch patience. Each matched control shuffles training targets within date while keeping validation outcomes intact. Signals across seeds and configurations are averaged before ranking, without selecting winners.

| Equal blend of all 40 networks per year | 2007–2025 growth | Drawdown | Mean rank correlation | 2020–25 growth |
|---|---:|---:|---:|---:|
| Actual labels | 10.37% | −66.31% | −0.0085 | 15.96% |
| Shuffled training labels | 7.05% | −68.68% | −0.0054 | 17.22% |

True targets beat shuffled targets on compound growth in 32 of 40 matched pairs but only 17 of 40 on rank correlation. These are correlated comparisons. The pooled ranker lost to the shuffled control during the later audit. Its turnover was about 17 times equity annually. Keep the production registry unchanged. [All fits](training.csv) · [Portfolios and rank accuracy](networks.csv)

## Checkpoint 2 · Stock grid

The [600 configurations](grid.csv) cross five lookbacks (63, 105, 126, 189, 252 sessions), four position counts (5, 10, 15, 20), three cadences (10, 21, 42 sessions), and ten policies. Plain ranks trailing returns. Skip omits the newest 21 sessions. Buffer retains incumbents up to five ranks beyond the entry cutoff. Both applies both changes. Six risk policies use both changes, require positive scores, leave empty slots in cash and scale down for volatility above 10%, 15% or 20%, measured over 21 or 63 sessions. All rank 100 tracked stocks by pre-January dollar volume, then hold the list fixed for a year.

For each configuration the period score is median annual log growth minus one quarter of absolute drawdown. Take the weaker of the initial and validation scores and then the median over the configuration and its one-step neighbors on the three numerical axes. Pick one winner per family, combining the six risk settings into a single family. The [selection scores](selection.csv) and [five finalists](frozen.json) were committed before the grid's final six years ran. Prior work already inspected these years. They cannot serve as a fresh holdout.

| Policy · lookback / slots / interval | 19-year growth | Drawdown | Cost | Combined | 2020–25 growth |
|---|---:|---:|---:|---:|---:|
| Equal weight | 10.2% | −57.0% | 8.7% | 8.8% | 13.5% |
| Original momentum · 126 / 10 / 21 | 17.2% | −59.2% | 14.6% | 13.8% | 26.9% |
| Plain · 105 / 5 / 10 | 20.0% | −62.5% | 15.4% | 17.2% | 32.6% |
| Skip · 105 / 5 / 10 | 20.6% | −58.7% | 15.4% | 15.2% | 26.5% |
| Buffer · 63 / 5 / 10 | 17.6% | −51.4% | 13.9% | 14.7% | 18.8% |
| Both · 63 / 5 / 10 | 13.9% | −67.2% | 9.1% | 7.9% | 14.8% |
| Risk 20%, 63 sessions · 189 / 5 / 10 | 15.8% | −39.4% | 14.0% | 12.7% | 22.6% |

[Execution settings](../robustness/README.md) match round one, with $100,000 restarted annually, 5 bp and $1 base fills, 25 bp and $2 higher costs. Combined adds one extra session of delay plus missed and incomplete fills, reporting the median of five paths. These are hypothetical, with no taxes or interest. [Every finalist and path](finalists.csv) · [Annual returns](yearly.csv)

347 of 600 variants beat equal weight on later growth. Only 81 beat default momentum. Across all 19 years a paired whole-year maximum standardized error bootstrap (20,000 draws, seed 113) left every simultaneous 95% lower bound below zero versus equal weight. The highest full-period growth in the grid was 27.8%. Selecting that outcome retrospectively would reward the search itself. Results remain subject to biased stock coverage, overlapping bets, few independent market cycles and repeated inspection.

## Additional diagnostic plan

Compare the risk finalist with constant 70% exposure, including identical signals without risk scaling. Test three-asset and expanded ETF allocations continuously, with a separate 2020–25 segment. Check fixed-weight, volatility-sensitive and trend controls. Add conservative order handling using prior volume, a price collar and delayed retries. These follow-ups are exploratory.

## Checkpoint 3 · Exposure, order feasibility and concentration

The fixed 70% control buys the same five positive leaders as the risk finalist and reserves 30% cash. It replaces dynamic volatility scaling. Both use a 189-session lookback, skip 21, retain incumbents through rank ten and rebalance every ten sessions. Names outside the top five can remain while held. This comparison emerged after the grid. It has no independent test.

| Rule | Mean exposure | Base growth | Drawdown | One attempt, 2% | Three attempts, 2% | Three attempts, 5% |
|---|---:|---:|---:|---:|---:|---:|
| Volatility target | 69.2% | 15.84% | −39.4% | 13.3% | 12.6% | 13.4% |
| Fixed 70% | 68.7% | 19.34% | −42.5% | 16.4% | 16.6% | 17.3% |
| No reserve | 98.1% | 26.74% | −55.8% | 22.4% | 20.9% | 22.3% |
| Original momentum | 99.2% | 17.18% | −59.2% | 10.6% | 12.7% | 13.2% |

[Order tests](orders.csv) cap submitted size at 0.1% of trailing 20-session average daily dollars divided by the decision close. Buys share prior cash pro rata at the maximum acceptable price without counting that opening's sale proceeds. A simulated fill including 25 bp has to be within the adverse-side distance from the decision close. Apply $2 fees and the previous miss and partial-fill shocks. The broker can still resize orders for cash or position constraints. Reattempt the unfilled balance at up to two more opens, keeping the initial limit and volume cap. The table shows median growth across five paths. This is a stress proxy, without intraday fills, queue position or a guaranteed terminal exit.

No single omitted ticker erased the no-reserve result. The [242 exclusion tests](exclusions.csv) remove a name wherever present without replacing it. Removing PLTR cut growth most, to 24.0%. Removing NVDA left 24.1%. The larger concern is time dependence. From 2001 through 2006 the same no-reserve rule returned only 5.5% annualized versus 5.2% for equal weight. The fixed 70% version returned 4.6%. The [alternative baskets](alternative.csv) include shifted starts and a share-volume ranking. Treat volume rankings with particular caution because split normalization can reshuffle historical share counts even when dollar turnover is similar.

## Checkpoint 4 · Defensive funds

The [328 continuous replays](allocation.csv) cover four ETF baskets, multiple schedules, sensitivity to start offsets and paired fill shocks. The research copy adds 5,764 Yahoo sessions each for IEF, TIP and SHY. All base periods run from January 2007 through December 2025 without annual account resets.

For SPY, TLT and GLD, allocate one third of each equal-weight sleeve for each positive 63-, 126- and 252-session return. The unallocated fraction goes to SHY. With 21-session rebalancing, growth was 6.99% and drawdown was 11.88%, versus 8.77% and 22.92% for simple equal weighting. Median combined growth was 6.1%. Moving the schedule by 7 or 14 sessions produced 6.7% and 6.8%. SHY is a traded bond fund and can lose money. Equal risk contribution using covariance shrunk 25% toward its diagonal offered little beyond inverse volatility for the same core basket. Expanding the asset list did not consistently improve growth.

Next checks — carry holdings and real account size across January resets, remove the most influential names jointly as a deliberately adverse diagnostic and test a trend-based exposure brake. Treat these as follow-up experiments only.

## Checkpoint 5 · Accounts carried across years

The [138 continuous tests](carry.csv) keep positions, capital and existing orders. Every January starts a fresh annual basket and signal schedule. Previous holdings must be sold through the broker, and a new decision supersedes any outstanding intent. The SPY comparison retargets SPY every 21 sessions. The brake variant starts from the five positive leaders without a reserve, then holds half in cash when SPY closes below its 200-session mean at a rebalance.

| Rule at $100,000 | Growth | Drawdown | Guarded growth | Growth excluding 10 influential stocks |
|---|---:|---:|---:|---:|
| Equal stock weight | 11.4% | −56.1% | 10.2% | 10.6% |
| Original momentum | 17.7% | −58.5% | 13.5% | 13.1% |
| Five positive leaders | 28.4% | −53.2% | 23.5% | 15.9% |
| Fixed 70% | 20.4% | −40.2% | 18.5% | 11.9% |
| Volatility target | 17.4% | −37.1% | 14.4% | 9.6% |
| SPY trend brake | 26.5% | −41.4% | 22.0% | 14.2% |

Guarded growth uses median results across five execution seeds with a 2% adverse limit, 0.1% daily volume budget, higher costs and three opening attempts. The brake's median guarded result was 21.1% at $10,000 and 23.2% at $1 million. Base and guarded runs are separate from exclusions. The omitted names were selected in hindsight for their adverse effect on the five-leader strategy. They demonstrate concentration sensitivity. No actual survivor-free returns are implied.

## Checkpoint 6 · Selecting winners and changing neural horizons

An [exhaustive split diagnostic](selection-risk.csv) compares 48,620 ways of choosing nine years out of 18 with the remaining nine. Select maximum log growth, then measure rank in the complement. The 600-way winner ranked below the median in 15.5% of splits for 2007–24 and 12.6% for 2008–25. This is a diagnostic for picking raw growth winners, a different selection rule from the frozen neighborhood contest. The splits overlap, chronology is mixed, correlated momentum rules dominate, and a high relative rank need not beat passive returns. These fractions are not probabilities of profitable live trading.

In a separate [horizon test](horizons.csv) five-year training windows and five seeds compared strong 8-unit and light 24-unit rank networks, ridge regression, within-date shuffles and plain 126-session momentum. The model target and rebalance cadence changed together. Longer forward labels overlap during fitting and stay within each year. Incomplete year-end labels are omitted from correlation scores even though signals can still trade. The 21-session variant repeats two round-two neural settings as a cross-check.

| Holding horizon | 8-unit NN | 24-unit NN | Ridge | Momentum |
|---|---:|---:|---:|---:|
| 21 sessions | 10.8% | 10.0% | 13.7% | 17.2% |
| 63 sessions | 6.4% | 8.1% | 11.2% | 15.1% |
| 126 sessions | 7.0% | 7.9% | 13.1% | 18.9% |

All six real-label neural ensembles had negative mean rank correlation. No horizon justified deploying a neural model. Counts are experiment runs, not independent observations.
