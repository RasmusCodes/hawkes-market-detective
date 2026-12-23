# Research report

Five pre-registered questions ([PREREGISTRATION.md](PREREGISTRATION.md), committed in `9cc3682` before any model
touched real data), plus the pre-specified trading, alert and news/credit analyses. Six more trading days were
added under [addendum 1](PREREGISTRATION_ADDENDUM_1.md), pushed in `a11ac55` before any event was extracted from
them. One live session was recorded as an exploratory study, and four robustness studies (R1-R4) were added after a
readiness review. Every number below is read from `results/experiments/<ID>/result.json` and the CSV tables next to
it; the experiment id is given in brackets.

**Data:** Nasdaq TotalView-ITCH and Nasdaq BX ITCH sample files for seven trading days: 2019-12-30 for the original
questions, and 2019-01-30, 2019-03-27, 2019-07-30, 2019-08-30, 2019-10-30 and 2020-01-30 for the addendum (23
symbols: 17 semiconductor names, SMH, SOXX, QQQ, SPY, AAPL, MSFT); CRSP daily returns 1990-2024 for 12 semiconductor
stocks, a survivorship-free equal-weighted semiconductor index (25 stocks, including Xilinx, Altera, Linear, Maxim,
Broadcom Corp., National Semiconductor, LSI) and the CRSP S&P 500 index; Yahoo adjusted closes for a fresh
2025-01-02 to 2026-11-27 window; SEC EDGAR earnings releases (2,756), 8-K filings (12,094) and bankruptcy 8-Ks
(3,435); for the live study, two hours of public Coinbase and Kraken trade feeds (2026-12-15). The robustness studies
add CRSP daily returns of all 500 S&P 500 members on 2012-12-31 (point in time, 114 later exits), CRSP daily share
volume of the 12 stocks, and Yahoo closes of TSMC's US-listed shares.
**Caveat for the intraday results:** Q1-Q5 below rest on 2019-12-30, a quiet session between Christmas and New Year.
The addendum repeats them on six more days (section "Seven trading days"); seven sample days from 13 months are
still a small sample of market conditions.

## Summary

| Question | Answer | Evidence (2019-12-30; six new days) |
|---|---|---|
| Q1. Hawkes beats Poisson? | **Intraday: yes, everywhere, on every day. Daily standardized shocks: no.** | 23/23 trade and 23/23 mid-price series out of sample (Holm); new days 138/138 and 138/138 symbol-days; 0/14 daily series |
| Q2. Stable parameters? | **Drift, but the qualitative result holds** | equality rejected for 14/23 symbols; branching ratio above 0.1 in all 13 half-hour windows for 23/23; across the new days equality rejected for 22/23, branching above 0.1 on every day for 23/23 |
| Q3. Predicts volatility bursts? | **No better than simple volatility models** | daily: Hawkes vs EWMA-t log score t = 0.52; intraday: EWMA beats Hawkes for 23/23, and the Hawkes forecast ranks better on 0% of new symbol-days |
| Q4. Directional or correlated? | **Daily: correlated. Intraday: ETFs lead single stocks** | daily co-occurrence 6.9x, 1/182 lagged links; SMH -> NVDA, QQQ -> NVDA, QQQ -> SPY asymmetric and placebo-robust; directional on at least 5 of 6 new days: the same three plus NVDA -> AMD (1,000-shift placebo) |
| Q5. Clustering out of sample? | **Intraday yes (other venue, other days), daily no** | BX: 23/23 positive, pooled t = 5.5; new days 133/133, t = 13.7; previous sample day's excitation helps 115/115, t = 14.0; daily 2025-26: 43% positive, t = 1.42 |
| Trading on direction | **No edge after costs** | mid-price calls 50% correct; taker rule loses on every symbol; new days 51% and -5.1 cents per share per trade (t = -11.9) |
| Live session (exploratory) | **Clustering yes, alerts no** | 3 crypto trade streams, 2 hours: Hawkes better in 21/21 five-minute blocks on each (Newey-West t 4.6-13.5); activity after alert onsets 1.00-1.03 times the mean, p >= 0.075 |
| Robustness (not pre-registered) | **The answers above hold** | fully frozen intraday baselines: 161/161 symbol-days; point-in-time S&P 500 universe: 0/487 stocks, exits and survivors alike; share volume: no gain over an EWMA; TSMC: TSM -> AMD directional on 5 of 6 days, nothing daily |

## Q1. Does a Hawkes model outperform a Poisson baseline?

