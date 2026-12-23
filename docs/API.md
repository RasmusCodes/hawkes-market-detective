# Interfaces

## Python

```python
import numpy as np
from hawkes_detective import fit_hawkes, fit_poisson, fit_multivariate, fit_discrete, ExpKernel, PiecewiseBaseline
from hawkes_detective.simulate import simulate_hawkes_branching

t = simulate_hawkes_branching(0.5, ExpKernel(0.6, 2.0), 5000.0, np.random.default_rng(1), burn_in=100).times
fit = fit_hawkes(t, 5000.0)                       # exponential kernel, profile MLE
fit.summary()                                     # mu, kernel, branching ratio, se, loglik, AIC/BIC
fit.model.intensity(t, np.linspace(0, 50, 500))   # lambda(t) on a grid
fit_hawkes(t, 5000.0, family="power_law")         # Lomax kernel (Laplace-accelerated)
fit_hawkes(t, 5000.0, family="sum_exponential", shape={"betas": [100, 3, 0.1]})
fit_poisson(t, 5000.0, baseline=PiecewiseBaseline(np.linspace(0, 5000, 11)))
```

| Function | Purpose |
|---|---|
| `fit_poisson(times, T1, T0, baseline)` | homogeneous / piecewise Poisson MLE |
| `fit_hawkes(times, T1, T0, family, baseline, history, shape)` | univariate Hawkes by profile likelihood |
| `fit_exp_direct`, `fit_exp_em` | joint L-BFGS-B and EM estimators (cross-checks) |
| `refit_baseline(model, events, T1, T0)` | re-estimate the baseline with excitation frozen (out-of-sample protocol) |
| `fit_multivariate(per_type, T1, T0, decay, fixed_zero, penalty)` | D-dimensional Hawkes, per-target or shared decay |
| `fit_discrete(N, start, stop, periods, valid, exog)` | discrete-time Hawkes for daily counts |
| `causality.pairwise_lr_tests`, `asymmetry_test`, `placebo_shift_test` | directional tests |
| `diagnostics.rescaled_gaps`, `ks_exponential`, `ljung_box`, `newey_west_tstat` | goodness of fit, comparisons |
| `forecast.expected_count_exp`, `expected_count_sumexp`, `next_mark_probability_exp` | forecasts |
| `live.online.OnlineHawkes`, `next_event_time`, `simulate_online` | O(K) streaming intensity, compensator, log-likelihood; exact event-by-event simulation |
| `live.calibrate.fit_window`, `live.engine.StreamEngine`, `live.service.LiveService` | rolling refits, per-stream engine, the asyncio service ([LIVE.md](LIVE.md)) |
| `live.daily.run_daily` | end-of-day burst alerts with the frozen research model |

```python
from hawkes_detective.live.online import OnlineHawkes
state = OnlineHawkes(mu=0.5, theta=[0.6], betas=[2.0]).start_at(0.0)
lam, comp = state.update(1.25)        # lambda(t-) at the event and Lambda since the previous clock
state.intensity(1.30)                 # intensity at any later time, O(K)
```

## Command line

```bash
hawkes-detective simulate --mu 0.5 --alpha 0.6 --beta 2 --T 1000 --seed 1 --out events.csv
hawkes-detective fit events.csv --T 1000 --family exponential --bins 1
hawkes-detective results
hawkes-detective serve --port 8823        # API + research terminal at http://127.0.0.1:8823

# live streams (pip install -e ".[live,api]"); every one writes a SQLite store and a JSON snapshot
hawkes-detective live run --coinbase BTC-USD,ETH-USD --kraken BTC/USD [--jsonl FILE] [--duration 7200] [--serve]
hawkes-detective live replay --day 20191230 --symbols NVDA,AMD,SMH,QQQ [--venue bx] [--kind mid] [--speed 0]
hawkes-detective live synthetic --mu 0.5 --alpha 0.6 --beta 2 [--T 3600] [--speed 0]
hawkes-detective live status [--db data/live/live.sqlite]
hawkes-detective live daily [--start 2010-01-01] [--log logs/live_daily.log]
```

Options shared by `live run`, `live replay` and `live synthetic`: `--db`, `--snapshot`, `--serve`, `--host`,
`--port`, `--tick`, `--block`, `--window`, `--every`, `--warmup`, `--min-events`, `--enter`, `--exit`, `--cooldown`
(defaults in [LIVE.md](LIVE.md)).

## HTTP API (`pip install -e ".[api]"`)

| Method | Path | Body / result |
|---|---|---|
| GET | `/api/health` | `{"status", "package_version", "model_version"}` |
| GET | `/api/project` | `project.json` |
| GET | `/api/experiments` | `results/index.json` (schema `schemas/index.schema.json`) |
| GET | `/api/experiments/{id}` | one record (schema `schemas/experiment.schema.json`) |
| GET | `/api/experiments/{id}/tables/{name}` | CSV text |
| POST | `/api/simulate` | `{family, mu, alpha, beta, c, theta, T, seed, grid_points}` -> `{events, parent, generation, grid, intensity, branching_ratio, stationary_rate}` |
| POST | `/api/fit` | `{events, T, T0, families, baseline_bins}` -> per family: `summary()` + `baseline_edges` + `residuals` (KS, Ljung-Box) + `qq` (+ `excitation_at_zero` for Hawkes families). Events in `[T0, T)` are scored; earlier events act as history that excites the window. Families: `poisson`, `exponential`, `power_law` |
| GET | `/api/live/status` | status of the running live session (per stream: rate in the last minute, current intensity and ratio, alert state, parameter version, branching ratio, mean lag, scored blocks, gain, Newey-West t), or a summary of the saved snapshot (`from_snapshot: true`); 404 if there is neither |
| GET | `/api/live/snapshot` | full snapshot, schema `hmd-live-1.0` ([SCHEMAS.md](SCHEMAS.md#live-snapshot-hmd-live-10)) |
| GET | `/api/live/stream` | server-sent events, one status message per second, keep-alive comments; 503 when no session runs in this process |
| GET | `/api/live/daily` | `results/live/daily_alerts.json`; 404 before the first run |

Input limits: at most 200,000 events per request, at least 5 of them in `[T0, T)`; alpha < 1 for simulation. The
live endpoints answer from the running session when the API is started by `hawkes-detective live ... --serve`, and
from `results/live/session_snapshot.json` otherwise.

Standard errors in `summary()["se"]`: `mu` (one per baseline bin), `theta` (one per kernel weight; for a single
exponential or power-law kernel, `se["theta"][0]` is the branching ratio's), and the shape parameters from the
profile likelihood's curvature: `beta` for the exponential kernel, `c` and `tail_theta` for the power law (each
also on the log scale, `log_beta`, `log_c`, `log_tail_theta`). Undefined values come back as `null`: a parameter on
its bound (an excitation estimate of exactly zero, for example) has no standard error.
