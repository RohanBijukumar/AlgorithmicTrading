# How long did the five-session strategies actually hold?

**The strongest return relied on keeping positions.** Requiring a half-percentage-point forecast advantage to replace a stock cut baseline annual trading volume from 82 to 18 times average account value. The four-stock version beat equal weight in 21 of 25 stressed comparisons from 2007–2025. Its worst drawdown was 84%. It lagged equal weight in the earlier six years and lost most of its return when required to start exiting after ten sessions.

[Matched results](summary.csv) · [Holding periods and controls](holding.csv) · [Earlier years](early.csv) · [Fresh positions](events.csv)

## Stock results

Each entry is the median annualized growth rate over five decision schedules. Stress combines all 25 schedule and fill-seed combinations. Worst drawdown is the deepest peak-to-trough loss in any stress run. The schedules share most observations, so the 25 comparisons are correlated. None of these dates is a new holdout.

| Strategy | Baseline | Higher costs | Execution stress | Worst stressed drawdown |
|---|---:|---:|---:|---:|
| 100 stocks equally weighted | 11.83% | 11.56% | 11.40% | −55.60% |
| Ridge, four stocks, no threshold or band | 10.33% | −9.15% | −8.05% | −97.35% |
| Ridge, four stocks, band only | 10.33% | −9.00% | −7.97% | −97.25% |
| Ridge, four stocks, 50 bps | 19.52% | 15.94% | 20.61% | −84.34% |
| Ridge, four stocks, 100 bps | 19.09% | 17.88% | 15.76% | −88.02% |
| Ridge, four stocks, 200 bps | 20.16% | 19.75% | 19.27% | −88.45% |
| Ridge, ten stocks, 100 bps | 14.90% | 14.49% | 13.72% | −75.98% |

The original four-stock schedule reproduced the previous 17.11% baseline result exactly. Changing its start by a few sessions reduced the median to 10.33%. Even with the 50 bps threshold, individual schedules produced median stressed growth ranging from 11.63% to 26.64%. The 200 bps variant ranged from 0.15% to 21.96%. Higher costs and different fills change which stocks remain in the account, so stressed growth can exceed baseline growth.

## What explains the gains?

* The 50 bps rule beat the shuffled control in 23 of 25 comparisons. The control reassigned the same score distribution using a seeded ordering within each year. Changing eligibility can also change assignments.
* Ranking by highest trailing volatility and assigning the same sorted forecast values produced **27.44%** median growth and a worst drawdown of **88.89%**. Ridge beat this control in just 9 of 25 comparisons. This leaves substantial doubt about how much of the gain came from predicting returns. This control retains the model's score dispersion.
* The 50 bps rule's median completed holding period was 15 sessions. About 81.63% of invested exposure occurred beyond session ten. For ten stocks at 100 bps those figures were 60 sessions and 96.35%. Exposure is measured by summing daily position weights. Completed durations exclude positions still open at the end.
* For the four-stock 50 bps rule, requesting exits at the first rebalance reaching 10 or 20 sessions yielded 0.45% and 11.95% median growth respectively. A 30% reserve yielded 14.87%. Scaling exposure toward 20% annualized volatility using 20 sessions yielded 10.34%, with a worst drawdown of 56.97%. Resizing does not restart holding age. Delayed or failed sales can extend the holding period.
* On 2001–2006, the 50 bps rule returned 2.35% under stress versus 6.55% for equal weight. Ten stocks at 100 bps returned 8.40%, with a worst drawdown of 70.58%. These were follow-up checks on previously viewed data.
* Across 13 ETFs, four-fund trend efficiency returned 10.99% under stress versus 10.08% for equal weight. The ten-fund variants allow incumbents to remain anywhere in the 13-fund ranking. They largely retain an initial allocation. The analogous four-stock efficiency strategy returned only 2.52%.

## Starting fresh every five sessions

These research-only rules exclude all current holdings at each decision. They buy up to four new names in equal slots and leave unfilled slots in cash. The median completed position lasted five sessions under stress. The six signals and the random comparator all had negative median stressed growth. The rare market-drop rule had only 6.53% median average exposure, which makes its smaller loss difficult to compare directly with more fully invested rules.

| Entry rule | Baseline | Higher costs | Execution stress |
|---|---:|---:|---:|
| Highest prior volatility | 12.10% | −10.68% | −2.94% |
| Large one-day gain | 0.82% | −9.96% | −7.28% |
| Large dip after a rise | 2.08% | −3.72% | −3.70% |
| Break above prior highs | −1.39% | −29.68% | −18.24% |
| Buy below prior lows | 10.83% | −4.38% | −4.96% |
| Buy dips during a market drop | 2.49% | 0.99% | −0.29% |
| Random selection | 3.99% | −23.28% | −22.03% |

Large moves exceed or equal twice the prior 20-session daily standard deviation with a 0.5% floor. A dip after a rise requires positive prior 20-session performance. Breakouts and lows compare today's close with the preceding 21 closes. Market drops require a five-session SPY loss of at least 3% and a stock loss of at least one prior daily standard deviation. These trades use no resizing band.

## Strategy Lab

Use **Research presets → Selective ridge**, **Timed ridge** or **ETF efficiency**. The switch threshold gives eligible holdings a score bonus. A 50 bps threshold requires a challenger to beat a held forecast by more than 0.50 percentage points. The 2% band suppresses small resizing orders. The exit timer and volatility scaling default to off. A regular app run uses a fixed initial ranked basket and next-open fills. The research tools refresh membership each January and simulate execution stress.

Trend efficiency divides net movement by total absolute movement. Trend pullback subtracts the latest three-session return from the preceding return in the 20-session window and scales by realized daily volatility with a 0.5% floor. Both retain incumbents within the top three times the target count. Momentum and low-volatility controls use the same retention rule. The model trains anew on the trailing 252 sessions of eligible history and excludes label exits on or after the decision. See the [original signal and label definition](../short/README.md).

## Research design

The primary grid was committed before inspecting returns. The holding, volatility, earlier-year and event studies are exploratory follow-ups. All accounts start with $100,000. January resets the decision schedule for both baskets. Offsets 0–4 set the first signal of the year and recur every five sessions. The starting stock list uses the previous 30 sessions of dollar volume. ETF membership is the same as in the previous study. Equal weight uses a 0.2 percentage point drift band so it can enter 1% positions. Active portfolios use a two percentage point band unless noted.

Seed 0 uses $1 commission and 5 bps per side. Seed −1 uses $2 and 25 bps. Positive seeds add prefunding, a 2% collar, size limits, missed and partial executions and up to three opening attempts as in the prior study. Prefunding prevents buys from immediately reusing sale proceeds. The impaired fills are scenarios, not calibrated broker observations. Terminal holdings are marked at the close. CSV returns and drawdowns are fractions. The main split is 2007–2019 and 2020–2025. For the early test the split is 2001–2003 and 2004–2006.

Yahoo revisions, missing delistings, retrospective ETF selection, repeated testing, adjusted share units and the absence of intraday quotes limit inference. The simulator pays no interest on cash. No pretrained weights or brokerage orders were used.

## Reproduce

Run with NumPy and the same local Yahoo snapshot at `data/research/snapshot.db`. The snapshot is excluded from Git.

```sh
python3 -m tools.turnover_study
python3 -m tools.turnover_control
python3 -m tools.turnover_report
python3 -m tools.switch_study
python3 -m tools.switch_early
python3 -m tools.event_study
```
