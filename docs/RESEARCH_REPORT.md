# Research report

Five pre-registered questions ([PREREGISTRATION.md](PREREGISTRATION.md), committed in `9cc3682` before any model
touched real data), plus the pre-specified trading, alert and news/credit analyses. Every number below is read from
`results/experiments/<ID>/result.json` and the CSV tables next to it; the experiment id is given in brackets.

**Data:** Nasdaq TotalView-ITCH and Nasdaq BX ITCH sample files for 2019-12-30 (23 symbols: 17 semiconductor
names, SMH, SOXX, QQQ, SPY, AAPL, MSFT); CRSP daily returns 1990-2024 for 12 semiconductor stocks, a
survivorship-free equal-weighted semiconductor index (25 stocks, including Xilinx, Altera, Linear, Maxim, Broadcom
Corp., National Semiconductor, LSI) and the CRSP S&P 500 index; Yahoo adjusted closes for a fresh 2025-01-02 to
2026-11-27 window; SEC EDGAR earnings releases (2,756), 8-K filings (12,094) and bankruptcy 8-Ks (3,435).
**Caveat that applies to every intraday result:** it is one trading day, a quiet one between Christmas and New Year.

## Summary

| Question | Answer | Evidence |
|---|---|---|
| Q1. Hawkes beats Poisson? | **Intraday: yes, everywhere. Daily standardized shocks: no.** | 23/23 trade and 23/23 mid-price series out of sample (Holm); 0/14 daily series |
| Q2. Stable parameters? | **Drift, but the qualitative result holds** | equality rejected for 14/23 symbols; branching ratio above 0.1 in all 13 half-hour windows for 23/23 |
| Q3. Predicts volatility bursts? | **No better than simple volatility models** | daily: Hawkes vs EWMA-t log score t = 0.52; intraday: EWMA beats Hawkes for 23/23 |
| Q4. Directional or correlated? | **Daily: correlated. Intraday: ETFs lead single stocks** | daily co-occurrence 6.9x, 1/182 lagged links; SMH -> NVDA, QQQ -> NVDA, QQQ -> SPY asymmetric and placebo-robust |
| Q5. Clustering out of sample? | **Intraday yes (other venue), daily no** | BX: 23/23 positive, pooled t = 5.5; daily 2025-26: 43% positive, t = 1.42 |
| Trading on direction | **No edge after costs** | mid-price calls 50% correct; taker rule loses on every symbol |

## Q1. Does a Hawkes model outperform a Poisson baseline?

**Intraday [HMD-Q1-ITCH-TRADES, HMD-Q1-ITCH-MID].** Models fitted 09:30-13:00, scored 13:00-16:00 with the excitation
frozen and every model's 30-minute baseline re-estimated on the test window. The self-exciting model beats the
same-baseline Poisson model for **all 23 trade series and all 23 mid-price series** after Holm correction; median
out-of-sample gain 2.4 nats per trade and 2.7 nats per mid-price change. Median branching ratio 0.44 (trades) and
0.53 (mid-price changes); the exponential kernel's mean lag is a fraction of a millisecond (median 0.3 ms for trades,
0.9 ms for quote moves). Time-rescaled residuals out of sample: median KS distance 0.47 (Poisson) vs 0.11 (Hawkes).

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
tested are significant after Holm, and in the five pre-specified pairs every link exceeds all 20 placebo shifts.
Asymmetry separates them:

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

## Synthetic validation [HMD-S1, HMD-S2, HMD-S3]

* Recovery: over 100 simulated paths of about 2,500 events, 95% intervals covered the true alpha, beta and mu 96%, 98%
  and 93% of the time; biases below 0.011.
* Baselines: see above.
* Ties: two series linked only by same-day common shocks show spurious cross-excitation of about 0.2 in both
  directions in a continuous-time model with jittered timestamps; the discrete-time model finds lagged excitation of
  0.00 and 0.05 and a co-occurrence ratio of 9.0.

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
* **Identical models.** When a fitted excitation is exactly zero, Hawkes and Poisson coincide and the Newey-West
  t-statistic of their rounding-level differences is meaningless; such comparisons now report t = 0.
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
  EDGAR arrivals, earnings releases as an exogenous input, the network-vs-own-excitation out-of-sample comparison, and
  the first-filing robustness check for bankruptcies.

## What this does and does not show

* Clustering of trades and quote changes is real, strong (branching about 0.4-0.5 with an exponential kernel, about
  0.6-0.7 with long-memory kernels), survives out of sample within the day and on another venue, and is mostly a
  millisecond phenomenon on this day.
* At daily frequency, after scaling by recent volatility, large moves do not self-excite and do not propagate with a
  lag between semiconductor stocks; they co-occur on the same day.
* Nothing here is a tradable edge: direction calls are at chance, burst forecasts do not beat a volatility model,
  and alert precision does not beat a volatility filter.
* Limits: one ITCH day (2019-12-30, low volume), Nasdaq's own book rather than the consolidated tape, a semiconductor
  universe chosen with hindsight for the daily network (the sector index is survivorship-free, the named stocks are
  not), and SEC filing dates rather than event times for bankruptcies.
