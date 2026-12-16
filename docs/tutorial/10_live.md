# 10. Live estimation: streaming intensities, prequential scores and exact sampling

## Intuition

Chapters 2-9 work on a finished sample: all event times are known, the likelihood is maximised once, and the test
window comes after the training window. A live feed is different. Events arrive one at a time, the model has to
say *now* how intense the process is, its parameters are re-estimated while data keep arriving, and every score
must use only what was known before the scored events happened. Three pieces of mathematics make that possible:

1. for exponential-type kernels the whole history compresses into $K$ numbers, updated in $O(K)$ per event;
2. the log-likelihood is a sum over time, so it can be scored block by block with parameters fixed in advance
   (a *prequential*, or predictive-sequential, score: the out-of-sample test of chapter 8 run continuously);
3. the same state gives the exact distribution of the waiting time to the next event, so paths can be simulated
   event by event without thinning.

Code: `src/hawkes_detective/live/`: `online.py` for the mathematics, `engine.py` for scoring blocks and alerts,
`calibrate.py` for the rolling refits. Architecture and operations: [docs/LIVE.md](../LIVE.md).

## 10.1 The state recursion

Take a constant baseline and a kernel that is a sum of $K$ exponentials,

$$\phi(u) = \sum_{k=1}^{K} \vartheta_k \beta_k e^{-\beta_k u}, \qquad \vartheta_k \ge 0,\; \beta_k > 0, \tag{10.1}$$

so $\int_0^\infty \phi = \sum_k \vartheta_k$ is the branching ratio ($K = 1$ is the exponential kernel of chapter 3
with $\vartheta = \alpha$). The intensity just before time $t$ (the left limit: an event at $t$ does not count at
$t$ itself) is

$$\lambda(t^-) = \mu + \sum_{t_j < t} \phi(t - t_j) = \mu + \sum_k \vartheta_k \beta_k S_k(t^-), \qquad S_k(t^-) = \sum_{t_j < t} e^{-\beta_k (t - t_j)}. \tag{10.2}$$

Split the sum at any earlier time $s$ with no events in $(s, t)$. Every term picks up the same factor:

$$S_k(t^-) = \sum_{t_j \le s} e^{-\beta_k (s - t_j)} e^{-\beta_k (t - s)} = S_k(s^+)\, e^{-\beta_k (t - s)}, \tag{10.3}$$

where $S_k(s^+)$ includes events *at* $s$. An event at $s$ adds exactly one: $S_k(s^+) = S_k(s^-) + 1$. So the
$K$ numbers $S_k$ are the entire memory of the process: between events they decay, at an event they jump by one
(Figure 10, top left). This is recursion (3.4) run forward in time, and its cost per event does not grow with the
length of the history.

**Ties.** Several events with the same timestamp must not excite one another (chapter 3). The state therefore
keeps $S_k(\tau^-)$ and, separately, the number $n_\tau$ of events exactly at its clock $\tau$; the jump is added
only when time moves on. With that convention the online numbers equal the batch code's to machine precision, ties
included (`test_online_state_equals_batch_intensity_compensator_and_loglik`, relative tolerance $10^{-11}$;
Figure 10, top right: largest relative difference $9 \times 10^{-13}$).

**Late events.** A feed can deliver an event stamped $t_\ell$ before the state's clock $\tau$. Its effect on every
later time is known exactly: $e^{-\beta_k(\tau - t_\ell)}$ is added to $S_k(\tau^-)$, and the excitation it produced
over $[t_\ell, \tau]$, $\sum_k \vartheta_k \big(1 - e^{-\beta_k (\tau - t_\ell)}\big)$, is added to the compensator.
Only its own term $\log \lambda(t_\ell^-)$ cannot be scored any more (the state has moved past $t_\ell$), so it is
counted separately and left out of the score (`test_late_event_is_folded_in_exactly`).

## 10.2 The compensator over an event-free stretch

Integrate (10.2) between $s$ and $t$ with no events in between, using (10.3):

$$\Lambda(s, t) = \int_s^t \lambda(u)\,du = \mu (t - s) + \sum_k \vartheta_k \beta_k S_k(s^+) \int_0^{t-s} e^{-\beta_k v} dv
= \mu (t - s) + \sum_k \vartheta_k S_k(s^+)\big(1 - e^{-\beta_k (t - s)}\big). \tag{10.4}$$

