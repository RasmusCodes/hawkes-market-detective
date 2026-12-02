# 7. Daily data, ties and the discrete-time Hawkes model

## The problem

Daily large moves, filings by date, bankruptcies by filing date: many financial event series only have a day
stamp. Two stocks that both crash on the same day have *simultaneous* events. A continuous-time Hawkes model
needs an ordering; give it one (jitter, or the order in the file) and it will happily attribute the
co-movement to excitation in whichever direction the ordering suggests.

## The model

Let $N_d[t]$ be the number of type-$d$ events on day $t$. Let only *earlier* days excite day $t$:

$$\lambda_d[t] = \mu_d[t] + \gamma_d^\top z_d[t] + \sum_e \alpha_{de} F_e[t], \qquad F_e[t] = \sum_{k\ge1} g(k) N_e[t-k]. \tag{9.1}$$

* $g(k) = (1 - a)a^{k-1}$ with $a = e^{-\beta}$ is a geometric (discretised exponential) kernel. It sums to one,
  so $\alpha_{de}$ is still a branching ratio and $1/(1 - a)$ is the mean lag in days.
* $F$ obeys the recursion $F[t] = aF[t-1] + (1 - a)N[t-1]$: a first-order linear filter, computed with
  `scipy.signal.lfilter`.
* $z_d[t] \ge 0$ are optional exogenous inputs known for day $t$ (e.g. "an earnings release falls in this
  session") with coefficients $\gamma_d \ge 0$.
* Given the past, $N_d[t] \sim \text{Poisson}(\lambda_d[t])$. This is a Poisson autoregression (INGARCH);
  Kirchner (2016) shows that as bins shrink it converges to the continuous Hawkes process.

The log-likelihood $\sum_t \big(N_d[t]\log\lambda_d[t] - \lambda_d[t] - \log N_d[t]!\big)$ is again of the form
(4.2) with weights $w = N_d[t]$ on days with events and exposure $c = \sum_t x_t$, so the same concave solver
applies, with a 1-D profile over $\beta_d$ (`discrete.fit_discrete`).

**Practicalities built in:** `valid` masks days when a stock is not yet listed (a stock that lists in 2009 has
no events in 2005; scoring those days as "no event" would bias its baseline down); `periods` gives a
piecewise-constant baseline per calendar year (out of sample, the last training year's level is carried
forward, which uses no future information); the reported log-likelihood includes $-\log N!$ so Poisson and Hawkes
models compare correctly.

## Measuring what the model leaves out: same-day co-occurrence

Same-day dependence is reported separately:

$$\text{ratio}_{de} = \frac{\#\{t: N_d[t] > 0, N_e[t] > 0\}}{\sum_t p_d[t]\,p_e[t]}, \qquad p = 1 - e^{-\lambda[t]},$$

observed joint event days over the number expected if, given the past, the two series were independent. A ratio
of 1 means no contemporaneous dependence; daily semiconductor large moves show a median of about 7 (experiment
HMD-Q4-DAILY), while lagged excitation is close to zero. That is the quantitative content of "correlated, not
directional".

## Checks

* `test_discrete_model_recovery`: recovers a planted 2-node network and its decay from 60,000 simulated days, and
  beats the Poisson benchmark by more than 100 log-likelihood units.
* `test_ewma_starts_at_listing_and_has_no_lookahead`: the event definition used on real data never uses future
  returns, and only starts after a stock's own 60-day volatility history exists.
