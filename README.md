# Hawkes Market Detective

Do financial events trigger more events? This repository builds the statistics of self-exciting point processes
from scratch (Poisson and Hawkes processes, maximum likelihood, simulation, goodness of fit, contagion networks)
and uses them on real data: seven days of Nasdaq order-book messages, 35 years of daily semiconductor stock moves,
two decades of SEC filings and live crypto trade feeds. Five research questions were pre-registered before any
model touched real data, and an addendum fixed the tests for six more trading days before they were opened. Four
robustness studies, added after a readiness review, are labelled as not pre-registered.

* **Research terminal:** [rasmuscodes.github.io/projects/hawkes-detective](https://rasmuscodes.github.io/projects/hawkes-detective/)
  (simulation and estimation in the browser, market data, contagion networks, results, a recorded live session,
  downloads)
* **[Research report](docs/RESEARCH_REPORT.md)**, every number with its experiment id
* **[Pre-registration](docs/PREREGISTRATION.md)**, committed first (`9cc3682`), and
  **[addendum 1](docs/PREREGISTRATION_ADDENDUM_1.md)** (`a11ac55`): six more trading days, a 1,000-shift placebo
* **[Tutorial](docs/tutorial/README.md)**, ten chapters of derivations, from Poisson processes to live streaming
  estimation
* **[Live data](docs/LIVE.md)**: streaming architecture, exchange feeds, the daily alert job

## Findings

| Question | Answer |
|---|---|
| Q1. Does a Hawkes model beat a Poisson baseline? | **Intraday, everywhere, on every day:** 23/23 trade and 23/23 quote-change series out of sample on 2019-12-30 (Holm), 138/138 and 138/138 symbol-days on six more days. **Daily large moves scaled by recent volatility: no** (0/14). |
| Q2. How stable are excitation parameters? | They drift within the day (equality rejected for 14/23 symbols) and across days (22/23), but clustering persists in every half-hour and on every day (23/23). |
| Q3. Does intensity predict volatility bursts? | **Not beyond a volatility model.** Daily: Hawkes vs EWMA-t log score t = 0.52. Next-minute activity: an EWMA of counts beats the Hawkes forecast on every day. |
| Q4. Directional or merely correlated? | **Daily: correlated.** Same-day co-moves 6.9x chance, 1/182 lagged links significant. **Milliseconds: ETFs lead stocks** (SMH -> NVDA, QQQ -> NVDA, QQQ -> SPY asymmetric and placebo-robust on 2019-12-30 and on at least 5 of 6 new days; NVDA -> AMD on 5 of 6). |
| Q5. Does clustering survive out of sample? | On another exchange (Nasdaq BX), yes: 23/23, t = 5.5, and 133/133 on the new days. From one sample day to the next (weeks to months later), yes: 115/115. In fresh 2025-26 daily data, no. |
| Trading on it | **No edge after costs.** Next mid-price move called 50-51% correctly; the taker rule loses after the spread on every symbol-day (128/128). |
| Live (exploratory) | Two hours of Coinbase and Kraken trades: the continuously refitted Hawkes model beat Poisson in 21/21 five-minute blocks on each stream, but intensity alerts said nothing about the next five minutes. |
| Robustness (not pre-registered) | The answers hold with every intraday baseline frozen at 13:00 (161/161 symbol-days) and in a point-in-time S&P 500 universe with its later exits (daily: Hawkes beats Poisson for 0/487 stocks after Holm). Intensity adds nothing to forecasts of unusual share volume. TSMC's US-listed shares lead AMD on 5 of 6 days; no daily TSMC link. |

Trades cluster strongly (branching ratio about 0.44 with an exponential kernel, about 0.65 with multi-scale kernels;
power-law tails with exponents 1.2-1.4) and mostly on millisecond time scales. Earnings-release arrivals look
self-exciting only until the reporting calendar is modelled; bankruptcy filings cluster because the same company
files again, not because bankruptcies spread across firms or sectors.

## What is inside

| Part | Where | Checked by |
|---|---|---|
| Point-process engine (NumPy/SciPy, from scratch) | `src/hawkes_detective/` | pytest tests on known answers |
| Exponential, sum-of-exponentials, power-law (Laplace-accelerated), histogram kernels | `kernels.py`, `basis.py`, `decay.py` | brute-force sums, adaptive quadrature |
| Concave profile MLE (projected Newton), direct L-BFGS-B, EM | `linear.py`, `univariate.py` | each other; `tick` library (frozen fixtures) |
| Multivariate networks, discrete-time model for daily ties | `multivariate.py`, `discrete.py` | planted networks, `tick` |
| Ogata thinning and cluster simulation | `simulate.py` | Borel cluster sizes, stationary rates, `tick`'s simulators (same distributions) |
| Time rescaling, KS, Ljung-Box, Newey-West, boundary LR, Holm | `diagnostics.py`, `inference.py` | `scipy`, `statsmodels` |
| Forecasts, next-event probabilities, alerts | `forecast.py`, `metrics.py` | Monte Carlo, `scikit-learn` |
| Nasdaq ITCH 5.0 extractor (raw or gzip stream, order book per symbol) | `data/itch.py`, `scripts/extract_itch*.py` | 17 tests on hand-built binary files and a naive book; raw and gzip reads of a real day identical |
| Live layer: O(K) streaming intensity, rolling refits, prequential scoring, alerts, exchange feeds, SQLite store | `src/hawkes_detective/live/` ([docs/LIVE.md](docs/LIVE.md)) | 24 tests: equal to the batch engine, offline fixture feeds, deterministic replays, the daily job |
| Pre-registered studies, robustness studies R1-R4, Yahoo-only daily re-runs | `src/hawkes_detective/research/`, `scripts/run_research.py` | 47 experiment records in `results/` |
| Research terminal (React 18 + TypeScript, Plotly, KaTeX) | `web/src/` built into `web/app/hmd.js` by `scripts/build_web.py` (no Node needed) | strict type check; 18 checks in V8 (16 of the TypeScript engine against Python golden values, 2 of the experiment-table labels); committed bundle equal to a fresh build |
| HTTP API and CLI | `api.py`, `cli.py` | API/CLI tests |

The library cross-check: the engine's log-likelihoods equal `tick`'s to 1e-7 relative error; fitted parameters agree
with the optimum of `tick`'s likelihood to 1e-5 (univariate) and 5e-4 (3-node network); the non-parametric EM agrees
within 0.01. For the power law, the kernel's values and integrals equal `tick`'s to 1e-10 and the log-likelihood
equals one assembled from `tick`'s kernel code to 1e-9. The estimator recovers the parameters of exponential and
power-law paths simulated by `tick`, and 400 paths from each of the engine's two simulators match 400 from `tick`'s
in mean count and in the distributions of counts and gaps (`scripts/compare_with_tick.py`,
`tests/test_reference_tick.py`). That last check found a bug in the thinning simulator for non-exponential
kernels, fixed on 2026-12-22 (no published result used it; see the report's corrections).

## Quickstart

```bash
python -m venv .venv
.venv/bin/pip install -e ".[research,api,dev]" httpx      # Windows: .venv\Scripts\pip ...
pytest                                                    # engine, references, outputs (no market data needed)

hawkes-detective simulate --mu 0.5 --alpha 0.6 --beta 2 --T 2000 --out events.csv
hawkes-detective fit events.csv --T 2000                  # MLE with standard errors, AIC/BIC
hawkes-detective serve                                    # API + terminal at http://127.0.0.1:8823
```

Live streams (`pip install -e ".[live,api]"`; details in [docs/LIVE.md](docs/LIVE.md)):

```bash
hawkes-detective live synthetic --mu 0.5 --alpha 0.6 --beta 2 --T 3600          # known parameters
hawkes-detective live run --coinbase BTC-USD,ETH-USD --kraken BTC/USD --serve    # public feeds, no API key
hawkes-detective live daily                                                      # end-of-day burst alerts
```

```python
from hawkes_detective import fit_hawkes
fit = fit_hawkes(times, T, family="exponential")          # kernel shape optimised; also family="power_law"
fit.summary()                                             # mu, kernel, branching ratio, standard errors
fit_hawkes(times, T, family="sum_exponential", shape={"betas": [0.1, 1.0, 10.0]})   # fixed decay rates
fit_hawkes(times, T, family="histogram", shape={"edges": [0, 0.5, 1, 2, 4]})        # fixed kernel bins (lags)
```

More in [docs/API.md](docs/API.md).

## Reproducing the research

1. Get the data ([docs/DATA.md](docs/DATA.md)): the Nasdaq ITCH sample files (free; `python scripts/download_itch.py`
   fetches the six addendum days, about 32 GB), a CRSP daily panel (WRDS), Yahoo daily bars and SEC EDGAR (set
   `SEC_USER_AGENT`).
2. `python scripts/extract_itch.py --file <ITCH file> --out data/processed/itch/20191230-nasdaq` (and BX), then
   `python scripts/extract_itch_days.py` for the downloaded days (reads the .gz streams directly)
3. `python scripts/build_data.py all`
4. `python scripts/run_research.py itch itch-network m-validate itch-days daily daily-model edgar synthetic robustness`
   (the intraday network's placebo refits and the seven-day studies take tens of minutes; everything else a few
   minutes). `m-validate` checks the fast placebo method against the original one on 2019-12-30 and writes the
   file the seven-day placebo studies require.
5. `python scripts/make_figures.py`, `python scripts/export_web.py`, then `python scripts/build_web.py --test`
   (`pip install -e ".[web]"`; rebuilds the terminal and its content stamp)

**Without WRDS:** `HMD_DAILY_SOURCE=yahoo python scripts/run_research.py daily` (PowerShell:
`$env:HMD_DAILY_SOURCE = "yahoo"`) runs the seven daily studies on Yahoo closes and writes them next to the CRSP
records with the suffix `-YF`. Yahoo starts in 2000 and its sector index is the mean of today's 12 names, so it is
not survivorship-free; the report compares both. The daily alert job and the CRSP-based robustness studies need CRSP.

The live session record (`HMD-L1-LIVE-CRYPTO`) comes from `python scripts/live_report.py` on a recorded session and
cannot be regenerated without the local store.

## Outputs for other systems

Every experiment writes `results/experiments/<ID>/result.json` (schema `hmd-result-1.0`: protocol, metrics,
verdict, data provenance with SHA-256 and licence class, model version, git commit, timestamps) plus CSV tables;
`results/index.json` lists them. `quant-terminal.yaml` and `results/terminal_experiments.json` follow the quant terminal SDK;
`project.json` describes entry points, outputs, datasets and research questions. See [docs/SCHEMAS.md](docs/SCHEMAS.md).
The project runs on its own.

## Not in this repository

Raw or event-level market data: the Nasdaq sample files may not be redistributed, CRSP and Yahoo data are licensed,
and recorded live trades stay in the local store. Results and the terminal contain fitted parameters, test
statistics, aggregates and open SEC data only.

## Limitations

Seven ITCH sample days from 2019-2020 (the original questions rest on one of them, a quiet holiday-season session),
Nasdaq's own book rather than the consolidated tape, a daily universe of today's large semiconductor names (the
sector index is survivorship-free, the named stocks are not; a point-in-time S&P 500 universe repeats the daily
self-excitation test, not the network), SEC filing dates rather than event times for bankruptcies, one exploratory
two-hour live session, and robustness studies designed after the main results were known. Positive excitation only
(no inhibition).

MIT licence.