Numerically, $1 - e^{-x}$ loses its digits when $x$ is tiny (a 1-microsecond gap with $\beta = 0.1$ gives
$x = 10^{-7}$), so the code computes it as `-expm1(-x)` and the decay $e^{-x}$ separately, never one from the
other.

Two diagnostics come for free. The time-rescaled gap between consecutive events, $\xi_i = \Lambda(t_{i-1}, t_i)$,
is i.i.d. Exp(1) when the model is right (chapter 8), and the running log-likelihood is the next section.

## 10.3 The prequential score

The log-likelihood (2.6) is additive over any partition of time into blocks $B_b = [a_b, a_{b+1})$:

$$\ell = \sum_b \ell_b, \qquad \ell_b = \sum_{t_i \in B_b} \log \lambda(t_i^-) - \Lambda(a_b, a_{b+1}). \tag{10.5}$$

Each $\ell_b$ needs only the state at $a_b$ and the events inside the block. If the parameters used for block $b$
were fixed before $a_b$, then $\ell_b$ is an honest out-of-sample score: nothing in it was fitted to the events it
scores. Comparing with a Poisson model whose rate $r$ was also fixed in advance,

$$d_b = \ell_b^{\text{Hawkes}} - \big(n_b \log r - r\,|B_b|\big), \tag{10.6}$$

gives one number per block. Their sum is the log of the likelihood ratio on all data scored so far, and a
Newey-West t-statistic on the $d_b$ (chapter 8) allows for dependence between neighbouring blocks. Figure 10
(bottom left) shows $d_b$ and its running sum on a simulated path. The engine scores five-minute blocks; a test
runs it over a simulated path and compares every block score with the batch `loglik_blocks`
(`test_engine_blocks_equal_batch_block_loglik`, agreement to $10^{-9}$).

**Rolling refits without look-ahead.** The exponential model is re-estimated every 15 minutes on the trailing hour,
by the concave profile likelihood of chapter 4, with the events of the 10 minutes before the window carried in as
history (they excite the process inside the window but are not scored). The first fit comes 10 minutes after a
stream starts, on the data so far. The Poisson benchmark rate $r$ is the event rate of the same window. A live
refit runs in a worker thread, so the feed never waits for it, and its result is *adopted only at the next block
boundary after it finishes*. Every block is therefore scored with parameters estimated from events that all came
before the block started, however long the refit took. When a feed loses events (a skipped trade id or a
reconnect), the block that contains the gap is left out of the summary and the fit window restarts after the gap,
so no fit spans one.

**The Poisson ridge.** On data that do not cluster, the likelihood can still prefer a small positive $\vartheta$
with a *slow* kernel. When $1/\beta$ is long compared with the gaps between events, the excitation term in (10.2)
averages many past events and is almost constant, about $\vartheta \bar r$ for a mean rate $\bar r$; then $\mu$ and
$\vartheta$ trade off along $\mu + \vartheta \bar r \approx \text{const}$ and are not separately identified. The
fitted decay then sits at the lower end of its search range ($2/W$ for a window of length $W$), and the
likelihood-ratio statistic against Poisson stays small. The replay test feeds Poisson events through the whole
service and requires exactly that: every refit has a likelihood-ratio statistic below 10, and out of sample the
self-exciting model gains less than 2 nats over the Poisson model in total
(`test_replay_source_runs_through_the_engine_to_the_end`). A fitted $\vartheta$ on its own is not evidence of
clustering; the out-of-sample score is.

## 10.4 Exact event-by-event simulation

Just after the clock $\tau$, component $k$ carries excitation $E_k = \vartheta_k \beta_k S_k(\tau^+)$, which decays
as $E_k e^{-\beta_k u}$ until the next event. Until that event the process is the superposition of $K + 1$
independent Poisson processes: the baseline with rate $\mu$ and, for each $k$, one with rate $E_k e^{-\beta_k u}$.
The first arrival of the $k$-th has survival function

$$P(W_k > w) = \exp\Big(-\int_0^w E_k e^{-\beta_k v} dv\Big) = \exp\Big(-\frac{E_k}{\beta_k}\big(1 - e^{-\beta_k w}\big)\Big). \tag{10.7}$$

As $w \to \infty$ this tends to $e^{-E_k/\beta_k} > 0$: with positive probability component $k$ never fires (its
excitation dies out first). Setting (10.7) equal to a uniform draw $U$ and solving for $w$ (Dassios and Zhao 2013):

