# A working tutorial on point processes and Hawkes models

Each chapter follows the same pattern: the intuition first, then the derivation step by step, the place in
`src/hawkes_detective` where the algorithm is implemented from scratch, the library it is checked against, its
assumptions and numerical pitfalls, and a synthetic example where the right answer is known (with the test that
enforces it). Figures show intermediate quantities, not only final estimates; they are produced by
`scripts/make_figures.py`. The research terminal has interactive versions of most of them.

| Chapter | Topic | Code |
|---|---|---|
| [1](01_poisson.md) | Counting processes, homogeneous and inhomogeneous Poisson processes, thinning | `univariate.fit_poisson`, `simulate.simulate_poisson`, `simulate.simulate_inhomogeneous` |
| [2](02_likelihood.md) | Conditional intensity, compensator and the point-process likelihood | `univariate.HawkesModel` |
| [3](03_hawkes.md) | Hawkes processes, kernels, the branching interpretation, stationarity | `kernels`, `decay`, `basis` |
| [4](04_estimation.md) | Maximum likelihood: concavity, profile likelihood, Newton, EM, standard errors | `linear`, `univariate.fit_*` |
| [5](05_simulation.md) | Exact simulation: Ogata thinning and the cluster representation | `simulate` |
| [6](06_multivariate.md) | Mutually exciting processes, the branching matrix, networks and causality tests | `multivariate`, `causality` |
| [7](07_discrete_time.md) | Daily data, ties and the discrete-time Hawkes model | `discrete` |
| [8](08_diagnostics.md) | Goodness of fit: time rescaling, KS, Ljung-Box, out-of-sample comparisons | `diagnostics`, `inference` |
| [9](09_forecasting.md) | Forecasting intensities, next-event probabilities and alert rules | `forecast`, `metrics` |
| [10](10_live.md) | Live estimation: the O(K) streaming state, prequential scores, rolling refits, exact event-by-event simulation, alert duration | `live.online`, `live.engine`, `live.calibrate`, `live.alerts` |

Notation: events $t_1 < t_2 < \dots < t_n$ on $[0, T)$; $N(t)$ counts events up to $t$; $\mathcal{H}_t$ is the
history (everything observed before $t$).
