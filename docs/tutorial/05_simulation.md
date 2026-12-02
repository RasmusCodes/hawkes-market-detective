# 5. Exact simulation

Simulation serves three purposes here: synthetic data with known answers for every test, parametric
bootstraps, and the interactive simulator in the research terminal.

## Ogata's modified thinning (1981)

Thinning (chapter 1) needs an upper bound on the intensity. For a Hawkes process with a non-increasing kernel the
intensity can only *decrease* between events, so right after the current time it bounds itself until the next
accepted event:

1. At time $t$, set $\bar\lambda = \lambda(t^+)$ (including any jump at $t$).
2. Propose $s = t + E$, $E \sim \text{Exp}(\bar\lambda)$.
3. Accept $s$ with probability $\lambda(s)/\bar\lambda$; either way set $t = s$ and repeat.

Rejected proposals still move time forward, and the bound is recomputed from the (lower) intensity at the new
time. Correctness follows from the thinning argument applied piece by piece between accepted events. For the
exponential kernel the excitation is carried with the recursion of chapter 3 ($O(1)$ per proposal); for other
kernels it is recomputed from the history ($O(n)$ per proposal, fine for tutorial-sized paths).
`simulate_hawkes_thinning(..., return_trace=True)` returns every proposal, its bound and its acceptance.

![Ogata thinning](../figures/08_ogata.png)

**Multivariate:** the total intensity $\sum_d \lambda_d(t^+)$ bounds itself; an accepted point is assigned to type
$d$ with probability $\lambda_d/\sum_e\lambda_e$ (`simulate_multivariate_thinning`).

## Cluster (branching) simulation (Moller and Rasmussen 2005)

Use the branching representation directly:

1. Immigrants: Poisson process with rate $\mu(t)$ (thinning if time-varying).
2. Generation $g+1$: each event of generation $g$ gets Poisson($\alpha$) children at delays drawn from $f$
   (exponential, mixture, Lomax by inverse CDF, or histogram).
3. Stop when a generation is empty; drop events beyond $T$.

Every generation is one vectorised NumPy step, so a million events take a fraction of a second, and the output
records each event's parent and generation (Figure 4), which is how the EM responsibilities of chapter 4 can be
compared with the truth. Requires $\alpha < 1$ (for multivariate: spectral radius $< 1$).

**Edge effects.** Both methods start with an empty history, so early events lack the excitation of earlier
(unsimulated) activity and the path starts below the stationary rate. Use `burn_in` to simulate on
$[-b, T)$ and keep $[0, T)$; children of burn-in events still count.

## Checks

* `test_thinning_and_branching_agree`: the two simulators give the same mean count on [0, 200].
* `test_cluster_sizes_follow_borel`: cluster sizes match the Borel distribution.
* `test_multivariate_thinning_matches_rates`: event rates match $m = (I - G)^{-1}\mu$.
* `tests/test_reference_tick.py::test_recovers_parameters_from_tick_simulation`: our estimator recovers the
  parameters of a path simulated by `tick`'s own simulator, an independent implementation.