**Intraday [HMD-Q1-ITCH-TRADES, HMD-Q1-ITCH-MID].** Models fitted 09:30-13:00, scored 13:00-16:00 with the excitation
frozen and every model's 30-minute baseline re-estimated on the test window. The self-exciting model beats the
same-baseline Poisson model for **all 23 trade series and all 23 mid-price series** after Holm correction; median
out-of-sample gain 2.4 nats per trade and 2.7 nats per mid-price change. Median branching ratio 0.44 (trades) and
0.53 (mid-price changes); the exponential kernel's mean lag is a fraction of a millisecond (median 0.3 ms for trades,
0.9 ms for quote moves). Time-rescaled residuals out of sample: median KS distance 0.47 (Poisson) vs 0.11 (Hawkes).

![Branching ratios and out-of-sample gains by symbol, 2019-12-30](figures/10_itch_branching.png)

The single-exponential kernel is not the whole story. A multi-scale kernel with fixed decays of 1 ms, 30 ms, 1 s and
30 s beats it out of sample for 22/23 trade series and its branching ratio is higher (median 0.65: slower
excitation the single exponential misses). A power-law kernel, fitted for the six most active semiconductor names,
beats the exponential by 0.26-0.37 nats per event with a tail exponent theta of 0.23-0.41: excitation decays like
t^-(1.2 to 1.4), long memory as in Hardiman, Bercot and Bouchaud (2013). Its residuals were the closest to
exponential (KS 0.05-0.09).

**Daily [HMD-Q1-DAILY].** Large moves defined as |r_t| > 2.5 sigma_{t-1} (EWMA volatility from past returns only):
61-82 events per series in 2000-2012 (AVGO, listed in 2009: 24) and 70-93 in 2013-2024. Out of sample (2013-2024, models trained on 2000-2012) the self-exciting
model beats the same-baseline Poisson model for **0/14** series. Most fitted branching ratios are exactly zero: once
returns are scaled by recent volatility, large shocks barely cluster. The exception is the market index (alpha 0.16,
standard error 0.08 on 2000-2012).

## Q2. How stable are the excitation parameters?

**Intraday [HMD-Q2-ITCH]**: fitted separately on each of 13 half-hour windows (each conditioned on all earlier
events). Equality of (alpha, beta) across windows is rejected at 1% for **14/23 symbols**, the median within-day range
of the branching ratio is 0.22 and its coefficient of variation 0.16, yet the branching ratio stays **above 0.1 in
every window for 23/23** symbols. As pre-registered: the parameters drift, the clustering does not disappear.

**Daily [HMD-Q2-DAILY]**: seven 5-year windows 1990-2024. Equality is never rejected (0/14), but that is because
self-excitation of standardized shocks is near zero in most windows (branching above 0.1 in every window for 0/14),
not because a substantial effect is stable.

## Q3. Can event intensity predict volatility bursts?

**Daily [HMD-Q3-DAILY]**: a burst day is |r| above the stock's training-window 97.5% quantile. Burst days do cluster
(fitted branching 0.19-0.93), and the Hawkes forecast beats the base rate decisively (log-score t = 7.6 in
2013-2024). But so does an EWMA volatility model with Student-t tails, and against that benchmark the Hawkes model's
edge is not significant (t = 0.52 in 2013-2024, 0.77 in 2025-26). EWMA ranks burst days better (median AUC 0.72 vs
0.68). **Not supported** under the pre-registered rule: volatility clustering is what produces burst clustering,
and a volatility model already captures it.

**Intraday [HMD-Q3-ITCH]**: forecast of the next 60 seconds' trade count on a 10-second grid. The pre-registered
single-exponential Hawkes model is useless here (median rank correlation 0.04 vs 0.32 for an EWMA of recent counts):
its excitation decays within a millisecond, so its 60-second forecast is nearly constant. Exploratory (not
pre-registered): the multi-scale kernel reaches 0.30 and an AUC of 0.88 for top-decile minutes, close to EWMA (0.32
and 0.88) but better for only 1/23 symbols.

## Q4. Are relationships directional or merely correlated?

**Daily network [HMD-Q4-DAILY]** (14 nodes, discrete-time model, 2000-2024). Same-day co-occurrence of large moves
is **6.9 times** what conditional independence would imply (median pair; above 2 for every pair), while only
**1 of 182** lagged links survives Holm (QCOM -> INTC, alpha 0.06). Of the 13 NVDA -> peer links, one beats the
circular-shift placebo (NVDA -> AVGO, alpha 0.38, placebo p = 0.02, not significant after Holm). Out of sample the
cross links hurt: a network model trained on 2000-2012 forecasts 2013-2024 worse than the same model with only
own-excitation (t = -2.9). At daily frequency the semiconductor complex moves together on the same day; lagged
contagion from NVDA to its suppliers, competitors or the sector is not detectable.

