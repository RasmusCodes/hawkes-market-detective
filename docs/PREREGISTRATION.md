# Pre-registration

Written on 2026-11-28 and committed on 2026-11-30, **before any model was fitted to real data**. At this point the engine had only been run on
simulated data and in the cross-checks against `tick`. What had been looked at in the real data: event counts per
symbol, median quoted spreads and the number of filings per year (needed to size the study). No intensity, branching
ratio, likelihood or forecast on real data had been computed.

Everything below is fixed in advance: datasets, event definitions, train/test splits, the model menu, test statistics
and the decision rule for each research question. Deviations, if any, are listed at the end of the research report
with the reason.

## 1. Datasets

| Id | Source | Licence class | Window | Events |
|---|---|---|---|---|
| ITCH-NQ | Nasdaq TotalView-ITCH 5.0 sample file, 2019-12-30 | exchange sample (derived statistics only) | 09:30-16:00 ET | trades and mid-price changes, 23 symbols |
| ITCH-BX | Nasdaq BX ITCH sample file, same day | exchange sample | 09:30-16:00 ET | same, replication venue |
| CRSP-D | CRSP daily stock file (WRDS) | vendor (derived only) | 1990-01-02 to 2024-12-31 | daily large moves |
| YH-D | Yahoo Finance adjusted closes | vendor (derived only) | 2025-01-02 to 2026-11-27 | fresh out-of-time test only |
| EDGAR-ER | SEC EDGAR 8-K Item 2.02, ~50 US semiconductor issuers | open | 2009 to 2026-11 | earnings releases |
| EDGAR-8K | SEC EDGAR, all 8-K / 8-K/A of the same issuers | open | 2009 to 2026-11 | corporate disclosures ("news") |
| EDGAR-BK | SEC EDGAR full-text search, every 8-K reporting Item 1.03 | open | 2004-08-23 to 2026-11-27 | bankruptcy / receivership filings ("credit events") |

The 23 ITCH symbols: NVDA AMD INTC MU AVGO QCOM TXN AMAT LRCX KLAC ADI MCHP NXPI MRVL XLNX TSM ASML (semiconductors,
incl. suppliers and competitors of NVDA), SMH SOXX QQQ SPY (ETFs), AAPL MSFT (large non-semiconductor stocks).

The daily network: NVDA AMD AVGO MU INTC QCOM TXN AMAT LRCX KLAC ADI MCHP, plus SEMI (equal-weighted index of every
semiconductor stock in the CRSP file on that day, including firms later acquired or delisted: Xilinx, Altera, Linear,
Maxim, Broadcom Corp., National Semiconductor, LSI and others, so the sector node is free of survivorship bias) and
MKT (CRSP S&P 500 value-weighted return).

## 2. Event definitions

* **Trade** (ITCH): executions with the same nanosecond timestamp and aggressor side are one aggressive order and
  count as one event.
* **Mid-price change** (ITCH): a change in the midpoint of the Nasdaq best bid and offer, signed up or down.
* **Large move** (daily): |r_t| > k * sigma_{t-1}, sigma from an exponentially weighted average of squared returns
  (lambda = 0.94) using returns up to t-1 only, 60-day burn-in. **k = 2.5 is primary**, k = 3 a robustness check.
* **Burst day** (daily, research question 3): |r_t| above the 97.5% quantile of |r| in the stock's training window.
* **Earnings release / 8-K / bankruptcy filing**: EDGAR acceptance time (earnings, 8-K) or filing date (bankruptcy);
  time unit = business days (bankruptcy, 8-K arrivals) or trading days.

## 3. Splits (always chronological)

| Data | Train | Test | Fresh test |
|---|---|---|---|
| ITCH-NQ | 09:30-13:00 | 13:00-16:00 | ITCH-BX (other venue, same day) |
| CRSP-D | 2000-01-03 to 2012-12-31 | 2013-01-02 to 2024-12-31 | YH-D 2025-01-02 to 2026-11-27 |
| EDGAR-ER, EDGAR-8K | 2009 to 2018 | 2019 to 2026-11 | - |
| EDGAR-BK | 2004-08-23 to 2014-12-31 | 2015-01-01 to 2026-11-27 | - |

No hyperparameter is tuned on test data. The decay of every kernel is estimated by maximum likelihood on the training
window. **Intraday baselines:** a single trading day cannot provide an afternoon seasonal profile from a morning
training window, so in the ITCH test window every model's baseline (one rate per 30-minute bin, or one constant) is
re-estimated on the test window while all excitation parameters stay frozen at their training values. Because every
model gets the same baseline treatment, the out-of-sample comparison isolates the excitation component. Daily and
EDGAR models are fully out of sample (baselines carried forward from the training window).

## 4. Model menu

| Code | Model |
|---|---|
| P0 | homogeneous Poisson |
| P1 | inhomogeneous Poisson (piecewise-constant baseline: 30-minute bins intraday; calendar years for daily and EDGAR data, last training year carried forward out of sample) |
| H0 | exponential Hawkes, constant baseline |
| H1 | exponential Hawkes, same piecewise baseline as P1 |
| HP | power-law Hawkes, piecewise baseline (ITCH; 6 most active semiconductor names, cost) |
| HM | multi-scale Hawkes, 4 exponentials with fixed decays 1 ms, 30 ms, 1 s, 30 s (ITCH) |
| DH | discrete-time multivariate Hawkes (geometric kernel, per-target decay) for daily data |

