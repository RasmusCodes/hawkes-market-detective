# 8. Goodness of fit and model comparison

## Time-rescaling theorem

If $\Lambda$ is the true compensator, $\tau_i = \Lambda(t_i)$ is a unit-rate Poisson process (Papangelou 1972;
Brown et al. 2002). Sketch: on the rescaled clock, the intensity of $\tau$ is
$\lambda(t)\,dt / d\Lambda(t) = 1$. Hence the residual gaps

$$\xi_i = \Lambda(t_i) - \Lambda(t_{i-1})$$

must be i.i.d. $\text{Exp}(1)$ and $u_i = 1 - e^{-\xi_i}$ i.i.d. Uniform(0, 1). A Poisson model fitted to clustered
data leaves too many tiny gaps (inside bursts) and too many long ones (between bursts); a good Hawkes model
removes both. Serial dependence in $\xi$ shows clustering the model did not capture.

![Residual diagnostics](../figures/09_residuals.png)

## Tests implemented from scratch

**Kolmogorov-Smirnov.** $D_n = \sup_x |F_n(x) - F(x)|$, evaluated at the order statistics as
$\max_i \max(i/n - u_{(i)},\, u_{(i)} - (i-1)/n)$. p-value from the Kolmogorov distribution
$P(\sqrt n D_n > x) \to 2\sum_{k\ge1}(-1)^{k-1}e^{-2k^2x^2}$ with Stephens' small-sample factor
$\sqrt n + 0.12 + 0.11/\sqrt n$. Matches `scipy.stats.kstest` to $10^{-12}$ in $D$.

**Ljung-Box.** $Q = n(n+2)\sum_{k=1}^h \hat r_k^2/(n - k) \sim \chi^2_h$ under independence. Matches
`statsmodels.acorr_ljungbox`.

**Caveat.** These p-values assume known parameters. With estimated parameters they are approximate, and with
$10^5$ events any small misspecification is "significant". The research therefore compares models by KS
*statistics* computed out of sample and by out-of-sample likelihood, not by in-sample p-values.

## Out-of-sample likelihood comparisons (the main test in this repository)

Fit on a training window, then evaluate $\ell$ on a later window conditional on the full history. Split the
test window into blocks (5 minutes intraday, months for daily data, quarters for EDGAR), compute each model's
block contributions, and test the mean difference $\bar d$ with a Newey-West long-run variance (Bartlett weights,
$L = \lfloor 4(n/100)^{2/9}\rfloor$ lags):

$$t = \frac{\bar d}{\sqrt{\hat\sigma^2_{LR}/n}}, \qquad \hat\sigma^2_{LR} = \hat\gamma_0 + 2\sum_{k=1}^{L}\Big(1 - \frac{k}{L+1}\Big)\hat\gamma_k.$$

This is a Diebold-Mariano test on log scores; no asymptotic distribution of the likelihood-ratio statistic is
needed, which matters because Hawkes vs. Poisson is a non-standard testing problem: under the null $\alpha = 0$ the
decay $\beta$ is not identified (Davies 1987), so twice the log-likelihood ratio is not $\chi^2$. Matches
`statsmodels` OLS with HAC standard errors exactly (`test_newey_west_matches_statsmodels`).

When two models coincide (an excitation estimate on its zero bound), their block differences are numerical noise
around zero, and $t$ is a ratio of two tiny numbers that can come out at $-5$ just as easily as at $0$. Testing the
size of the differences is not enough: the optimiser stops a few digits away from the closed-form Poisson baseline,
which leaves differences of $10^{-10}$ to $10^{-8}$ nats per block. So the decision rests on the fitted
excitation itself: when $\hat\alpha = 0$ the Hawkes model *is* the Poisson model, both are scored identically, and the
comparison reports a gain of 0 and $t = 0$ (`research.daily_studies._oos`; the test's own guard catches exact
ties below $10^{-9}$).

## Information criteria and boundary tests

AIC $= 2k - 2\ell$, BIC $= k\log n - 2\ell$ are reported for in-sample comparisons. For nested tests with one
parameter on the boundary, $p = \tfrac12 P(\chi^2_1 > LR)$ (`inference.lr_test_boundary`, the chi-bar-square
mixture for several boundary parameters). Holm's step-down correction (`inference.holm`) controls the
family-wise error rate across symbols or pairs and matches `statsmodels.multipletests`.
