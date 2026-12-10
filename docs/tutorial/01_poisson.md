# 1. Counting processes and Poisson processes

## Intuition

A point process is a random collection of times. Financial examples: trade executions, quote changes, days with
a large price move, earnings releases, bankruptcy filings. It is described by its counting process $N(t)$, the
number of events in $[0, t]$, a step function that jumps by one at each event.

The simplest model says events arrive *independently of each other* at a constant rate $\mu$: in any short
interval of length $h$, an event occurs with probability $\mu h + o(h)$, independently of the past. That is the
homogeneous Poisson process, and it is the null hypothesis against which every clustering claim in this
repository is tested.

## Derivation

**Waiting times are exponential.** Let $S(t) = P(\text{no event in } [0, t])$. No event in $[0, t + h]$ means
none in $[0, t]$ and none in $(t, t+h]$, and by independence

$$S(t+h) = S(t)\,(1 - \mu h + o(h)) \quad\Rightarrow\quad S'(t) = -\mu S(t) \quad\Rightarrow\quad S(t) = e^{-\mu t}.$$

So the first waiting time has density $\mu e^{-\mu t}$, and by the same argument after every event the gaps
$t_i - t_{i-1}$ are i.i.d. $\text{Exp}(\mu)$. Simulation follows by inversion: if $U \sim \text{Uniform}(0,1)$
then $-\log(U)/\mu \sim \text{Exp}(\mu)$ (`simulate.simulate_poisson`).

**Counts are Poisson.** Splitting $[0, t]$ into $m$ pieces of length $t/m$, $N(t)$ is Binomial$(m, \mu t/m)$,
which tends to Poisson$(\mu t)$ as $m \to \infty$: mean and variance both $\mu t$. A dispersion index
$\text{Var}/\text{mean} > 1$ in real counts is the first, crude sign of clustering.

**Likelihood and MLE.** The density of observing exactly the events $t_1, \dots, t_n$ on $[0, T)$ is the product
of the gap densities times the probability of no event after $t_n$:

$$L(\mu) = \prod_{i=1}^{n} \mu e^{-\mu (t_i - t_{i-1})} \cdot e^{-\mu (T - t_n)} = \mu^n e^{-\mu T},
\qquad \ell(\mu) = n \log \mu - \mu T.$$

Setting $\ell'(\mu) = n/\mu - T = 0$ gives $\hat\mu = n / T$, and $-\ell''(\hat\mu) = n/\hat\mu^2$ gives the
standard error $\sqrt{\hat\mu / T} = \sqrt{n}/T$.

**Inhomogeneous Poisson.** Let the rate depend on time deterministically, $\mu(t)$ (the U-shaped intraday
activity of a stock, the earnings season). The same argument with $S'(t) = -\mu(t) S(t)$ gives
$S(t) = \exp(-\int_0^t \mu)$ and

$$\ell = \sum_i \log \mu(t_i) - \int_0^T \mu(s)\,ds.$$

For a piecewise-constant rate $\mu(t) = \mu_k$ on bin $k$ of total length $|B_k|$ with $n_k$ events,
$\ell = \sum_k (n_k \log \mu_k - \mu_k |B_k|)$ separates and $\hat\mu_k = n_k / |B_k|$
(`univariate.fit_poisson` with a `PiecewiseBaseline`; bins can repeat with a period, e.g. every trading day).

**Simulation by thinning (Lewis and Shedler, 1979).** If $\mu(t) \le \bar\mu$, simulate a homogeneous process at
rate $\bar\mu$ and keep each proposal $s$ with probability $\mu(s)/\bar\mu$. The kept points form a Poisson
process with rate $\bar\mu \cdot \mu(s)/\bar\mu = \mu(s)$, because independent thinning of a Poisson process is
again Poisson. Figure 2 shows the accepted and rejected proposals.

![Poisson process](../figures/01_poisson.png)
![Thinning](../figures/02_thinning.png)

## Implementation and checks

* `simulate_poisson`, `simulate_inhomogeneous` (returns the full proposal trace for plotting).
* `fit_poisson`: closed-form MLE with standard errors.
* Reference library: `tests/test_models.py::test_poisson_closed_form_and_glm` fits the same piecewise rates
  with a Poisson GLM in `statsmodels` on fine bins with an exposure offset; the rates agree to 1e-6.

## Assumptions and limitations

* Independence of events is exactly what is in doubt for market data; the Poisson model is the benchmark.
* A piecewise-constant baseline is a step approximation: activity that varies *within* a bin is left over and,
  as chapter 3 shows, can be mistaken for self-excitation.
* Thinning needs a true upper bound $\bar\mu$; `simulate_inhomogeneous` raises an error if the rate exceeds it.