**Intraday network [HMD-Q4-ITCH]** (16 nodes: 12 semiconductor stocks + SMH, SOXX, QQQ, SPY; trades; per-target
decays, median mean lag 0.44 ms; spectral radius 0.54). With tens of thousands of events, all 96 ETF-stock links
tested are significant after Holm, and in the five pre-specified pairs every link exceeds all 20 placebo shifts
(re-tested with 1,000 shifts under the addendum [HMD-M6-PLACEBO]: every link lies above the placebo 95% quantile,
p = 1/1001 for all ten, the smallest value the test can give). Asymmetry separates them:

| Pair | Excitation a <- b | b <- a | Asymmetry z | Reading |
|---|---:|---:|---:|---|
| NVDA, SMH | 0.022 | 0.007 | 6.1 | SMH leads NVDA (directional) |
| NVDA, QQQ | 0.015 | 0.005 | 7.4 | QQQ leads NVDA (directional) |
| SPY, QQQ | 0.076 | 0.045 | 10.9 | QQQ leads SPY (directional) |
| AMD, SMH | 0.008 | 0.007 | 0.9 | mutual, not directional |
| NVDA, AMD | 0.006 | 0.006 | 0.7 | mutual, not directional |

So at millisecond scale, ETF trading leads trading in the largest constituents, as expected from index arbitrage,
and the effect is small in size: one SMH trade triggers on average 0.02 NVDA trades.

## Q5. Does event clustering survive out-of-sample testing?

**Other venue [HMD-Q5-ITCH-BX]**: excitation estimated on Nasdaq's morning improves the fit of the same symbols'
trades on Nasdaq BX, a different exchange, for **23/23 symbols** (pooled t = 5.5): **supported**. BX's own branching
ratios are lower (median 0.25 vs 0.44) on its much thinner flow.

**Fresh daily data [HMD-Q5-DAILY]**: models trained on 2000-2012 and scored on 2025-01-02 to 2026-11-27 beat the
same-baseline Poisson model for 43% of series (pooled t = 1.42): **not supported**. Branching ratios re-estimated on
2013-2024 have a 95% interval above zero for 1/14 series.

## Additional pre-specified analyses

**Baseline misspecification [HMD-X1-BASELINE, HMD-S2-BASELINE].** On real trades a constant baseline gives a higher
branching ratio than the 30-minute baseline for 23/23 symbols, but the difference is small (median 0.002) because the
fitted kernels are millisecond-scale. The synthetic study shows how large the bias can be when the kernel is slow:
with *no* excitation and a U-shaped intraday rate, a constant baseline "finds" a branching ratio of 0.95 and even
30-minute bins leave 0.28; with a true 0.3 the estimates are 0.56 and 0.30.

**Direction of the next move [HMD-X2-DIRECTION-ITCH, HMD-X2-DIRECTION-DAILY].** The two-type up/down model calls the
sign of the next mid-price change correctly 50% of the time (median over symbols, using the exact next-event
probability; 49% with the instantaneous intensity ratio), less often than the rule "reverse the last move" (52%). A
taker strategy that pays the quoted half-spread on entry and exit plus $0.003 per share loses money on every symbol
that traded (median -3.0 cents per share per trade; gross P&L about zero). Daily: signed large moves gave a pooled
-20.7 bps per signal day after costs (t = -0.99) in 2013-2024. **No trading edge.**

**Alert system [HMD-X3-ALERTS-DAILY, HMD-X3-ALERTS-ITCH].** Daily burst alerts at the training 90th percentile:
precision 11.1% (Hawkes) vs 10.1% (EWMA-t at the same training alert rate) in 2013-2024 (z = 0.60), against a
burst base rate of 0.8%; 11.7% vs 10.2% in 2025-26 (z = 0.92), against a base rate of 4.0%. Intraday, when the intensity is three times its training mean
(0.03% of the time), the next five minutes carry 1.17 times the usual activity (median; above 1 for 15/23 symbols).
The alerts work as activity detectors, not better than a volatility filter.