## 5. Research questions and decision rules

Multiple testing: Holm correction within each family listed. One-sided tests where the question is directional.

**Q1. Does a Hawkes model outperform a Poisson baseline?**
Primary comparison H1 vs P1 (same baseline, so the only difference is self-excitation); secondary H0 vs P0.
Statistic: out-of-sample log-likelihood difference per block (ITCH: 5-minute blocks of the test window, 36 blocks;
daily: calendar months; EDGAR: quarters), mean difference with a Newey-West t-statistic. Families: ITCH-NQ trades
(23), ITCH-NQ mid-price changes (23), daily large moves (12 stocks + SEMI + MKT), EDGAR (3 series).
*Supported* for a series if the Holm-adjusted one-sided p < 0.05.

**Q2. How stable are the excitation parameters?**
Intraday: H1 fitted separately on each of the 13 half-hour windows of ITCH-NQ per symbol; likelihood-ratio test of
common (alpha, beta) across windows (chi-square with 2 x 12 degrees of freedom, baselines window-specific).
Daily: H1 per stock on seven 5-year windows 1990-2024. Report the across-window range and coefficient of variation of
the branching ratio and the share of series where equality is rejected at 1%.
*Expectation stated in advance:* equality is rejected for most series (parameters drift), while the qualitative
finding (branching ratio well above zero) holds in every window. Both parts are tested and reported.

**Q3. Can event intensity predict volatility bursts?**
Daily, per stock, test window 2013-2024 and fresh window 2025-2026: probability of a burst day tomorrow from
(a) the discrete-time Hawkes model fitted on burst days of the training window, (b) an EWMA-volatility model
(P(|r| > q) with a Student-t whose degrees of freedom are fitted on the training window), (c) the training base rate.
Metrics: log score and AUC. Statistic: Diebold-Mariano on daily log-score differences pooled across stocks
(Newey-West). *Supported* only if Hawkes beats **EWMA** (not just the base rate) with one-sided p < 0.05.
Intraday secondary: trade count in the next 60 s from the Hawkes expected count vs an EWMA of recent counts (10-second
grid, test window), Spearman correlation and AUC for the top-decile minute.

**Q4. Are relationships directional or merely correlated?**
Daily network (14 nodes, DH, full CRSP window 2000-2024 with k = 2.5): (i) lagged cross-excitations alpha_de with
boundary-corrected likelihood-ratio tests, Holm over the 182 ordered pairs; (ii) same-day co-occurrence ratio
(observed joint event days / expected under conditional independence); (iii) NVDA -> peer placebo with 50 circular
shifts. *Expectation stated in advance:* strong same-day dependence (ratio well above 1) and few significant lagged
links, i.e. mostly correlated rather than directional at daily frequency.
Intraday network (ITCH-NQ trades, 16 nodes: 12 semiconductor names + SMH SOXX QQQ SPY), H1-type exponential model
with per-target decay: LR tests for ETF -> stock and stock -> ETF links, asymmetry Wald tests, and placebo shifts
(20 shifts) for NVDA<->SMH, NVDA<->QQQ, AMD<->SMH, SPY<->QQQ, NVDA<->AMD. A link counts as *directional* if it is
significant (Holm), survives the placebo (observed above the placebo 95% quantile) and is asymmetric (Wald p < 0.05).

**Q5. Does event clustering survive out-of-sample testing?**
Same statistics as Q1 on the fresh windows (ITCH-BX for intraday; YH-D 2025-2026 for daily, models trained on
2000-2012), plus the branching ratio re-estimated on the test window with a 95% interval.
*Supported* if the out-of-sample gain over P1 is positive for at least 80% of series and the pooled Newey-West t > 2.

**Additional pre-specified analyses**
* **Baseline misspecification:** branching ratio of H0 vs H1 per ITCH symbol; one-sided sign test that H0 is higher.
* **Direction of the next move (trading application):** two-type up/down Hawkes on ITCH mid-price changes;
  out-of-sample hit rate for the sign of the next change vs 50% and vs a "reverse the last change" rule; a taker
  strategy that pays the quoted half-spread on entry and exit plus $0.003 per share. Daily: signed large moves ->
  next-day return sign, long/short with 5 bps per side. An edge is claimed only if net P&L is positive with
  p < 0.05 out of sample. *Expectation:* hit rates above 50% intraday, no net edge.
* **Alert system:** daily: alert when the Hawkes probability of an event tomorrow exceeds the training-window 90th
  percentile; compare precision, recall and lift with an EWMA-volatility alert tuned to the same alert rate on the
  training window. Intraday: alert when lambda(t) / training mean > 3; report the next-5-minute activity ratio.
* **News and credit events:** EDGAR-ER and EDGAR-8K arrivals with a calendar baseline (P1) vs H1; EDGAR-BK with
  yearly baselines vs H1 and a 6-sector (SIC division) multivariate model for cross-sector excitation. Earnings
  releases as exogenous input to daily large moves: share of large-move days within one trading day after a release.

## 6. What will not be claimed

No result in this repository is a claim of a tradable edge unless it passes the out-of-sample rule above net of
costs. Simulated results are labelled synthetic; ITCH results come from one trading day and are not generalised
beyond it.
