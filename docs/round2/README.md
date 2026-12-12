# Second strategy study · running report

**Decision before results** — keep capital off the line. The [first study](../robustness/README.md) found intriguing momentum returns, large drawdowns and unconvincing neural evidence. This round uses the same frozen Yahoo sample, so all findings are retrospective.

## Search plan

1. Use 2007–2014 for initial comparison, 2015–2019 for validation and 2020–2025 as a later audit. These years have been examined before. Freeze each family's parameters without looking at that family's audit scores. Keep the entire grid and quantify selection risk. Compare annual liquid-100 portfolios with their equal-weight and default momentum controls.
2. Test relative momentum, skip-period momentum, rank retention to reduce churn, and exposure limits based on observed volatility. Vary windows, holdings and cadence. Score development using median annual log growth less a penalty for the worst drawdown. Require stable neighboring configurations. Challenge finalists with the existing delayed and impaired execution paths and five common random seeds.
3. Refit stock rankers on prior annual liquidity cohorts. Use within-date ranks of forward returns, features observed through the close, year-bounded targets and previous-year early stopping. Cross 5/10 years of history, 8/24 hidden units and two optimizer/regularization profiles. Fit five seeds and a matched within-date shuffled target control. Compare rank correlations and actual portfolio returns. Keep weights out of production until there is independent evidence.
4. A distribution of good outcomes matters more than the single highest return. Maintain a prospective paper trial as the next gate. Historical grid search cannot establish live profitability or reconstruct missing delistings.

Current checkpoint — protocol fixed, new tests pending.