$$W_k = -\frac{1}{\beta_k} \log\Big(1 + \frac{\beta_k \log U}{E_k}\Big) \quad \text{if } 1 + \frac{\beta_k \log U}{E_k} > 0, \text{ else } W_k = \infty, \tag{10.8}$$

and $W_0 \sim \text{Exp}(\mu)$. The next event comes after $W = \min(W_0, \dots, W_K)$. Because the sources are
independent, the survival functions multiply, and the waiting time has the closed-form distribution

$$P(W \le w) = 1 - \exp\Big(-\mu w - \sum_k \frac{E_k}{\beta_k}\big(1 - e^{-\beta_k w}\big)\Big) = 1 - e^{-\Lambda(\tau, \tau + w)}, \tag{10.9}$$

the compensator (10.4) again. Figure 10 (bottom right) compares 20,000 draws with (10.9). Nothing is rejected, so
unlike Ogata's thinning (chapter 5) each event costs exactly $K + 1$ random numbers. The tests simulate long paths,
check that the time-rescaled gaps pass a KS test under the true parameters, and recover the parameters by maximum
likelihood (`test_exact_simulator_passes_time_rescaling_under_the_true_model`;
`test_next_event_time_without_excitation_is_exponential` covers the baseline-only case).

![Live estimation](../figures/10_live_online.png)

*Figure 10. Top left: the two state variables of a sum-of-two-exponentials kernel. Top right: online intensity at
every event against the batch formula. Bottom left: prequential block gains of the true model over a Poisson rate
estimated on the first 100 seconds, and their running sum. Bottom right: exact waiting-time draws against (10.9).*

## 10.5 Alerts and the time scale of the kernel

The alert rule watches the ratio $r(t) = \lambda(t^-)/\bar\lambda$ of the intensity to the stream's mean event rate
$\bar\lambda$ in the calibration window (events divided by window length, the same rate as the Poisson benchmark),
on a one-second grid. An alert opens when the ratio reaches 3, closes when it falls to 1.5 (hysteresis, so a ratio
hovering near the threshold does not flicker), and a new one cannot open for 60 seconds after a close. How long
does an alert last? After an excitation spike $E$ with a single decay $\beta$, the ratio falls to a level $c$ when
$\mu + E e^{-\beta t} = c\,\bar\lambda$, that is after

$$t_c = \frac{1}{\beta} \log \frac{E}{c\,\bar\lambda - \mu}. \tag{10.10}$$

The logarithm grows slowly, so $t_c$ is a few multiples of the mean lag $1/\beta$. The kernels fitted to the live
crypto trade feeds have mean lags of 4 to 6 ms: even with $E / (c\bar\lambda - \mu) = 100$ the alert is over after
$4.6/\beta \approx 25$ ms, within one tick of the grid. That is what the live session showed (median alert duration
1 s, the shortest possible), and it predicts the second finding: an alert says little about the next five minutes,
because the excitation behind it is gone long before. Whether alerts carry information is an empirical question,
answered by comparing activity after alert onsets with activity after randomly shifted onsets
([docs/LIVE.md](../LIVE.md)).

## Assumptions and limitations

* The $O(K)$ state needs a constant baseline and an exponential or sum-of-exponentials kernel. Power-law kernels can
  be approximated by sums of exponentials (chapter 3) and then streamed the same way.
* The baseline is constant within a fit window; intraday seasonality is absorbed only through the 15-minute refits.
* A single exponential kernel is a poor description of trade arrivals: the time-rescaling KS test rejects it on the
  live feeds (median in-sample p-values per stream from $10^{-28}$ to $3 \times 10^{-6}$). It still beats Poisson by a
  wide margin out of sample. Prequential scoring judges a model by its predictions, not by its goodness of fit.
* Exchange timestamps are the event times. The delivery delay (median 0.43 s on Coinbase and 0.48 s on Kraken in the
  live session) decides only when the state is updated: the wall-clock engine trails real time by the median delay
  plus 2 s, and an event that arrives after the engine's clock has passed its timestamp is folded in as a late event
  and not scored. In the live session Coinbase once delivered about 20 seconds of trades in one burst; 94 BTC-USD and
  17 ETH-USD trades, all in one five-minute block, arrived late in this sense. Late events also cannot raise an
  alert after the fact.
