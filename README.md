# README IS WORK IN PROGRESS!

I have a cleaner, more user-friendly readme in the works, but for now, this is something I had set up earlier on in the project.


# AlgorithmicTrading

A local research workspace for historical market data, simulated portfolios, and strategy backtesting. The web UI and CLI share the same SQLite database. No brokerage account, cloud service, or paid API is required. This is a simulator, not a live execution system.

[**Strategy Lab → Event studies**](docs/articles/event-lab.md)

Compare earnings surprises and locally trained article models with price, volatility and liquidity filters. Inspect forward observations, test opening delays and export event-level results. The historical studies work offline.

[**Full articles, earnings surprises and automatic collection**](docs/articles/README.md)

The first visit to the local website each day starts a background news and price collection. Install the collector dependencies with `python3 -m pip install -e '.[articles]'` from the repository root.

Compare titles and full text on the same stories, inspect 420 simulated portfolios and see how the collector records when information first became available locally.

[**News, commentary and forum sentiment**](docs/sentiment/README.md)

The research tools score title tone, unusual attention and disagreement, and capture fresh RSS observations by first-seen time. The historical comparisons found no consistent improvement after execution costs.

[**Yahoo market features and matched results**](docs/market-features/README.md)

Eight lagged inputs from five ETFs, VIX and the 10-year Treasury yield are available in the research tools. The combined model trailed the original in both holding regimes.

[**Turnover, holding periods and new strategies**](docs/turnover/README.md)

Try **Selective ridge**, **Timed ridge** and **ETF efficiency** in Strategy Lab. Lower turnover improved several historical results, but most exposure in the highest-return stock rule came after ten sessions. All six rules that rotated out of existing positions every five sessions lost money at the median under simulated execution stress.

[**Short-term study and leakage tests**](docs/short/README.md)

Strategy Lab now offers ETF ridge, Stock ridge, Short ETF momentum and Short SPY brake. Ridge fits from scratch at each decision and forecasts the next 1–10 sessions. None of the initial short-term settings beat equal weight under median execution stress.

[**Second study and findings**](docs/round2/README.md) · [Interactive parameter grid](docs/round2/explorer.html)

The second study contributed six research presets. Four experimental rules add rank retention, volatility targeting, SPY-based cash reserves and multi-horizon ETF trend allocation. The 600-configuration study found no reliable excess return after correcting for the search.

[**Strategy defaults and holdout results**](docs/tuning/README.md)

The latest search compared 131 configurations across 25 strategies. Short-term ridge and regime rotation passed both validation windows. Both trailed their original defaults under ordinary fills in January–November 2026. In Strategy Lab, select a strategy for the new defaults or open **More strategy presets** to compare **Original ETF ridge** and **Original rotation**.

[**Regime rotation and comparison with SPY**](docs/regimes/README.md)

Choose **Regime rotation** in Strategy Lab to blend momentum, defensive funds and short-term reversal. Open **Full report → Market regime decisions** to see what changed at each review. The simpler SPY trend brake performed better in the historical comparison.

[**Strategy evaluation and paper-trading plan**](docs/robustness/README.md) · [Interactive comparison](docs/robustness/compare.html)
The 2007–2025 study compares every strategy against matched controls, with five seeds, delayed and incomplete fills, and shuffled neural labels. Relative momentum and three-ETF allocation warrant prospective tests. No strategy established a reliable excess return.

For invited remote users, follow the separate [secure hosting setup](docs/hosting.md).
Hosted mode adds managed login with required MFA, explicitly provisioned private
workspaces, and operator account/backup tools. Cloudflare Access and identity-provider
configuration are required before going online. Do not publish the local server;
it now accepts loopback bindings only. See the [security boundary](docs/security.md).

## Choose a workflow

Start with **Overview**. A new workspace automatically downloads daily prices for SPY, QQQ, TLT and GLD. Once you have data, choose a path below.

```mermaid
flowchart TD
    A["Overview · Starter prices load automatically"] --> B["Market · Plot a symbol and check dates"]
    B --> C["Strategy Lab · Test a trading rule"]
    B --> D["Portfolios · Create a simulated account"]
    C --> E["Run Library · Compare saved backtests"]
    D --> F["Trade ticket · Place a simulated trade"]
    F --> G["Inspect · Review holdings and cash as of a date"]
```

