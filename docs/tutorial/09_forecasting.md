# 9. Forecasting, next-event probabilities and alerts

## Expected future intensity (exponential kernel)

Let $m(s) = E[\lambda(t+s)\mid\mathcal{H}_t]$. Between now and $t+s$ the excitation decays at rate $\beta$, and
each future event (arriving at expected rate $m$) adds $\alpha\beta$:

$$m'(s) = -\beta\,(m(s) - \mu) + \alpha\beta\, m(s) \;\Rightarrow\; m(s) = m_\infty + (\lambda(t) - m_\infty)\,e^{-\beta(1-\alpha)s}, \quad m_\infty = \frac{\mu}{1-\alpha}.$$

Integrating over $(0, h]$ gives the expected number of events (`forecast.expected_count_exp`):

$$E[N(t, t+h)] = m_\infty h + (\lambda(t) - m_\infty)\,\frac{1 - e^{-\beta(1-\alpha)h}}{\beta(1-\alpha)}.$$

**Why $\beta(1-\alpha)$ and not $\beta$.** The excitation present now decays at rate $\beta$, but while it decays it
keeps triggering new events, each adding excitation of its own. Expected intensity therefore relaxes more slowly,
at $\beta(1-\alpha)$: with $\alpha = 0.6$, two and a half times more slowly than the excitation itself. Figure 15
(left and middle) starts from $\lambda = 4$ after a burst ($\mu = 0.5$, $\alpha = 0.6$, $\beta = 2$) and compares the
closed forms with 3,000 simulated continuations. The grey curve, the excitation alone, would put the intensity back at
$\mu$ within about 2 time units; the true expected intensity is still well above $m_\infty = 1.25$ at that point,
and the expected count over 6 time units is 10.9 instead of the 7.5 the stationary rate implies.

**Several time scales.** For a sum of exponentials, track each component's excitation $x_k$: with
$A = -\operatorname{diag}(\beta) + (\alpha\circ\beta)\mathbf{1}^\top$ and $b = (\alpha\circ\beta)\mu$, $m' = Am + b$, so
$m(s) = m^* + e^{As}(m(0) - m^*)$ with $m^* = -A^{-1}b$ and

$$E[N(t, t+h)] = \mu h + \mathbf{1}^\top\big[m^* h + A^{-1}(e^{Ah} - I)(m(0) - m^*)\big]$$

(`expected_count_sumexp`, checked against Monte Carlo). The multivariate case with one shared decay is the same ODE
with $G$ in place of $\alpha$: $m(s) = m_\infty + e^{-\beta(I - G)s}(\lambda(t) - m_\infty)$.

**Why this matters in practice.** Fitted to trades, a single exponential kernel has a mean lag of about 0.3 ms
(experiment HMD-Q1-ITCH-TRADES). Its forecast of the next 60 seconds is then essentially constant: the excitation
is gone long before the horizon. A multi-scale kernel (1 ms to 30 s) recovers most of the signal, but a plain
exponentially weighted average of recent counts still forecasts minute-scale activity slightly better
(HMD-Q3-ITCH).

## Which event comes next?

For a two-type model (mid-price up, down) the tempting predictor is the intensity ratio $\lambda_\uparrow/(\lambda_\uparrow + \lambda_\downarrow)$
just after an event. It is the probability that the next event is "up" only if nothing changes before that event
occurs. With millisecond kernels and sub-second waiting times that is false. The correct probability integrates
over the waiting time: with $\lambda_d(s) = \mu_d + E_d e^{-\beta_d s}$ after the last event,

$$P(\text{next is } d) = \int_0^\infty \lambda_d(s)\,\exp\Big(-\sum_e\Big[\mu_e s + E_e\frac{1 - e^{-\beta_e s}}{\beta_e}\Big]\Big)ds,$$

computed with the trapezoidal rule on a log-spaced grid (`forecast.next_mark_probability_exp`, checked against
simulation). The research used this exact probability; the instantaneous ratio is reported alongside it.

Figure 15 (right) shows how far apart the two can be. Take baselines of one event per second for each type and
1 ms kernels, and let an up move leave excitation $E_\uparrow = c\beta$ on the up side, that is, $c$ expected further up
events still to be triggered. Just after the move the intensity ratio is $(1 + c\beta)/(2 + c\beta)$, above 0.99
for any $c$ above 0.1. The exact probability is close to $1 - e^{-c}/2$: with probability $e^{-c}$ the excitation
dies out without triggering anything, and the next move is then a fair coin. At $c = 0.5$ the ratio says 0.998
and the truth is 0.70. Twenty thousand simulated waiting times per point agree with the integral.

![Forecasting](../figures/15_forecast.png)

## Alert rules

An alert fires when $\lambda(t)$ exceeds a multiple of its training mean (intraday) or when the model's probability
of an event tomorrow exceeds its training 90th percentile (daily). Every input is computed from events strictly
before $t$, so the rule can run in real time. Evaluation: precision, recall, lift over the base rate, and a
comparison with a volatility-based alert set to the same alert rate on the training window (`metrics.py`, AUC
from mid-ranks, matching scikit-learn).
