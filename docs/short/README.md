# Short-term strategies and leakage checks

**Keep these rules experimental.** Across 2007–2025, none of 32 ETF settings or 14 stock settings beat their own equal-weight benchmark under the median execution stress scenario. Most of the strongest stock ridge result disappeared from transaction costs alone. All periods have been examined in previous research. These are exploratory comparisons, with no unused holdout.

[ETF accounts](accounts.csv) · [Stock accounts](stocks.csv) · [Cost-only accounts](costs.csv)

## Five-session stock decisions

Annualized growth and peak-to-trough losses on continuous $100,000 accounts. The comparator rebalances every 21 sessions. The stock list refreshes from the previous 30 sessions of dollar volume before each January. The strategy clock restarts each January while holdings and cash carry over.

| Rule | Base | Worst base drawdown | Higher costs alone | Median stress |
|---|---:|---:|---:|---:|
| Equal weight, 100 stocks | 11.38% | −56.05% | 10.46% | 10.22% |
| Ridge, 252 training sessions | 17.11% | −62.64% | −2.62% | −3.37% |
| SPY trend brake | 14.14% | −57.68% | 4.91% | 7.34% |
| Volatility target | 7.45% | −26.81% | 1.48% | 1.92% |

The ridge rule traded about 82 times mean account value per year, counting both buys and sells. Raising the commission from $1 to $2 and slippage from 5 to 25 basis points per side removed 19.73 percentage points of annualized growth. All five fully stressed ridge runs lost money. Execution constraints sometimes improve realized results by skipping trades, so the difference between the last two columns is path dependent. Extending the 252-session ridge forecast to ten sessions reduced baseline growth to 3.42%.

The best stressed short stock rule in this grid was the five-session SPY brake. The best stressed ETF rule was ten-session buffered momentum with 30% cash. It returned 6.03% annually with a −17.65% drawdown at baseline and 2.70% under stress. Equal-weight ETFs returned 10.36% with a −45.22% drawdown and 10.15% under stress. Five-session ETF ridge with 252 training sessions returned 7.76% at baseline and −5.92% under stress. SPY buy-and-hold returned 10.67% at baseline.

## Refit and trade timing

Choose **Strategy Lab → Research presets**. ETF ridge and Stock ridge use a 252-session training window. Selecting Short-term ridge directly starts at 126. Short ETF momentum and Short SPY brake load the two risk controls above. A single app run fixes its initial ranked list and uses ordinary next-open fills. Only the research scripts refresh January baskets and simulate impaired fills.

```mermaid
flowchart LR
    A[Historical close and features] --> B[Enter at next open]
    B --> C[Exit H sessions later]
    C --> D{Exit before decision day?}
    D -->|Yes| E[Fit fresh ridge model]
    D -->|No| F[Exclude sample]
    E --> G[Score at decision close]
    G --> H[Orders for next open]
```

* Each fit uses only aligned, contiguous histories through the decision close. Features are 1-, 5- and 20-session returns, intraday return and high-low range divided by close. No pretrained weights, current sector labels or news enter the new strategy.
* H is the rebalance interval. Training samples are spaced H sessions apart. Their target is adjusted open-to-open return less the eligible group's mean for that interval. The latest exit is the prior session. Normalization uses training rows only. Ridge penalizes standardized slopes by the row count in the sum-of-squares objective. The common intercept cannot change the ranks.
* Buy up to four leaders in equal slots. A leader can remain invested across decisions. H is a forecast horizon, not a mandatory exit. Missing slots stay in cash. The saved run summary records each fit's decision, last label, sample count and coefficients under `rolling_fits`.
* Regression tests perturb future prices and extend the end date, compare earlier weights and wealth, perturb the current open, reject misaligned dates, and block registry loads. The separate hybrid strategy now initializes from first-session instruments and settles recorded exits in its comparison accounts. Legacy neural fold dates must be canonical calendar dates.

## Experiment design and limits

The fixed ETF basket comprises SPY, QQQ, IWM, TLT, GLD, XLE, XLF, XLI, XLK, XLP, XLU, XLV and XLY. The ETF grid crosses 1, 3, 5 and 10 sessions with three ridge training windows (63, 126 and 252), five-session reversal, 20-session momentum and three variations on 20-session momentum. The variations skip one session and retain incumbents through rank six. They use a 30% reserve, 15% volatility target over 20 sessions, or 50% reserve below SPY's 50-session average. Stock follow-ups use 5 and 10 sessions and omit the shortest training window.

The 204 ETF and 90 stock accounts each use either base execution (seed 0) or one of five stress seeds (7, 19, 42, 71, 113). Four additional stock accounts isolate higher costs. The model is deterministic. Seeds change fills only. Stress adds prefunding, a 2% adverse price limit, a 0.1% trailing dollar-volume cap, 5% missed orders and 10% partial orders. Unfilled orders last up to three opens or the next decision. Terminal holdings are marked at closing prices without liquidation. CSV returns are fractions. Early and later columns cover 2007–2019 and 2020–2025.

Yahoo history can be revised, historical listings are incomplete and the ETF basket was chosen retrospectively. The stock panel trains on the symbols eligible at the decision, including for earlier training rows. This reconstructs the decision from information then observable in the cache, but cannot establish historically complete membership or prices as originally published. Adjusted-unit rounding can change after revisions. Missing prices can leave stale marks. Simulated stress probabilities are assumptions. The original longer-signal studies used different settings and some charged terminal liquidation costs.

## Reproduce

With NumPy and the original local Yahoo snapshot at `data/research/snapshot.db`, run the following from the repository root. A different snapshot may change results.

```sh
python3 -m tools.short_study
python3 -m tools.short_stocks
python3 -m tools.short_stocks --costs-only
```

The next experiment should freeze a turnover limit and minimum forecast advantage before collecting new paper quotes and fills. Compare them prospectively with the same equal-weight controls. No live orders were placed.