**News and earnings [HMD-X4-NEWS, HMD-X4-EARNINGS-MOVES].** Large-move days of the 12 semiconductor stocks fall in the
two sessions after an earnings release 8.1 times more often than chance (median; p < 0.01 for 12/12), and adding
releases as an exogenous input leaves the near-zero self-excitation unchanged. Arrivals of earnings releases look
strongly self-exciting with a yearly baseline (branching 0.79), and a week-of-quarter calendar baseline removes it in
sample (0.03). Out of sample the self-exciting model still forecasts release arrivals far better than a
yearly-baseline Poisson model (t = 23.3), while the calendar-week Poisson model is no better than the yearly one
(t = -0.2): these issuers have different fiscal year-ends, so a fixed calendar week does not say when they report, but
a self-exciting model picks up that the season has started from the first releases. That is predictive clustering,
not contagion. All 8-K filings cluster beyond the calendar (0.60 -> 0.17, excitation over the calendar model
t = 5.5 out of sample).

**Credit events [HMD-X4-CREDIT].** Bankruptcy 8-Ks (Item 1.03) of all SEC registrants, 2004-2026. With every filing
counted, as pre-registered, self-excitation adds significantly over a yearly-baseline Poisson model out of sample
(2015-2026, t = 3.6, branching 0.35). Counting only an issuer's first Item 1.03 filing within 365 days (a disclosed
robustness check), it disappears (t = 0.75, branching 0.05): the clustering is the same company filing again (plan
confirmations, emergence), not bankruptcies spreading between firms beyond the credit cycle. None of the 30
cross-sector links is significant.

## Seven trading days (pre-registration addendum 1)

Six more sample days from 2019-2020 (two of them FOMC afternoons), the same protocol on every day and decision rules
fixed in advance. Confirmation is judged on the six new days only; 2019-12-30 is re-run with the same code and
reported alongside. All 12 new files passed the integrity rule: byte counts equal to the server's, gzip CRC-32 and
length trailers verified, and no unknown order references or wrong message lengths (282-423 million messages per
Nasdaq day, 29-89 million per BX day). No day was excluded.

| Rule | Result on the six new days | Verdict |
|---|---|---|
| M1. Hawkes vs Poisson [HMD-M1-ITCH-TRADES, HMD-M1-ITCH-MID] | Holm-significant for 138/138 trade and 138/138 mid-price symbol-days (100% on every day; rule: 80% on each day). Median gain by day 2.4-2.8 nats per trade and 2.2-2.9 per mid-price change; median branching 0.42-0.47 (trades) and 0.51-0.55 (mid-price); median mean lag 0.31-0.54 ms (trades) and 0.44-1.03 ms (mid-price) | **supported** |
| M2. Stability across days [HMD-M2-ITCH-DAYS] | equal (alpha, beta) on the six days rejected at 1% for 22/23 symbols; branching above 0.1 on every new day for 23/23; median across-day coefficient of variation 0.09. Within each day, equality across half-hours rejected for 15-21 of 23 symbols, branching above 0.1 in every window for 23/23 | as expected: drift, and clustering on every day |
| M3. Next-minute activity [HMD-M3-ITCH-DAYS] | the single-exponential Hawkes forecast ranks better than the EWMA of recent counts on 0% of new symbol-days (median rank correlation 0.03 vs 0.48; AUC for top-decile minutes 0.50 vs 0.87); multi-scale kernel (exploratory) 0.42 | as expected: not better |
| M4. Directional links [HMD-M4-ITCH-DAYS] | all 60 link-days of the ten pre-specified links beat the 1,000-shift placebo. Directional on at least 5 of 6 new days: SMH -> NVDA (5), QQQ -> NVDA (6), QQQ -> SPY (6), NVDA -> AMD (5). Not: SMH -> AMD (4) and the five reverse links (0) | **4/10 directional across days** |
| M5. Other venue [HMD-M5-ITCH-BX-DAYS] | excitation from each day's Nasdaq morning improves the BX fit on 133/133 new symbol-days, pooled t = 13.7; median BX branching 0.25 | **supported** |
| M6. 1,000-shift placebo on 2019-12-30 [HMD-M6-PLACEBO] | fast method validated (null values within 0.07% of the observed value of the original method; the regenerated 20-shift run equals the published one); 10/10 links above the placebo 95% quantile, p = 1/1001; 3 meet the full directional rule (SMH -> NVDA, QQQ -> NVDA, QQQ -> SPY) | the published calls stand |
| M7. Transfer between days [HMD-M7-ITCH-TRANSFER] | excitation from the previous sample day's morning, weeks to months earlier, improves the next day's fit for 115/115 symbol-transfers, pooled t = 14.0 (the transfer into 2019-12-30, not counted: 23/23) | **supported** |
| X1. Baseline [HMD-X1-BASELINE-DAYS] | a constant baseline gives a higher branching ratio on 138/138 new symbol-days (sign test p = 3e-42), median difference 0.002 | as on 2019-12-30 |
| X2. Direction [HMD-X2-DIRECTION-DAYS] | next-move hit rate 51% (median; "reverse the last move" 50%); the taker rule nets -5.1 cents per share per trade on average after costs (t = -11.9 over 113 symbol-days), gross about zero | **no edge** |
| X3. Alerts [HMD-X3-ALERTS-DAYS] | when the intensity reaches 3 times its training mean (0.06% of the time), the next 5 minutes are busier on 70% of new symbol-days (median lift 1.20; rule: 80%) | not informative under the rule |

