# 6. Mutually exciting processes and contagion networks

## Intuition

With several event types (assets, sectors, up and down moves) events of one type can raise the intensity of
another: an NVDA trade burst followed by SMH trades, a bankruptcy in one sector followed by others. The
multivariate Hawkes process (Hawkes 1971) is

$$\lambda_d(t) = \mu_d(t) + \sum_{e=1}^{D}\sum_{t^e_j < t} \alpha_{de} f_d(t - t^e_j). \tag{6.1}$$

$\alpha_{de}$ is the expected number of type-$d$ events directly triggered by one type-$e$ event. Following
`tick`, the **branching matrix** $G = [\alpha_{de}]$ has the target in the row and the source in the column.

## Stationarity and mean rates

Each generation multiplies expected counts by $G$: an immigrant of type $e$ has on average $G\mathbf{e}_e$
children of each type, $G^2\mathbf{e}_e$ grandchildren, and so on. The total expected cluster is
$(I + G + G^2 + \dots)\mathbf{e}_e = (I - G)^{-1}\mathbf{e}_e$, which is finite iff the **spectral radius**
$\rho(G) < 1$. The stationary mean rates solve $m = \mu + Gm$:

$$m = (I - G)^{-1}\mu. \tag{6.3}$$

## Estimation: the likelihood separates by target

The log-likelihood is a sum over targets, $\ell = \sum_d \ell_d$, and $\ell_d$ depends only on row $d$:
$(\mu_d, \alpha_{d1}, \dots, \alpha_{dD})$ and the target's kernel shape. Letting the decay differ by target keeps
the $D$ problems independent: each is the concave problem of chapter 4 with features
$x = [\text{baseline}, \beta_d S^1_{\beta_d}(t), \dots, \beta_d S^D_{\beta_d}(t)]$ plus a 1-D profile search over
$\beta_d$ (`multivariate.fit_multivariate`, `decay="per_target"`). A 16-node intraday network with about
140,000 events fits in minutes on a laptop. One shared decay (`decay="shared"`) couples the targets only through
a 1-D search over the summed profile.

## A worked example, step by step

Figure 12 plants a 3-node network (rows are targets, columns sources):

$$G = \begin{pmatrix} 0.3 & 0 & 0.1 \\ 0.4 & 0.2 & 0 \\ 0 & 0.3 & 0.25 \end{pmatrix}, \qquad \mu = (0.15, 0.10, 0.12), \qquad \beta = 1.2,$$

and simulates 6,000 time units by branching (`scripts/make_figures.py`, `fig_multivariate`).

1. **One target's intensity, source by source** (top left). Target B's intensity is its baseline plus one term
   per source, $\lambda_B(t) = \mu_B + \sum_e \alpha_{Be}\,\beta\,S^e_\beta(t)$ with
   $S^e_\beta(t) = \sum_{t^e_j < t} e^{-\beta(t - t^e_j)}$. Every A event lifts B by $\alpha_{BA}\beta = 0.48$,
   every B event by $0.24$, and C events not at all. These columns $\beta S^e_\beta(t_i)$, evaluated at B's own
   events, are exactly the design matrix of target B's concave problem.
2. **Each target's decay** (top right). The profile log-likelihood $\ell_p(\beta_d) = \max_{\mu_d, \alpha_{d\cdot}}\ell_d$
   is computed on a grid and refined around its peak, separately for each target. The three estimates are 1.22,
   1.28 and 1.26 (true 1.2); a decay half or twice as large costs 24 to 37 log-likelihood units.
3. **The branching matrix** (bottom left). Every true link is recovered within two standard errors, and the three
   absent links are estimated at exactly 0, on the boundary. A boundary estimate has no standard error, which is
   why the LR test below uses the chi-bar-square mixture. The spectral radius is 0.48 (true 0.48).
4. **Who triggered each event** (bottom right). The E-step of chapter 4 carries over unchanged. Event $i$ of type
   $d$ was an immigrant with probability $\mu_d/\lambda_d(t_i)$, and was triggered by some type-$e$ event with
   probability $\alpha_{de}\beta_d S^e_{\beta_d}(t_i)/\lambda_d(t_i)$. Averaged over each target's events, these
   shares match the true parents the simulation recorded: for B, 41% immigrants, 40% triggered by A and 19% by B
   itself in truth, against 43%, 39% and 18% estimated.

![Multivariate worked example](../figures/12_multivariate.png)

## Is a link real? Granger causality for point processes

$\alpha_{de} > 0$ means past type-$e$ events raise type-$d$'s intensity beyond what $d$'s own past and baseline
explain: Granger causality for point processes (Eichler, Dahlhaus and Dueck 2017). It is not structural
causation. `causality.py` provides three checks:

