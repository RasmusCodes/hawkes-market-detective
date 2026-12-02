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

## Command line

```bash
hawkes-detective simulate --mu 0.5 --alpha 0.6 --beta 2 --T 1000 --seed 1 --out events.csv
hawkes-detective fit events.csv --T 1000 --family exponential --bins 1
hawkes-detective results
hawkes-detective serve --port 8823        # API + research terminal at http://127.0.0.1:8823
```

## HTTP API (`pip install -e ".[api]"`)

| Method | Path | Body / result |
|---|---|---|
| GET | `/api/health` | `{"status", "package_version", "model_version"}` |
| GET | `/api/project` | `project.json` |
| GET | `/api/experiments` | `results/index.json` (schema `schemas/index.schema.json`) |
| GET | `/api/experiments/{id}` | one record (schema `schemas/experiment.schema.json`) |
| GET | `/api/experiments/{id}/tables/{name}` | CSV text |
| POST | `/api/simulate` | `{family, mu, alpha, beta, c, theta, T, seed, grid_points}` -> `{events, parent, generation, grid, intensity, branching_ratio, stationary_rate}` |
| POST | `/api/fit` | `{events, T, T0, families, baseline_bins}` -> per family: `summary()` + `residuals` (KS, Ljung-Box) + `qq` |

Input limits: at most 200,000 events per request; alpha < 1 for simulation.
