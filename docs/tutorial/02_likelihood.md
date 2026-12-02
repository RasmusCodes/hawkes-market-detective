# 2. Conditional intensity, compensator and likelihood

## Intuition

Once events can influence each other, the rate is no longer a fixed function of time: it depends on what has
happened so far. The **conditional intensity** is the instantaneous event rate given the history,

$$\lambda(t) = \lim_{h \downarrow 0} \frac{P\big(N(t+h) - N(t) = 1 \mid \mathcal{H}_t\big)}{h}.$$

Everything in this repository is a model for $\lambda(t)$. A Poisson process is the special case where
$\lambda$ ignores the history.

## The compensator

$\Lambda(t) = \int_0^t \lambda(s)\,ds$ is the expected number of events up to $t$ given the path so far. The
difference $N(t) - \Lambda(t)$ is a martingale: on average, the intensity predicts exactly as many events as occur.

## The likelihood, derived

Condition on the history up to $t_{i-1}$. Between events the intensity is a known function of time (it only
changes at events), so the waiting time to the next event behaves like a first event of an inhomogeneous
Poisson process with rate $\lambda(s)$ (chapter 1):

$$P(\text{next event in } [t, t + dt) \mid \mathcal{H}_{t_{i-1}}) = \lambda(t) \exp\Big(-\int_{t_{i-1}}^{t} \lambda(s)\,ds\Big) dt.$$

Multiplying these conditional densities over the $n$ events and the survival term after the last one,

$$L = \prod_{i=1}^{n} \lambda(t_i) \cdot \exp\Big(-\int_0^T \lambda(s)\,ds\Big),\qquad
\ell = \sum_{i=1}^n \log \lambda(t_i) - \Lambda(T). \tag{2.6}$$

Two terms pull in opposite directions: $\sum \log \lambda(t_i)$ rewards a high intensity where events happened,
$\Lambda(T)$ penalises intensity spent where nothing happened.

**Windows and history.** Out-of-sample evaluation needs the likelihood on $[T_0, T_1)$ given all events before
$T_0$: the same formula with the sum over events in the window and the integral over the window. Events before
$T_0$ enter only through $\lambda$. `HawkesModel.loglik(events, T1, T0)` implements exactly this;
`HawkesModel.loglik_blocks` splits it into contributions per block, which is what the Diebold-Mariano-style
tests of chapter 8 use.

## Time-rescaling (preview of chapter 8)

If the model is right, transforming time by $\Lambda$ turns the events into a unit-rate Poisson process:
$\tau_i = \Lambda(t_i)$ has i.i.d. $\text{Exp}(1)$ gaps. This is the basis of every goodness-of-fit check.

## Numerical notes

* Evaluate $\lambda$ at an event as a *left limit*: an event never excites itself. Implementations sum over
  $t_j < t_i$ strictly; with coarse clocks, events with identical timestamps do not excite each other either.
* $\Lambda$ must be computed exactly (closed forms in chapter 3), not by numerical quadrature, both for speed and
  because quadrature misses the jumps. `tests/test_models.py::test_compensator_matches_quadrature` checks the
  closed forms against adaptive quadrature placed at every jump.
