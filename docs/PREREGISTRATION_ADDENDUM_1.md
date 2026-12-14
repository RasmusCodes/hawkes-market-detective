# Pre-registration addendum 1: six more trading days and a 1,000-shift placebo

Written on 2026-12-13 and pushed to the public repository on 2026-12-14, **before any event was extracted from, or
any model fitted to, the six new days**. At the time of writing the new files had been downloaded and their sizes
checked against the server's; nothing else had been done with them.

Everything in the original [pre-registration](PREREGISTRATION.md) stays in force. The results published so far
(2019-12-30 only) are not changed by this addendum: every new analysis gets its own experiment record.

## 1. Why

* All intraday results rest on one trading day (2019-12-30, a quiet holiday-week session).
* The intraday placebo used 20 circular shifts, so its smallest attainable p-value is 1/21 = 0.048. Every key link
  reached that floor, which makes the placebo part of the "directional" rule hard to read.

## 2. New data

| Day | Nasdaq file (GB) | BX file (GB) | Note |
|---|---|---|---|
| 2019-01-30 | 01302019.NASDAQ_ITCH50.gz (4.76) | 20190130.BX_ITCH_50.gz (1.10) | FOMC statement 14:00 ET |
| 2019-03-27 | 03272019.NASDAQ_ITCH50.gz (5.51) | 20190327.BX_ITCH_50.gz (1.21) | |
| 2019-07-30 | 07302019.NASDAQ_ITCH50.gz (3.66) | 20190730.BX_ITCH_50.gz (0.39) | |
| 2019-08-30 | 08302019.NASDAQ_ITCH50.gz (4.08) | 20190830.BX_ITCH_50.gz (0.45) | Friday before Labor Day (full session) |
| 2019-10-30 | 10302019.NASDAQ_ITCH50.gz (3.87) | 20191030.BX_ITCH_50.gz (0.40) | FOMC statement 14:00 ET |
| 2020-01-30 | 01302020.NASDAQ_ITCH50.gz (5.60) | 20200130.BX_ITCH_50.gz (0.72) | |

Source: https://emi.nasdaq.com/ITCH/ (free sample files; redistribution not permitted, so only derived statistics
are published, as before).

**Selection rule.** Every day of the public 2019-2020 sample series (file names `MMDDYYYY.NASDAQ_ITCH50.gz`, the
series of the original day) that has both a Nasdaq and a BX file. Two days of that period were not used:
2019-05-30, whose Nasdaq file sits in the PSX folder and was missed when the download set was fixed (it is held
back untouched; any use needs its own addendum), and 2019-10-18, which belongs to a different file series and has
no BX file. Later series (2021, 2025, 2026; 5-18 GB per day) were not used because of transfer and disk limits.
No day is dropped or treated differently because of scheduled announcements (the FOMC afternoons are part of the
test windows).

