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