For a first backtest, open **Market baseline** under **Strategy presets** on Overview. Use SPY, keep the default starting cash and choose a year to test. **Check data** tells you whether the selected symbols have prices for that window.

```mermaid
flowchart TD
    A["Strategy Lab · Check data"] --> B{"Enough price history?"}
    B -->|Missing history| C["Automatic download and coverage check"]
    C -->|Available| E
    C -->|Still missing| D["Review excluded symbols or adjust dates"]
    D --> A
    B -->|Ready| E["Run backtest"]
    E --> F["Run Library · Open the report"]
    F -->|Try another setting| G["Rerun · Edit one input"]
    G --> A
    F -->|Two to four saved runs| H["Compare selected"]
```

To see how fees affect performance, use **Rerun**, change only **Fee / order ($)** under **Costs & risk**, then run again. In **Run Library**, check both rows and choose **Compare selected**. Compare net return and maximum drawdown over the same dates. On **Overview**, switch between **Value** and **Drawdown** to see when the latest portfolio fell below its previous peak.

## 1. Start the workspace

Requires Python 3.11 or newer. Run from this directory:

```bash
python3 -m algotrading market init
python3 -m algotrading ui serve
```

Open **http://127.0.0.1:8000**. Stop the server with **Ctrl+C** in its terminal. If the port is occupied, use `--port 8001`. The UI includes a dark/light theme toggle and a short reference panel.

Data is stored in `data/trading_simulator.sqlite3`. Use `python3 -m algotrading --db /path/to/research.sqlite3 ...` to use another database. Existing databases migrate automatically without deleting portfolios or market data.

## 2. How market updates work

Open the dashboard to catch up on daily prices. It checks again every 15 minutes while open, when you return to the tab and when the browser reconnects. Closing the dashboard pauses scheduling until your next visit. The CLI uses the same cache and can also sync independently.

- **Overview** starts with SPY, QQQ, TLT and GLD. Active symbols with cached prices update in batches of 50. Each request overlaps the last week of stored prices to pick up recent corrections.
- **Market** fetches uncached history when you plot a symbol. **Strategy Lab** checks the basket, benchmark and indicator warm-up period before running. The **Trade ticket** checks the requested date before recording a simulated trade.
- **Data sync** shows progress and lets you cancel, request a custom range or force a refresh. Cached prices remain available during outages. Check individual symbol dates under **Market** for coverage.

These are daily bars. The cutoff advances at 22:00 UTC on weekdays. Holidays and delayed quotes can leave the last price earlier than that cutoff. Background checks wait two hours before requesting a missing close again. Previously cached Nasdaq rankings refresh after 24 hours.

CLI alternative:

```bash
python3 -m algotrading market sync --symbols SPY QQQ IWM TLT GLD EFA EEM --from 2023-01-01 --to 2025-12-31
python3 -m algotrading market coverage
```

Yahoo downloads are sequential. Individual failures are reported while the remaining symbols continue; `--fail-fast` restores stop-on-first-error behavior. `--force` refreshes the requested range, not the entire database. It does not delete unrelated data.

Add or deactivate symbols at any time:

```bash
python3 -m algotrading market add-symbol VOO --name "Vanguard S&P 500 ETF" --asset-type etf
python3 -m algotrading market remove-symbol VOO
```

Deactivation retains historical prices and trades. Downloads require an internet connection; cached research works offline.

The bundled universe now includes roughly 1,500 companies, plus market ETFs. Refresh company rankings or expand further from **Market > Symbol universe**:

```bash
python3 -m algotrading market cap-refresh
python3 -m algotrading market expand --count 1500
python3 -m algotrading market sync --symbols @top500 --from 2000-01-01 --to 2025-12-31
```