**Integrity and exclusion rule.** Nasdaq's listing shows an `.md5sum` file next to each data file, but the server
answers HTTP 404 for them, so integrity rests on the byte count (equal to the server's) and on the gzip CRC-32 and
length trailer, which are verified when the extractor reads each compressed stream to the end. A day is excluded
only if a file fails that check, or if extraction reports unknown order references or wrong message lengths for
the study symbols. Within a day, a symbol with fewer than 100 events in the training window (or, for BX, fewer
than 100 BX trades) is dropped from that day's family and Holm is applied to the remaining series. Any exclusion
is reported.

## 3. Protocol on every day (unchanged)

Event definitions, symbols, the 09:30-13:00 / 13:00-16:00 split, 5-minute evaluation blocks, 30-minute baseline
bins, the model menu (P0, P1, H0, H1, HM; HP for the six most active semiconductor names on trades), decays by
maximum likelihood on the training window, and the intraday baseline rule (excitation frozen, every model's baseline
re-estimated on the evaluation window) are exactly those of the original pre-registration, applied to each day
separately. The extraction code is the one validated on 2019-12-30 (byte-identical output from the raw and the
compressed file).

## 4. Questions and decision rules

Confirmation is judged on the **six new days**. 2019-12-30 is re-run with the same code and reported alongside, but
it does not count toward any rule (it is the day the hypotheses came from). Holm is applied within each day's
family, as in the original.

**M1. Hawkes vs Poisson on every day (Q1).** H1 vs P1, out of sample, per day and series (trades and mid-price
changes separately). *Supported* if on each of the six new days at least 80% of the series are Holm-significant
(one-sided 5%). Reported: day x symbol table of gains and t-statistics, number of symbol-days with a positive gain.

**M2. Stability of excitation across days (Q2, new across-day test).** For each symbol, H1 fitted on the full
session (09:30-16:00) of each of the six new days, and a model with common (alpha, beta) across those days and
day-specific baselines; likelihood-ratio test with 2 x 5 = 10 degrees of freedom (the seven-day version with
2019-12-30, 12 degrees of freedom, is reported alongside). Reported: share of symbols with equality rejected at 1%,
across-day range and coefficient of variation of the branching ratio. *Expectation stated in
advance:* equality is rejected for most symbols, while the branching ratio is above 0.1 on every new day for at
least 80% of symbols. Both parts are tested. The within-day test of Q2 (13 half-hour windows) is also repeated on
each new day and reported per day.

**M3. Next-minute activity (Q3 intraday secondary).** Same forecast exercise on each new day. The single-exponential
Hawkes forecast is said to beat the EWMA of recent counts only if its Spearman correlation is higher on at least 80%
of symbol-days. *Expectation stated in advance:* it does not (as on 2019-12-30).

**M4. Directional links in the intraday network (Q4 intraday).** On each day, the same 16-node model, the 96
ETF-stock LR tests (Holm within the day), the asymmetry Wald tests and the placebo for the ten directed links of the
five key pairs (NVDA-SMH, NVDA-QQQ, AMD-SMH, SPY-QQQ, NVDA-AMD), now with **1,000 shifts** (method in section 5).
The per-day rule for a directed link is unchanged: Holm-significant LR test (for ETF-stock links), observed
branching above the placebo 95% quantile, and asymmetry Wald p < 0.05 in its favour. A directed link is
*directional across days* if it meets the per-day rule on at least 5 of the 6 new days. No expectation is stated:
the 2019-12-30 calls rest on one day.

**M5. Another venue on every day (Q5 intraday).** On each new day, excitation estimated on that day's Nasdaq morning
is applied to the BX full session (baselines re-estimated on BX). *Supported* if the gain over P1 is positive for at
least 80% of symbol-days and the pooled Newey-West t (block differences summed over symbols, blocks of the six days
concatenated in time order) exceeds 2.

**M6. Placebo with 1,000 shifts on 2019-12-30.** The ten directed links of HMD-Q4-ITCH re-tested with 1,000 shifts
(fast method, section 5). Reported next to, not instead of, the published 20-shift results.

**M7. Out-of-time transfer between days (new).** Excitation estimated on one sample day's morning (H1 and P1,
09:30-13:00) is applied, frozen, to the next sample day's full session with baselines re-estimated (pairs in
calendar order: 2019-01-30 -> 2019-03-27 -> 2019-07-30 -> 2019-08-30 -> 2019-10-30 -> 2019-12-30 -> 2020-01-30;
trades). The rule is judged on the five transfers whose evaluation day is new (the transfer into 2019-12-30 is
reported alongside). *Supported* if the gain over P1 is positive for at least 80% of symbol-transfers and the
pooled Newey-West t exceeds 2. This asks whether excitation measured weeks or months earlier still helps.

**Additional analyses repeated on every new day** (same definitions and costs as the original):
* **X1 baseline misspecification:** one-sided sign test over all symbol-days that a constant baseline gives a higher
  branching ratio than the 30-minute baseline.
* **X2 direction of the next mid-price move:** hit rate vs 50% and vs "reverse the last move", and the taker rule
  net of the quoted half-spread at entry and exit plus $0.003 per share per side. An edge is claimed only if the
  mean of the symbol-day averages of net P&L per trade is positive with one-sided p < 0.05 (t-test, each
  symbol-day one observation). *Expectation:* no net edge.
* **X3 intraday alerts:** lift of the next-5-minute trade rate when lambda(t) / training mean >= 3. Alerts are
  said to carry information if the lift exceeds 1 on at least 80% of symbol-days.

## 5. Fast placebo method and its validation

The placebo statistic is the cross-excitation alpha_de of a two-node model (target d, circularly shifted source e).
The likelihood separates by target, so alpha_de depends only on target d's row. The original method re-estimated
both rows, including both decays, for every shift. The fast method fits the two-node model once on the unshifted
data (as before, same 12-point decay grid) and then, for each shift, keeps target d's decay at that estimate and
re-estimates only the row's baseline, self-excitation and cross-excitation weights: one concave maximisation per
shift. Shifts are drawn uniformly in [5%, 95%] of the window, as before; random numbers come from
`numpy.random.default_rng([20261213, YYYYMMDD])`, one stream per day, links in a fixed order (for each key pair in
the order listed in M4, first a <- b, then b <- a). The placebo p-value is (1 + number of shifts with a null value at
least as large as the observed one) / (1 + number of shifts), so its floor is now 1/1001.

**Validation on 2019-12-30 before use.** The 20 offsets of the original run are regenerated (seed 20261128, same
order) and both methods are computed on them for all ten links. The fast method is adopted if, for every link,
the fast and original null values (paired by offset) differ by less than 10% of the link's observed branching value
and the placebo verdict is the same. If not, the original method is used with 200 shifts instead, and the failure
is reported. As a reproducibility check, the regenerated original run is also compared with the published observed
values and null 95% quantiles (reported, with any difference above 1% explained).

## 6. What will not be claimed

Seven sample days from 13 months are still a small sample of market conditions. Results describe these days; they
are not generalised to other periods, venues or symbols. No trading edge is claimed unless the X2 rule above is met
net of costs.