1. **Likelihood-ratio test** of $\alpha_{de} = 0$: refit target $d$ with that entry fixed at 0 (decay fixed at
   its full-model value so it stays identified). The null sits on the boundary, so
   $LR \sim \tfrac12\chi^2_0 + \tfrac12\chi^2_1$ and $p = \tfrac12 P(\chi^2_1 > LR)$ (Self and Liang 1987).
   Holm correction across the pairs tested.
2. **Asymmetry:** Wald test of $\alpha_{de} = \alpha_{ed}$ with the two targets' independent standard errors.
   Directional influence should be asymmetric.
3. **Placebo shifts:** shift the source's events circularly by a random offset and refit. The shift keeps the
   source's own clustering but destroys its timing relative to the target, so an $\alpha_{de}$ that survives
   reflects shared slow variation (both busy at the open) or estimation bias, not lead-lag. The observed value
   must exceed the placebo distribution's 95% quantile.

A link is called *directional* only if all three agree.

## Common shocks: the main trap

Two series hit by the same news at the same moment are correlated without either causing the other. With
precise timestamps (ITCH nanoseconds) the excitation of the faster one by the slower one is still measurable,
but with coarse clocks (daily data) simultaneous events cannot be ordered at all. Chapter 7 handles that case;
experiment HMD-S3 shows the size of the trap: two series linked *only* by same-day common shocks look strongly
cross-exciting (alpha about 0.2 in both directions) in a continuous-time model with jittered timestamps, while
the discrete-time model correctly finds no lagged excitation and a co-occurrence ratio of 9.

## Numerical stability

Three things go wrong in practice, and Figure 13 shows two of them.

**Spectral radius near one** (left). Total activity is the baseline amplified by $(I - G)^{-1}$; along a ray
$G = r\,G_0/\rho(G_0)$ the amplification tracks $1/(1 - \rho)$, and so does the condition number of $I - G$. At
$\rho = 0.95$ a 1% error in $G$ moves the implied mean rates by about 20%, and simulated paths need a burn-in of
many relaxation times $1/(\beta(1-\rho))$ before they reach stationarity. Estimates close to one deserve suspicion
rather than celebration: a misspecified baseline (chapter 4) pushes the branching ratio toward one by itself.

**Sources that fire together** (right). Here target B is excited by source A only ($\alpha = 0.5$), and a second
source A' repeats a share $q$ of A's events 2 ms later (topped up with its own events to the same rate). For
target B, the design columns $\beta S^{A}(t_i)$ and $\beta S^{A'}(t_i)$ become nearly equal as $q \to 1$. The
likelihood then cannot tell the two sources apart. The observed information
$\mathcal I = X^\top \operatorname{diag}(\lambda^{-2}) X$ becomes ill-conditioned: its condition number rises from 25
to about 400. The standard errors widen, and part of A's excitation is assigned to A' (at $q = 0.97$: 0.36 from A,
0.12 from A', each with a standard error of 0.09, three times the usual). Up to $q = 0.9$ the estimates stay right, because the 10% of A events
without a copy are enough to identify the source. This is the multivariate form of "directional or merely
correlated": with simultaneous or near-simultaneous sources, the fit splits the credit, and only the standard
errors show how little the data say. The intraday network keeps SMH, SOXX, QQQ and SPY as separate nodes and
reports standard errors for every link for this reason.

**Boundaries and identification.** An absent link is estimated at exactly 0 (the projected Newton step stops on
the bound), where no standard error exists: `se_theta` is NaN there, the marker of a boundary estimate. When every
excitation into a target is 0, its decay $\beta_d$ is not identified at all: the likelihood is flat in $\beta_d$,
and the decay the fit returns means nothing. Tests on such links use the boundary mixture instead of a $\chi^2$,
with the decay held at its full-model value.

![Numerical hazards](../figures/13_multivariate_numerics.png)

## Checks

* `test_multivariate_recovery_and_lr`: recovers a planted 3-node network within 4 standard errors, the LR test
  finds the real link ($p < 10^{-6}$) and not the absent one, and $m = (I - G)^{-1}\mu$ matches simulated rates.
* `tests/test_reference_tick.py::test_multivariate_exp_loglik_and_fit`: log-likelihoods equal `tick`'s to
  $10^{-7}$ relative; the fitted $G$ matches `tick`'s optimum to $5\times10^{-4}$.
* Figures 12 and 13 are reproducible from their seeds (`python scripts/make_figures.py fig_multivariate
  fig_multivariate_numerics`); every number quoted above comes from them.
