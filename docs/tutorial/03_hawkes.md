# 3. Hawkes processes and the branching interpretation

## Intuition

Hawkes (1971): every event raises the intensity for a while.

$$\lambda(t) = \mu(t) + \sum_{t_j < t} \phi(t - t_j), \qquad \phi \ge 0. \tag{3.1}$$

$\mu(t)$ is the **baseline** (events that arrive for exogenous reasons: news, the opening auction, an earnings
calendar) and $\phi$ is the **excitation kernel**: how strongly, and for how long, one event raises the chance
of the next. A burst of trades is then partly the market reacting to itself.

## The branching (cluster) interpretation

Write $\phi(t) = \alpha f(t)$ with $f$ a probability density on $(0, \infty)$ and
$\alpha = \int_0^\infty \phi(t)\,dt$. The Hawkes process is equivalent to the following population process
(Hawkes and Oakes, 1974):

1. **Immigrants** arrive as a Poisson process with rate $\mu(t)$.
2. **Every event** (immigrant or not) independently has a Poisson($\alpha$) number of **children**, each born
   after a delay drawn from $f$.

Why this is the same process: given the history, the children of the existing events arrive at rate
$\sum_j \alpha f(t - t_j) = \sum_j \phi(t - t_j)$, and immigrants at $\mu(t)$; independent Poisson streams add
up to (3.1).

**The branching ratio $n = \alpha$** is the mean number of direct children per event, so it measures
self-excitation:

* number of events in a cluster (immigrant + all descendants): $1 + n + n^2 + \dots = 1/(1-n)$ if $n < 1$;
* stationary mean intensity: $\bar\lambda = \mu + n\bar\lambda \Rightarrow \bar\lambda = \mu/(1-n)$;
* share of events that are endogenous (triggered by other events): $n$;
* $n \ge 1$: clusters never die out on average and the process explodes (no stationary version).

With Poisson($n$) offspring the total cluster size has the Borel distribution
$P(S = k) = e^{-nk}(nk)^{k-1}/k!$; `tests/test_models.py::test_cluster_sizes_follow_borel` checks the simulator
against it.

![Branching structure](../figures/04_branching.png)

## Kernels implemented

| Kernel | $f(t)$ | Integral $F(t)$ | Mean lag |
|---|---|---|---|
| Exponential | $\beta e^{-\beta t}$ | $1 - e^{-\beta t}$ | $1/\beta$ |
| Sum of exponentials | $\sum_k w_k \beta_k e^{-\beta_k t}$ | $\sum_k w_k (1 - e^{-\beta_k t})$ | $\sum_k w_k / \beta_k$ |
| Power law (Lomax / Omori) | $\theta c^\theta (t + c)^{-(1+\theta)}$ | $1 - (c/(t+c))^\theta$ | $c/(\theta - 1)$, infinite if $\theta \le 1$ |
| Histogram (non-parametric) | $\sum_b h_b \mathbf{1}[t \in B_b]/|B_b|$ | piecewise linear | $\sum_b h_b \bar t_b$ |

The convention $\phi = \alpha f$ matches the `tick` library ($\phi = \alpha\beta e^{-\beta t}$). Each kernel in
`kernels.py` has its density, integral, a sampler for offspring delays (inverse CDF for the power law:
$t = c(U^{-1/\theta} - 1)$) and its mean lag; `test_kernel_integral_and_sampler` checks the integrals by
adaptive quadrature and the samplers against the CDF.

`tick` writes its power law as $m\,(c + t)^{-p}$ on $[0, \text{support}]$. Matching the two forms gives cutoff $c$,
exponent $p = 1 + \theta$ and multiplier $m = \alpha\theta c^\theta$. With that mapping the kernel values and
integrals here equal `tick`'s to $10^{-10}$ relative error (`test_power_law_kernel_matches_tick`). One difference
is real: `tick` cuts the kernel off at its support, which for a heavy tail removes visible mass. With
$\theta = 0.4$ and $c = 0.01$, a support of $10^8$ still leaves out $(c/(10^8 + c))^\theta \approx 10^{-4}$ of the
kernel's total mass $\alpha$.

## The exponential recursion (why the exponential kernel is fast)

