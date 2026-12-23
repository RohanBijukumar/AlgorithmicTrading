# Does reading the full article help a five-session trade?

Full text improved the median result on matched stories. **Every strategy lost money at the median under execution stress.** These experiments remain separate from the trading defaults.

## Same stories, different inputs

The [US financial news archive](https://huggingface.co/datasets/gowthamgoli/Us_Financial_news_dataset) supplied 306,242 rows. The downloaded file ends in May 2018. Requiring at least 80 words, a single mapped company in the title and deduplication left 10,033 articles. The liquidity and trading-history filters yielded 2,698 matched stock-days. Body tone averages sentence scores from a fixed financial vocabulary. Pattern matching extracts events without pretrained weights.

[Portfolio returns](body-accounts.csv) cover January through June 2018, allowing time for May positions to close. These are six-month returns.

| Input | Base | Higher costs | Execution stress |
|---|---:|---:|---:|
| Title | −4.50% | −10.76% | −5.18% |
| Full text | +1.12% | −6.73% | −3.77% |
| Full-text guidance | −4.68% | −5.76% | −4.91% |
| Full-text tone against recent price direction | +0.10% | −6.33% | −3.68% |

Exposure differed across rules. Missed fills can avoid losing trades. Neutral body scores also outperformed positive scores on average over five sessions, so a simple increase in tone did not reliably predict higher returns.

## Longer headline comparison

The body archive lacks reliable publisher attribution. We used 426,807 deduplicated [tagged headlines](https://www.kaggle.com/datasets/miguelaenlle/massive-stock-news-analysis-db-for-nlpbacktests) for the longer test. [Annualized returns](accounts.csv) cover 2012–2019. Sparse signals often left almost all capital in cash.

| Input | Base | Higher costs | Execution stress |
|---|---:|---:|---:|
| Tone | +4.05% | −10.42% | −10.45% |
| Guidance change | −0.33% | −1.03% | −0.86% |
| Guidance reversal within 252 sessions | −0.01% | −0.06% | −0.06% |
| EPS guidance midpoint vs quoted consensus | −0.03% | −0.06% | −0.03% |
| Reported EPS vs quoted estimate | +0.21% | −0.59% | −0.59% |
| Growth in publisher count | +0.45% | −0.91% | −1.48% |
| Tone opposite five-session price move | +2.68% | −5.23% | −7.02% |
| Tone weighted by publisher accuracy | +4.10% | −10.79% | −11.03% |

[Event returns](events.csv) measure adjusted open-to-open performance minus SPY before costs. Over five sessions, 317 EPS beats averaged +0.216 percentage points and 38 misses averaged −0.606. Only 15 above-consensus guidance events qualified. Estimates come from the text itself and may refer to a different period or accounting basis.

Publisher acceleration compares distinct domains mentioning a topic in three sessions with the preceding three, requiring two recent domains. Topics include earnings, legal issues, acquisitions, products and capital returns. Syndication and shared ownership can inflate independence. Publisher accuracy uses (correct directions + 10) / (settled predictions + 20). A prediction made at session i enters at i+1 and exits at i+6. It first affects weights at i+7.

## Does unusual discussion precede a breakout?

In the [WallStreetBets archive](https://www.kaggle.com/datasets/gpreda/reddit-wallstreetsbets-posts), a spike required at least two single-cashtag mentions in three calendar days ending two days before the decision and at least three times the preceding 21-day rate. A breakout required one of the next five adjusted opens to exceed the prior 20-open high through the decision.

[February–August 2021 results](discussion.csv) show breakouts on 27.66% of 141 spike days across 38 stocks versus 32.88% of 22,298 other stock-days. Removing GameStop reduced average five-session spike excess return from +0.478 to +0.053 percentage points. These overlapping observations are descriptive.

## Timing and execution

```mermaid
flowchart LR
    A[Archive publication date] --> B[Wait two calendar days]
    B --> C[First eligible session close]
    C --> D[Next open order attempt]
    D --> E[Five-session outcome]
    E --> F[Update publisher accuracy next session]
```

Each January, select 100 stocks by trailing 30-session dollar volume. Each $100,000 account ranks positive signals every five sessions, with four equal slots and cash for vacancies. Each row reports medians across five calendar offsets. Stress adds five execution seeds per offset. The 420 paths reuse the same histories.

Base fills cost $1 plus 5 basis points. Higher costs use $2 plus 25 basis points. Stress adds prefunding before sales, a 2% adverse price limit, a 0.1% dollar-volume cap, missed and partial fills and up to three opening attempts.

The archive lag cannot establish original availability or undo revised stories. Retrospective company matching, missing delisted securities, revised price histories and repeated testing can all bias results. The next test should freeze the rules and evaluate only newly observed events, excluding the initial collection backlog.

## Automatic collection

Open the local website to start one background collection on the first visit of each server-local calendar day. Install the dependencies once with `python3 -m pip install -e '.[articles]'`. The website uses the research folder beside its market database. The paths below assume the default database.

The server records the attempt in `research/articles/daily.db` before fetching anything. Other tabs, refreshes and server restarts share that record. Partial failures count for the day. See Event studies for the latest collection time and feed errors. A tab left open overnight does not start collection until you open or reload the site again. Days without a visit are skipped.

- [PR Newswire financial releases](https://www.prnewswire.com/rss/) are parsed in full. The collector keeps fingerprints, timestamps and features in `data/research/articles/forward.db`. A single explicit exchange ticker is required for symbol attribution.
- Google News RSS supplies headlines for AAPL, MSFT, NVDA, TSLA, AMZN, GOOGL, META and AMD in `data/research/text/observations.db`. Older observations retain their original features. Forum data is historical only.

Use first observation time for forward tests. Both databases record polls. A rolling feed can drop items between polls even if requests succeed. Check for gaps before evaluating results.

## Reproduce the historical studies

Use the frozen local market database at `data/research/snapshot.db` and the source archives from the [sentiment study](../sentiment/README.md). The raw inputs are excluded from Git. [Coverage and file checksum](coverage.json) identify the body archive.

```sh
mkdir -p data/research/articles
curl -fsSL --max-time 300 https://huggingface.co/datasets/gowthamgoli/Us_Financial_news_dataset/resolve/main/Us_financial_news_dataset.csv -o data/research/articles/us.csv
python3 -m tools.text_signals
python3 -m tools.forum_study
python3 -m tools.article_features
python3 -m tools.article_study
python3 -m tools.forum_breakout
```