* As pre-registered, BX symbol-days with fewer than 100 BX trades are dropped: SOXX on 2019-07-30, 2019-08-30,
  2019-10-30 and 2020-01-30, and ASML on 2019-07-30 (133 of 138 remain).
* In M3, 17 symbol-days (13 on new days) have no rank correlation for the single-exponential forecast, because its
  forecast is constant over the evaluation window; they count as "not better".
* NVDA -> AMD, "mutual, not directional" on 2019-12-30, is directional on 5 of the 6 new days: the one-day reading
  did not generalise for that pair. SMH -> AMD missed the across-day bar by one day.

## Live data (exploratory) [HMD-L1-LIVE-CRYPTO]

The live layer ([LIVE.md](LIVE.md), tutorial chapter 10) ran for two hours on 2026-12-15 (19:27-21:27 UTC) on the
public trade feeds of Coinbase (BTC-USD, ETH-USD) and Kraken (BTC/USD): 82,916 trades after merging fills. The
model was refitted every 15 minutes on the trailing hour and each fit was adopted at the next five-minute block, so
every block was scored out of sample. The study was not pre-registered.

* The continuously refitted Hawkes model beat the Poisson model in 21 of 21 blocks on each stream (Newey-West t
  13.5, 4.6 and 11.1; total gains 37,375, 3,873 and 2,559 nats). Median branching ratios 0.39, 0.21 and 0.17; mean
  lags 4-6 ms. The single exponential kernel fails the time-rescaling KS test in sample on every stream (median p
  from 1e-28 to 3e-6).
