# Is text useful for five-session stock forecasts?

**Keep the price model as the control.** News tone alone reduced median stressed growth. Unusual attention and conflicting headlines sometimes helped with timed exits, but did not produce positive median growth there. The small forum sample was sensitive to GameStop.

[Matched summary](summary.csv) · [420 accounts](accounts.csv) · [Forum events](forum.csv) · [Forum summary](forum-summary.json) · [Coverage](coverage.json)

## News and commentary, 2012–2019

The [financial headline archive](https://www.kaggle.com/datasets/miguelaenlle/massive-stock-news-analysis-db-for-nlpbacktests) contains Benzinga and partner headlines, including Seeking Alpha, GuruFocus and Zacks. Across the archive, 276,354 Benzinga and 189,522 partner titles survived the date, tracked-symbol, single-tag and duplicate checks. Within each source group, repeated normalized titles on the same day count once. Identical titles tagged to multiple stocks are excluded. Articles may still be syndicated between groups. Only each year's January liquidity selection enters the account study.

Each title receives a +1, 0 or −1 score from a small hand-written finance and forum vocabulary with local negation handling. It can miss irony, entities, quotations and whether a story is about a past price move. These are title signals. Full articles, user identities, comment counts, edited bodies and votes are excluded. No pretrained weights are used.

For each stock, each source group contributes three features over seven calendar days ending **two calendar days before** the decision. This delay allows for unreliable publication times. It cannot verify historical availability or rule out later headline edits.

* Tone is positive minus negative count divided by total titles plus two.
* Attention is log(1 + title count) minus log(1 + prior 28-day count / 4).
* Disagreement is twice the smaller of the positive and negative counts divided by total titles plus two.

The model refits every five sessions on the previous 252-session training span. It uses four slots, a 50 bps switching threshold and a two percentage point resizing band. All headline variants add inputs to the same price features. Stress uses the [prior study's costs, prefunding, collars, missed orders and partial fills](../turnover/README.md). Each group has five decision offsets and five stress seeds, plus baseline and higher-cost runs at each offset. The paths overlap. The dates were previously examined.

| Extra text inputs | Median stressed annual growth | With ten-session exit review | Timed wins vs price out of 25 |
|---|---:|---:|---:|
| None | 14.20% | −0.05% | — |
| Tone from both sources | 12.33% | −4.37% | 8 |
| Attention and disagreement | 13.57% | −0.53% | 16 |
| Benzinga only | 12.73% | −2.79% | 14 |
| Partners only | 13.12% | −2.09% | 8 |
| All six | 14.06% | −3.75% | 9 |

The median paired improvement for timed attention and disagreement was 0.72 percentage points. The separate medians above can move in the opposite direction because the middle observation differs between strategies. Multiple testing, overlapping schedules, missing historical listings and revised prices limit confidence. The no-timer runs keep most exposure beyond ten sessions.

## Forum event study, January–August 2021

The [WallStreetBets archive](https://www.kaggle.com/datasets/gpreda/reddit-wallstreetsbets-posts) contains 53,187 posts. We kept 2,392 deduplicated titles with one explicit tracked cashtag. Uppercase words alone caused false matches. The symbol list misses untracked names. GameStop alone accounted for 984 retained titles.

Group by symbol and the first SPY session at least two calendar days after the UTC creation date. Skip SPY as a target. Compare each stock's next-open to five-sessions-later open return with SPY over the same span. Missing price histories were requested separately from Yahoo, including GME and BB. Seven events still lacked continuous prices. Yahoo returned errors for TECH and VG. There were 891 usable events across 237 tickers. The event windows overlap and the raw differences exclude trading costs.

| Net tone | Events | Mean excess return | Median excess return | Mean excluding GME |
|---|---:|---:|---:|---:|
| Positive | 352 | −0.56% | −1.11% | −1.27% |
| Negative | 49 | +3.06% | +0.77% | −0.29% |
| Neutral or tied | 490 | −0.44% | −0.99% | −0.87% |

GameStop explains the apparent average gain after negative titles. The archive is concentrated in the meme-stock period and has no overlap with the account study. These observations do not establish a contrarian trading rule.

## Prospective capture and reproduction

The Google News RSS collector stores each matching item's first observed UTC timestamp, reported publication time, symbol, tone and fingerprints locally. It rejects future publication dates, requires a literal uppercase ticker and ignores repeated identifiers or titles for that ticker. The initial pull is a backlog. Exclude it when testing changes in daily coverage. Future evaluation must use first-seen time and account for missed collection days. No recurring collection has been scheduled.

```sh
python3 -m tools.news_capture AAPL MSFT NVDA TSLA AMZN GOOGL META AMD
```

The historical workflow requires the local Yahoo study snapshot at `data/research/snapshot.db`, NumPy and network access for public data. The archives and prospective records stay in the ignored `data/research/text/` directory. The archive checksums are in the coverage file. Yahoo can revise prices and coverage.

```sh
python3 -m tools.text_signals
python3 -m tools.sentiment_study
python3 -m tools.sentiment_report
python3 -m tools.forum_study
```