Naively, $\lambda(t_i)$ sums over all earlier events: $O(n^2)$ work. For the exponential kernel define

$$A_i = \sum_{j < i} e^{-\beta (t_i - t_j)}.$$

Then, splitting off the most recent event,

$$A_i = e^{-\beta (t_i - t_{i-1})} \Big(1 + \sum_{j < i-1} e^{-\beta (t_{i-1} - t_j)}\Big) = e^{-\beta (t_i - t_{i-1})} (1 + A_{i-1}), \tag{3.4}$$

so $\lambda(t_i) = \mu + \alpha\beta A_i$ costs $O(1)$ per event. The compensator also has a closed form:

$$\Lambda(T) = \mu T + \alpha \sum_j \big(1 - e^{-\beta (T - t_j)}\big).$$

![Intensity and recursion](../figures/03_intensity_recursion.png)

**Three implementations** live in `decay.py` and are tested against each other:

1. `decay_sums_bruteforce`: the $O(n m)$ double sum, the reference.
2. `decay_sums_loop`: recursion (3.4) in pure Python. Ties need care: events with the same timestamp must not
   excite each other, so the "+1" of the previous event is held back until time moves on.
3. `decay_sums`: vectorised and numerically safe. The tempting identity
   $A_i = e^{-\beta t_i}\sum_{j<i} e^{\beta t_j}$ overflows as soon as $\beta t > 709$ (a 1 ms decay over a
   6.5-hour trading day gives $\beta T \approx 2\times10^7$). The implementation accumulates
   $\log\sum e^{\beta(t_j - c_0)}$ with `np.logaddexp.accumulate` inside chunks of 4096 events, relative to each
   chunk's first event $c_0$, and carries a log-sum between chunks. Magnitudes stay small, so rounding error
   stays near machine precision (`test_decay_sums_extreme_beta_no_overflow`).

## Power laws as mixtures of exponentials

Long-memory kernels, $f(t) \propto t^{-(1+\theta)}$, appear in high-frequency data (Hardiman, Bercot and Bouchaud
2013). Evaluating them exactly costs $O(n^2)$. The Gamma-function identity

$$(x + c)^{-(1+\theta)} = \frac{1}{\Gamma(1+\theta)} \int_0^\infty s^\theta e^{-s(x + c)}\,ds$$

writes the Lomax density as a continuous mixture of exponentials. Substituting $s = e^u$ and applying the
trapezoidal rule on an even grid $u_m$ with step $h$:

$$f(x) \approx \sum_m w_m e^{-s_m x}, \qquad w_m = \frac{\theta c^\theta}{\Gamma(1+\theta)} s_m^{\theta+1} e^{-s_m c}\, h.$$

For integrands that are analytic in a strip, the trapezoidal rule converges geometrically in $1/h$; with
$h = 0.3$ the representation matches the exact sums to about $10^{-6}$ relative error
(`test_powerlaw_laplace_representation`). The decay sums $S_m(t_i) = \sum_{j<i} e^{-s_m (t_i - t_j)}$ do not
depend on $(c, \theta)$, so they are computed once with the fast routine and every likelihood evaluation becomes
a matrix-vector product. On 6,000 events this cut a power-law fit from 333 s to 3 s with identical estimates.

![Kernels and the Laplace representation](../figures/05_kernels_laplace.png)

## Assumptions and limitations

* Excitation is positive only ($\phi \ge 0$). Inhibition (an event lowering the intensity) needs non-linear
  Hawkes models, not implemented here.
* The baseline must carry all exogenous variation. If it does not, the kernel absorbs it and the branching
  ratio is inflated (experiment HMD-S2: with *no* excitation at all, a constant baseline fitted to U-shaped
  intraday activity reports $n \approx 0.95$, and 30-minute bins still leave 0.28; with a true 0.3 the two
  baselines give 0.56 and 0.30):

  ![Baseline misspecification](../figures/11_baseline_misspecification.png)
* A single exponential has one time scale. Market data have several (milliseconds to minutes), which is why the
  multi-scale and power-law kernels exist and why the single-exponential model forecasts minute-scale activity
  badly (experiment HMD-Q3-ITCH).
