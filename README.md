# Hawkes Market Detective

Do financial events trigger more events? This repository builds the statistics of self-exciting point processes
from scratch (Poisson and Hawkes processes, maximum likelihood, simulation, goodness of fit, contagion networks)
and uses them on real data: a full day of Nasdaq order-book messages, 35 years of daily semiconductor stock moves
and two decades of SEC filings. Five research questions were pre-registered before any model touched real data.

* **Research terminal:** [rasmuscodes.github.io/projects/hawkes-detective](https://rasmuscodes.github.io/projects/hawkes-detective/)
  (live simulation and estimation in the browser, market data, contagion networks, results, downloads)
* **[Research report](docs/RESEARCH_REPORT.md)**, every number with its experiment id
* **[Pre-registration](docs/PREREGISTRATION.md)**, committed first (`9cc3682`)
* **[Tutorial](docs/tutorial/README.md)**, nine chapters of derivations, from Poisson processes to forecasting

## Findings

| Question | Answer |
|---|---|
| Q1. Does a Hawkes model beat a Poisson baseline? | **Intraday, everywhere:** 23/23 trade and 23/23 quote-change series out of sample (Holm). **Daily large moves scaled by recent volatility: no** (0/14). |
| Q2. How stable are excitation parameters? | They drift within the day (equality rejected for 14/23 symbols) but clustering persists in every half-hour (23/23). |
| Q3. Does intensity predict volatility bursts? | **Not beyond a volatility model.** Daily: Hawkes vs EWMA-t log score t = 0.52. Next-minute activity: an EWMA of counts beats the Hawkes forecast. |
| Q4. Directional or merely correlated? | **Daily: correlated.** Same-day co-moves 6.9x chance, 1/182 lagged links significant. **Milliseconds: ETFs lead stocks** (SMH -> NVDA, QQQ -> NVDA, QQQ -> SPY asymmetric and placebo-robust). |
| Q5. Does clustering survive out of sample? | On another exchange (Nasdaq BX), yes: 23/23, t = 5.5. In fresh 2025-26 daily data, no. |
| Trading on it | **No edge after costs.** Next mid-price move called 50% correctly (a "reverse the last move" rule: 52%); every taker strategy loses after the spread. |

Trades cluster strongly (branching ratio about 0.44 with an exponential kernel, about 0.65 with multi-scale kernels;
power-law tails with exponents 1.2-1.4) and mostly on millisecond time scales. Earnings-release arrivals look
self-exciting only until the reporting calendar is modelled; bankruptcy filings cluster because the same company
files again, not because bankruptcies spread across firms or sectors.

## What is inside

| Part | Where | Checked by |
|---|---|---|
| Point-process engine (NumPy/SciPy, from scratch) | `src/hawkes_detective/` | 50+ pytest tests on known answers |
| Exponential, sum-of-exponentials, power-law (Laplace-accelerated), histogram kernels | `kernels.py`, `basis.py`, `decay.py` | brute-force sums, adaptive quadrature |
| Concave profile MLE (projected Newton), direct L-BFGS-B, EM | `linear.py`, `univariate.py` | each other; `tick` library (frozen fixtures) |
| Multivariate networks, discrete-time model for daily ties | `multivariate.py`, `discrete.py` | planted networks, `tick` |
| Ogata thinning and cluster simulation | `simulate.py` | Borel cluster sizes, stationary rates, `tick` simulator |
| Time rescaling, KS, Ljung-Box, Newey-West, boundary LR, Holm | `diagnostics.py`, `inference.py` | `scipy`, `statsmodels` |
| Forecasts, next-event probabilities, alerts | `forecast.py`, `metrics.py` | Monte Carlo, `scikit-learn` |
| Pre-registered studies | `src/hawkes_detective/research/`, `scripts/run_research.py` | 21 experiment records in `results/` |
| Research terminal (vanilla ES modules, Plotly, KaTeX; no build step) | `web/` | JS engine vs Python golden values (14 checks) |
| HTTP API and CLI | `api.py`, `cli.py` | API/CLI tests |

The library cross-check: the engine's log-likelihoods equal `tick`'s to 1e-7 relative error; fitted parameters agree
with the optimum of `tick`'s likelihood to 1e-5 (univariate) and 5e-4 (3-node network); the non-parametric EM agrees
within 0.01; and the estimator recovers the parameters of paths simulated by `tick` (`scripts/compare_with_tick.py`,
`tests/test_reference_tick.py`).

## Quickstart

```bash
python -m venv .venv
.venv/bin/pip install -e ".[research,api,dev]" httpx      # Windows: .venv\Scripts\pip ...
pytest                                                    # engine, references, outputs (no market data needed)

hawkes-detective simulate --mu 0.5 --alpha 0.6 --beta 2 --T 2000 --out events.csv
hawkes-detective fit events.csv --T 2000                  # MLE with standard errors, AIC/BIC
hawkes-detective serve                                    # API + terminal at http://127.0.0.1:8823
```

```python
from hawkes_detective import fit_hawkes
fit = fit_hawkes(times, T, family="exponential")          # or "power_law", "sum_exponential", "histogram"
fit.summary()                                             # mu, kernel, branching ratio, standard errors
```

More in [docs/API.md](docs/API.md).

## Reproducing the research

1. Get the data ([docs/DATA.md](docs/DATA.md)): the Nasdaq ITCH sample files (free), a CRSP daily panel (WRDS),
   Yahoo daily bars and SEC EDGAR (set `SEC_USER_AGENT`).
2. `python scripts/extract_itch.py --file <ITCH file> --out data/processed/itch/20191230-nasdaq` (and BX)
3. `python scripts/build_data.py all`
4. `python scripts/run_research.py itch itch-network daily edgar synthetic` (the intraday network's placebo refits
   take about 40 minutes; everything else a few minutes)
5. `python scripts/make_figures.py`, `python scripts/export_web.py`, `python scripts/stamp_web_version.py`

## Outputs for other systems

Every experiment writes `results/experiments/<ID>/result.json` (schema `hmd-result-1.0`: protocol, metrics,
verdict, data provenance with SHA-256 and licence class, model version, git commit, timestamps) plus CSV tables;
`results/index.json` lists them. `rts.yaml` and `results/rts_experiments.json` follow the RTS quant terminal SDK;
`project.json` describes entry points, outputs, datasets and research questions. See [docs/SCHEMAS.md](docs/SCHEMAS.md).
The project runs on its own; no central platform is required.

## Not in this repository

Raw or event-level market data: the Nasdaq sample files may not be redistributed, CRSP and Yahoo data are licensed.
Results and the terminal contain fitted parameters, test statistics, aggregates and open SEC data only.

## Limitations

One ITCH day (2019-12-30, a quiet holiday-season session), Nasdaq's own book rather than the consolidated tape, a
daily universe of today's large semiconductor names (the sector index is survivorship-free, the named stocks are
not), and SEC filing dates rather than event times for bankruptcies. Positive excitation only (no inhibition).

MIT licence.
