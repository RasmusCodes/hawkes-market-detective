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

**Numerical trap: the "+" in $\lambda(t^+)$.** The kernel is zero at lag 0 (an event does not excite itself at its
own time), so the bound must be taken *just after* $t$. Writing that as $\lambda(t + 10^{-15})$ looks harmless but
fails in floating point: once $t \gtrsim 9$, $t + 10^{-15}$ rounds back to $t$, the newest event's jump
$\phi(0^+)$ drops out of the bound, the bound is too low, and the simulator produces too few events. With a
power-law kernel this gave 117 events per path instead of 199, and the comparison with `tick`'s simulator below
caught it (corrected 2026-12-22). The code now evaluates the right limit directly: every lag is floored at the
smallest positive double, so an event at $t$ contributes $\phi(0^+)$. The exponential path never had the problem,
because its recursion adds the jump explicitly. Thinning also needs a non-increasing kernel: a histogram kernel with
a rising bin, or one starting after lag 0, is refused (use the cluster simulation instead).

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
* `tests/test_reference_tick.py::test_recovers_parameters_from_tick_simulation` (exponential) and
  `test_power_law_loglik_matches_tick_and_recovers_parameters`: the estimator recovers the parameters of paths
  simulated by `tick`'s own simulators, an independent implementation.
* `test_simulators_match_tick_in_distribution`: 400 paths on [0, 200] from `tick` (exponential kernel; power-law
  kernel through its general simulator) against 400 from each of the two simulators here. The mean counts agree
  within 3.5 standard errors, and two-sample KS tests find no difference in the distribution of path counts or of
  gaps between events (p > 0.001). For the exponential kernel `tick`'s mean count also matches the closed form for a
  process started empty, $E\,N(T) = \frac{\mu T}{1-\alpha} - \frac{\mu\alpha}{\beta(1-\alpha)^2}\big(1 - e^{-\beta(1-\alpha)T}\big)$.
