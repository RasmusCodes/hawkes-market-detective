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

## Checks

* `test_multivariate_recovery_and_lr`: recovers a planted 3-node network within 4 standard errors, the LR test
  finds the real link ($p < 10^{-6}$) and not the absent one, and $m = (I - G)^{-1}\mu$ matches simulated rates.
* `tests/test_reference_tick.py::test_multivariate_exp_loglik_and_fit`: log-likelihoods equal `tick`'s to
  $10^{-7}$ relative; the fitted $G$ matches `tick`'s optimum to $5\times10^{-4}$.
