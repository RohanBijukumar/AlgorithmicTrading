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