Market caps come from [Nasdaq's public US-listed stock screener](https://www.nasdaq.com/market-activity/stocks/screener), cached locally for 24 hours. Expansion preserves deactivated symbols. Prices for newly listed symbols load as you use them.

## 3. Run a baseline, then a strategy

Open **Strategy Lab**, select a preset, choose dates and capital, and use **Check data** before **Run backtest**. The return panel updates daily, activity shows trades/decisions, and the equity chart updates at a limited rate. Cancel is cooperative; cancelled backtests leave no partial portfolio.

CLI alternatives:

```bash
python3 -m algotrading backtest run buy-and-hold --symbols SPY --from 2024-01-01 --to 2025-12-31 --cash 100000
python3 -m algotrading backtest run dual-momentum --symbols SPY QQQ IWM EFA EEM TLT GLD --from 2024-01-01 --to 2025-12-31 --lookback-days 252 --skip-days 21 --rebalance-days 21 --top-n 3
python3 -m algotrading backtest run inverse-volatility --symbols SPY TLT GLD --from 2024-01-01 --to 2025-12-31 --lookback-days 63
python3 -m algotrading backtest run momentum --symbols @universe --from 2024-01-01 --to 2025-12-31 --max-position-pct 15 --cash-reserve-pct 5 --rebalance-tolerance-pct 0.5
```

Default backtest execution is **next-session adjusted open**, with **$1 commission per fill and 5 basis points of slippage**. Both are configurable. Orders are resized for available cash and position limits; missing execution-session prices produce explicit skipped-order events.

Use `--check-only` to check parameters and coverage without creating a run. A terminal updates daily progress on one line; redirected output includes daily values only with `--daily-progress`.

### Choose a backtest universe

In **Strategy Lab → Symbols**, enter tickers separated by spaces or choose one keyword. **Check data** shows the starting members and any missing prices before you run.

| Selection | At the start | During the backtest |
| --- | --- | --- |
| `@top100` | Rank eligible companies by USD market cap using the latest snapshot on or before the start, at most seven calendar days earlier. | Keep the same basket. Later IPOs and changes in rank never replace an exit. |
| `@liquid100` | Rank tracked stocks by average daily dollar volume over the previous 30 sessions. | Keep the starting basket fixed. |
| `@volume100` | Rank tracked stocks by average daily shares traded over the same 30 sessions. | Keep the starting basket fixed. |
| `@universe` | Include active symbols and recorded listings that overlap the test window. | New listings become eligible when priced, subject to the strategy’s warm-up and rebalance rules. |
| `AAPL MSFT` | Use the specified tracked tickers. | Respect recorded listing and exit dates. |

Replace 100 with any positive whole number, such as `@top25`, `@liquid50` or `@volume200`. Strategy presets without a specific basket default to `@liquid100`. Known ETFs are excluded from stock rankings. Market-cap rankings also exclude known duplicate share classes. A missing ranking, too few eligible stocks or a ranked member with no prices during the test blocks the run.

#### How trading activity is measured

Strategy Lab checks Yahoo history automatically. For each of the last 30 observed sessions **strictly before** the start date, `@liquidN` multiplies that day's closing price by its share volume, then averages the 30 products. `@volumeN` averages just the share counts. Alphabetical ticker order breaks ties.

The simulator looks back up to 60 calendar days and requires the final session to fall within seven days of the start. Only tracked stocks with all 30 observations and positive total volume qualify. Check the qualifying count before running. Missing histories and delisted stocks can bias either ranking.

The CLI ranks cached Yahoo data. For example, with pre-start history available, run `python3 -m algotrading backtest run momentum --symbols @liquid100 --from 2025-01-01 --to 2025-12-31`. The separate `market sync` command uses the same pre-start activity window for these selectors and current active-company rankings for `@topN`.

#### Historical rankings and exits

The app saves the first successful Nasdaq refresh each day by UTC retrieval date. This date may differ from the underlying quote date. Choose **Historical rankings** to see available dates or import older data. The app never substitutes a later ranking for an earlier start. For example, a January 5 snapshot cannot determine a January 2 basket.

Use **Import rankings** or run `python3 -m algotrading market cap-import history.json`. This small fictional file illustrates the format.

```json
{
  "source": "Example only",
  "snapshots": {"2024-01-02": {"AAA": 1000000, "BBB": 2000000}},
  "listings": {
    "AAA": {"listed_on": "2022-01-04", "exit_on": "2024-07-05", "exit_price": 0},
    "CCC": {"listed_on": "2024-03-01"}
  }
}
```

Supply complete USD equity rankings for each date, listing records, or both. An import replaces each supplied date and each supplied ticker’s listing record. Only one listing period per ticker is supported. In this example, CCC can join `@universe` in March but cannot join January’s `@top2`. On the first non-trading date for AAA (`exit_on`), any holding settles at `exit_price` USD per adjusted unit without fees or slippage. Zero records a total loss. A gap in quotes alone never triggers an exit.

Starting cash can be any positive balance, including `10000`, `12345.67`, or `0.50`. Very small balances may afford no whole-unit positions.

## 4. Inspect and compare results

**Run Library** opens saved reports with equity/benchmark charts, drawdown, monthly returns, profit attribution, execution assumptions, and data warnings. Select two to four runs with matching test dates to compare them. **Rerun** restores settings; export buttons download CSV equity or a full JSON report.

```bash
python3 -m algotrading backtest list
python3 -m algotrading backtest show 1
python3 -m algotrading backtest export 1 --format csv --output data/run-1.csv
python3 -m algotrading backtest export 1 --format json --output data/run-1.json
```

Existing runs are labeled **Legacy execution**. They retain their historical summaries; rerun them to apply the corrected engine. Newly completed portfolios are read-only and preserve daily marks even if market data is refreshed later.

## 5. Track a manual portfolio

Create a portfolio in **Portfolios**, select it, and use the trade ticket. Manual trades require an exact stored session and chronological entry.

```bash
python3 -m algotrading portfolio create --name demo --cash 100000
python3 -m algotrading portfolio buy demo SPY --shares 10 --date 2024-03-01
python3 -m algotrading portfolio sell demo SPY --shares 5 --date 2024-06-03
python3 -m algotrading portfolio value demo --date 2024-12-31
python3 -m algotrading portfolio audit demo --date 2024-12-31
```

Cash, realized P&L, and cost basis are reconstructed from the ledger. Holdings and trades are sortable and paginated. Deleting a portfolio also deletes its linked reports; deleting only a run summary retains its portfolio.

## Research limitations

Adjusted prices embed corporate actions; share counts are normalized simulation units, not a broker-accurate split/dividend ledger. Incomplete historical rankings, listing events or price histories can cause survivorship bias. Missing held prices are carried forward and flagged. There is no liquidity/market-impact model, borrow, taxes, intraday execution, or cash interest. Historical profitability is not guaranteed to persist.

Neural strategies now use pretrained, purged walk-forward ensembles covering 1996-2026. The 2024 start-date restriction is gone. Each year uses three models trained and validated only on earlier outcomes. Missing model years produce no neural selections, with a warning; there is no future-trained fallback. Neural backtests use frozen weights. The separate short-ridge strategy trains during each simulation. See [the neural training and viability assessment](nn_viability.md).

## 6. Retrain neural models offline

This is optional: trained artifacts are bundled. To reproduce training or extend fold coverage, install the training extra and sync sufficient older data first:

```bash
python3 -m pip install -e '.[training]'
python3 -m algotrading model train --from 1990-01-01 --to 2026-09-06 --first-test-year 1996 --last-test-year 2026 --epochs 40
python3 -m algotrading model audit
python3 -m algotrading backtest run nn-pattern --symbols MSFT AAPL JPM XOM JNJ PG --from 2007-01-01 --to 2009-12-31 --cash 10000
```

Training takes a consistent temporary database snapshot. It uses date-grouped, label-purged splits; prior-year validation; expanding, 10-year, and 5-year histories; AdamW weight decay; dropout; early stopping; and equal-year training weights. Test outcomes never choose weights or epochs. More folds reduce some evaluation weaknesses but cannot eliminate overfitting, survivorship bias, or repeated-research bias.

## Development and references

```bash
python3 -m unittest discover -s tests
python3 -m compileall -q algotrading
python3 tools/benchmark.py --db data/trading_simulator.sqlite3
```

The benchmark uses an isolated temporary database copy; it does not modify your research history. Runtime has no required Python dependencies. Lucide icons are vendored locally with their license.

- [Command and Python API reference](help.md)
- [Current specification](spec.md)
- [Verification notes](docs/validation.md)