* Alerts (intensity at least 3 times the window's mean rate) lasted a median of 1 second, one tick of the grid, as
  millisecond kernels imply. Trading in the 5 minutes after an alert onset ran at 1.00, 1.03 and 1.02 times the
  session mean (circular-shift p = 0.60, 0.075 and 0.38): no information at that horizon, in line with X3.
* Data quality: no trade-id gaps or disconnects. Coinbase once delivered about 20 seconds of trades late (19:45
  UTC); those 111 trades (94 BTC-USD, 17 ETH-USD) were left out of the 19:45-19:50 block scores.

**Daily job.** The daily burst-alert rule of [HMD-X3-ALERTS-DAILY] runs on fresh Yahoo prices with every parameter
frozen from 2000-2012 and keeps a track record (`results/live/daily_alerts.json`, `results/live/daily_track.csv`).
The first run, as of 2026-12-15, raised alerts for AMD, AVGO, MU, INTC and AMAT, the same five stocks as the
EWMA-t comparator. No outcome exists yet, so there is no live result to report.

## Synthetic validation [HMD-S1, HMD-S2, HMD-S3]

* Recovery: over 100 simulated paths of about 2,500 events, 95% intervals covered the true alpha, beta and mu 96%, 98%
  and 93% of the time; biases below 0.011.
* Baselines: see above.
* Ties: two series linked only by same-day common shocks show spurious cross-excitation of about 0.2 in both
  directions in a continuous-time model with jittered timestamps; the discrete-time model finds lagged excitation of
  0.00 and 0.05 and a co-occurrence ratio of 9.0.
* ITCH extractor: 17 unit tests (`tests/test_itch.py`) build small binary ITCH 5.0 files from scratch and compare
  the extractor's output with hand-worked values and with a deliberately naive order-book reference on random order
  flow, including gzip streams read in chunks down to one byte, a cut final message and an empty file. On the real
  2019-12-30 file, reading the raw and the compressed file gives identical arrays (268,744,780 messages).
* Live engine: the streaming intensity, compensator and log-likelihood equal the batch code to a relative 1e-11,
  block scores equal the batch block likelihoods, and the exact event-by-event simulator passes time-rescaling tests
  under the true parameters (`tests/test_live.py`, 24 tests).

## Robustness studies (added 2026-12-22, not pre-registered)

Four checks a readiness review asked for, run after every pre-registered result was known. None was pre-registered:
each record states its rule, and each result is reported whatever it showed. Two diagnostics were added after a first
run; both are labelled as such in their records.

**R1. Fully frozen intraday baselines [HMD-R1-FROZEN-BASELINE].** The pre-registered intraday tests freeze the
excitation at 13:00 but re-estimate every model's 30-minute baseline on the test afternoon, so the afternoon's activity
level enters the score of both models. R1 freezes everything at 13:00 and forecasts the afternoon from the morning
alone, three ways: the 12:00-13:00 baseline level carried through the afternoon; the morning level times the
half-hour shape of earlier sample days (same symbol, earlier days only, so the first day has none); and constant
baselines. Hawkes beats Poisson after Holm on **161/161** symbol-days with the carried level, **138/138** with the
earlier days' shape and **161/161** with constant baselines, as with the pre-registered refit (161/161). The median
out-of-sample gain is 2.6-2.7 nats per trade in each frozen protocol (2.55 with the refit). The carried level is a poor
forecast of the afternoon (median 0.68 of the refitted afternoon level), yet the comparison does not move: the
clustering result does not depend on re-estimating the baseline on the test window.

**R2. A point-in-time daily universe [HMD-R2-PIT-UNIVERSE].** The 12 named semiconductor stocks of the daily studies
were chosen in 2026, so firms that later disappeared are missing. R2 repeats the daily Q1 test on all 500 S&P 500
members on 2012-12-31 (CRSP), including 114 that were later delisted or merged. The 488 with at least 500 training days
(2000-2012) are fitted and scored month by month on 2013-2024 while listed, with Holm over all 488. The first run gave
1/488 significant and a pooled t of 9.03, nearly all from one stock: Cincinnati Financial had no large move in 2012, so
its per-year Poisson baseline carried into 2013 is zero and every later event costs that model about 690 nats. A
diagnostic added after that run sets such degenerate baselines aside. Without CINF: **0/487** stocks after Holm, 209
positive gains, pooled t = 0.91. Later exits and survivors look alike (40/114 positive, t = 1.11; 169/373, t = 0.86), as
do the 26 chip stocks (0/26 after Holm) and the constant-baseline models (0/488, pooled t = 0.07). The daily answer to
Q1 holds in a universe chosen without hindsight: once returns are scaled by recent volatility, large moves of
individual stocks do not self-excite out of sample. R2 also shows a weakness of the per-year carry-forward baseline
that the original 12 stocks never hit: a training year without events gives a zero rate.

**R3. Unusual volume in shares [HMD-R3-VOLUME-ITCH, HMD-R3-VOLUME-DAILY].** The pre-registered tests count trades. R3
measures activity in shares. Intraday, next-minute share volume 13:00-16:00 on the seven days (161 symbol-days): the
frozen multi-scale Hawkes forecast of trades times the recent trade size ranks the minutes with a median rank
correlation of 0.36, an EWMA of share volume 0.45; Hawkes is better on 14/161 symbol-days (sign test p = 1). For
unusual minutes (above the morning's 90th percentile) the AUCs are 0.80 and 0.84. Daily, for unusual-volume days in
2013-2024 (abnormal log volume above the stock's 2000-2012 90th percentile), the frozen burst intensity of the daily
alert model ranks them with an AUC of 0.52 (median of 12 stocks). A logistic model on the previous day's and week's
abnormal volume reaches 0.78; adding the intensity leaves it at 0.78 and worsens the log score (better for 5/12
stocks, pooled t = -3.40). **Event intensity does not forecast unusual volume beyond volume's own persistence.**

**R4. NVIDIA and TSMC [HMD-R4-TSM-ITCH, HMD-R4-TSM-DAILY].** TSMC makes NVIDIA's and AMD's chips but was in neither
contagion network. Intraday, a four-node network (NVDA, AMD, TSMC's US-listed shares, SMH) is fitted on each of the
seven days, together with a six-node version adding QQQ and SPY as controls for market-wide flow (added after the first
run). All six TSMC links beat a 1,000-shift placebo on 36/36 new link-days. By M4's rule (directional on at least 5
of the 6 new days) only **TSM -> AMD** is directional, on 5 days in both networks. TSM -> NVDA meets the rule on 3
days without the market controls and on 1 with them, and no link into TSM is directional: TSMC's trading leads AMD's,
weakly (a median 0.007-0.008 AMD trades triggered per TSM trade on the new days), and does not follow NVIDIA's.
Daily (Yahoo, 2000-2024), none of the six links is significant
after Holm, none beats the placebo, and cross links worsen the out-of-sample fit (t = -2.36 on 2013-2024, -0.97 on
2025-26).

**Daily studies without WRDS (Yahoo-only mode).** CRSP needs a WRDS licence. With `HMD_DAILY_SOURCE=yahoo` the seven
daily studies run on Yahoo adjusted closes instead (2000-2026; the sector index becomes the equal-weighted mean of the
12 named stocks and the market index is SPY) and write records with the suffix `-YF` next to the CRSP ones. The Yahoo
index is not survivorship-free and starts in 2000, so the CRSP records remain the reference; the conclusions agree:
Q1 0/14 series significant; Q3 Hawkes vs EWMA-t t = 0.71 (CRSP 0.52); Q4 co-occurrence 6.9 times independence with
1/182 lagged links significant; Q5 29% positive, t = 0.68 (CRSP 43%, 1.42); direction -24.0 bps per signal day after
costs (t = -1.10; CRSP -20.7, t = -0.99); alert precision 12.0% vs 10.2% (z = 1.06; CRSP 11.1% vs 10.1%, z = 0.60).
The daily alert job, R2 and the daily part of R3 need CRSP and stop with a message in this mode.

**Why there is no separate validation split.** A validation window exists to choose settings without touching the
test window. Here no setting is chosen from data. Kernel families, event thresholds, baseline bins, alert levels and
decision rules were fixed in the pre-registration before any model saw real data; the exploratory multi-scale kernel
uses round decays (1 ms, 30 ms, 1 s, 30 s) that were never tuned. Every parameter is estimated on the training window
only (09:30-13:00 intraday, 2000-2012 daily), and alert thresholds are training-window percentiles. The pre-registered
tests also have holdouts beyond their test windows: the BX venue, six later days, the previous-day transfer and the
2025-26 daily window. The one place where test-window information entered, the intraday baseline refit, does not
drive the result (R1).

## Corrections and deviations from the pre-registration

* **Event construction bug (fixed before the final run).** The first version of the EWMA volatility treated days
  before a stock's listing as zero returns, which can create spurious large moves right after a listing (AVGO,
  2009). Fixed: the recursion starts at the first valid return and sigma exists only after 60 returns
  (`test_ewma_starts_at_listing_and_has_no_lookahead`). The reported outcome statistics did not change at the
  precision shown.
* **Next-move probability.** The first run scored the direction model by the instantaneous intensity ratio just
  after each move. With millisecond kernels that is not the model's prediction of the next move; the exact
  probability integrates over the waiting time (`forecast.next_mark_probability_exp`). Both are reported; neither
  changes the conclusion.
* **Identical models (correction 2026-12-22).** When a fitted excitation is exactly zero, Hawkes and Poisson
  coincide and a Newey-West t-statistic of their differences is meaningless. The first guard tested the size of the
  differences (below 1e-9 nats per month), but the optimiser leaves the baseline of a zero-excitation fit a few
  digits away from the closed-form Poisson estimate, so differences of 1e-10 to 1e-8 nats got through:
  [HMD-Q1-DAILY] reported t = -5.00 (2013-2024) and -2.45 (2025-26) for AMAT and -2.74 and -1.30 for INTC, all for
  identical models. The decision now rests on the fitted excitation itself: at zero, the two models are scored
  identically (gain 0, t = 0). The same noise let one rounding-level gain (MU, +2e-15 nats) count as positive in
  [HMD-Q5-DAILY]: the share of series whose constant-baseline model gains on fresh data is 43%, not 50%. No verdict
  and no count of supported series changes.
* **Thinning simulator, non-exponential kernels (engine bug, fixed 2026-12-22).** Ogata thinning bounds the
  intensity by its value just after the current time, written as t + 1e-15; once t exceeds about 9 that rounds back
  to t, the newest event's jump drops out of the bound, and the simulator produces too few events (117 instead of
  199 per path for a power-law kernel). A new comparison with `tick`'s simulators found it
  (`test_simulators_match_tick_in_distribution`). Every result in this report uses the exponential kernel's
  recursion or the cluster simulation, neither of which had the problem, so no number changes.
* **Power-law standard errors (engine bug, fixed 2026-12-22).** For a power-law fit, the tail exponent's standard
  error was stored under the same name as the branching ratio's (`se["theta"]`) and overwrote it. No reported
  number uses a power-law standard error; the exponent's is now `se["tail_theta"]`.
* **HTTP API fit endpoint (fixed 2026-12-22).** `/api/fit` failed with a server error when the window did not start
  at 0 with several baseline bins, or when an excitation estimate was exactly zero (its undefined standard error
  broke the JSON encoding). It now fits on the window's own clock, uses events before `T0` as history, and returns
  undefined values as null. The research scripts never used the endpoint.
* **CRSP delisting returns (correction 2026-12-04, re-run 2026-12-05).** The CRSP panel this project reads booked
  CRSP's monthly delisting return on the day after a stock's last trade. That return is measured from the last
  month-end price, so the move from the month-end to the last trade was counted twice; the corrected panel books the
  daily delisting return, measured from the last trade. Here that changes the semiconductor index on five days (the
  delistings of National Semiconductor, Altera, Linear, Maxim and Xilinx) and the CRSP S&P 500 index on 299 days in
  1990-2024, and it removes one large-move event (the index on 1993-11-04). Every daily experiment was re-run on both
  panels: the archived panel reproduces the committed tables exactly, and on the corrected panel only the index's
  rows in [HMD-Q2-DAILY] change. Pooled branching ratio 0.056 -> 0.053; equality LR 9.20 -> 10.15 (df 12, p 0.69 ->
  0.60, still not rejected); coefficient of variation of the window branching ratios 1.21 -> 1.25; the 1990-1994
  window has 30 events instead of 31 and a branching ratio of 0 instead of 0.008. No number in this report changes.
  The committed results (`results/experiments/*-DAILY`, `results/index.json`) and the web terminal were regenerated
  from the corrected panel on 2026-12-05.
* **Choices the pre-registration left open:** the intraday Q3 forecast uses the constant-baseline model frozen at its
  morning estimates (fully out of sample); the BX test uses the full BX day; the daily network uses yearly
  baselines; the baseline-misspecification comparison is reported for the full day and the training window.
* **Added analyses, labelled exploratory:** the multi-scale forecast in Q3, the week-of-quarter calendar baseline for
  EDGAR arrivals, earnings releases as an exogenous input, the network-vs-own-excitation out-of-sample comparison, the
  first-filing robustness check for bankruptcies, and the live session.
* **Addendum 1 ran as written.** The fast placebo passed its validation before use, no day was excluded, and the BX
  symbol-days dropped by the 100-trade rule are listed above. Choice the addendum left open: in M3 a symbol-day whose
  Hawkes forecast is constant (no rank correlation) counts as "not better"; leaving those out also gives 0%.

## What this does and does not show

* Clustering of trades and quote changes is real, strong (branching about 0.4-0.5 with an exponential kernel, about
  0.6-0.7 with long-memory kernels) and mostly a millisecond phenomenon. It survives out of sample within the day, on
  another venue, from one sample day to the next and on all seven sample days, and it shows up in two hours of
  crypto trade feeds as well.
* At millisecond scale, trading in QQQ leads NVDA and SPY, and SMH leads NVDA, on most of the seven days; NVDA leads
  AMD on five of the six new days, and TSMC's US-listed shares lead AMD on five (exploratory, R4).
* At daily frequency, after scaling by recent volatility, large moves do not self-excite and do not propagate with a
  lag between semiconductor stocks; they co-occur on the same day. The first half holds for 487 point-in-time S&P 500
  stocks as well, later exits included (R2).
* The clustering result does not rest on the test-window baseline refit (R1), and event intensity adds nothing to
  forecasts of unusual share volume (R3).
* Nothing here is a tradable edge: direction calls are at chance and the taker rule loses after costs on every symbol-day
  that traded (128 of 128 over the seven days),
  burst forecasts do not beat a volatility model, alert precision does not beat a volatility filter, intraday alerts
  missed their pre-registered bar on the new days, and the live alerts carry no information at five minutes.
* Limits: seven ITCH sample days from 2019-2020, Nasdaq's own book rather than the consolidated tape, a semiconductor
  universe chosen with hindsight for the daily network (the sector index is survivorship-free, the named stocks are
  not; R2 repeats the self-excitation test without hindsight, but not the network), SEC filing dates rather than event
  times for bankruptcies, a single exploratory two-hour live session, and robustness studies that were designed after
  the pre-registered results were known.
