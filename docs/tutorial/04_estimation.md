# 4. Maximum likelihood estimation

Three independent routes are implemented and must agree (`test_exp_hawkes_three_estimators_agree`, and against
`tick` in `tests/test_reference_tick.py`).

## 4.1 The key observation: linear intensities give concave likelihoods

For fixed kernel *shape* (the decay $\beta$, the power-law $(c, \theta)$, histogram bins), every model here has
an intensity that is linear in non-negative parameters:

$$\lambda(t) = \sum_k \vartheta_k x_k(t), \qquad \vartheta_k \ge 0, \; x_k(t) \ge 0. \tag{4.1}$$

Examples: Poisson ($x = 1$), piecewise baseline ($x$ = bin indicators), exponential Hawkes
($x = [1, \beta S_\beta(t)]$, $\vartheta = [\mu, \alpha]$), a multivariate row ($x = [1, \beta S^1, \dots, \beta S^D]$),
histogram kernels, exogenous news kernels. Plugging (4.1) into (2.6):

$$\ell(\vartheta) = \sum_i w_i \log(x_i^\top \vartheta) - c^\top \vartheta, \qquad c_k = \int_{T_0}^{T_1} x_k(s)\,ds. \tag{4.2}$$

$\log$ of an affine function is concave and $c^\top\vartheta$ is linear, so $\ell$ is **concave**: no spurious
local maxima on the orthant $\vartheta \ge 0$. In matrix form the Hessian is
$H = -X^\top \operatorname{diag}(w/\lambda^2) X \preceq 0$. This one solver (`linear.maximize`) then handles
every model family; only the shape parameters need a non-convex search.

**Gradient.** $\partial\ell/\partial\vartheta_k = \sum_i w_i x_{ik}/\lambda_i - c_k$. At the optimum
(Karush-Kuhn-Tucker): the gradient is 0 for free parameters and $\le 0$ for parameters at 0.

### Projected Newton (active set)
1. Compute $g$ and $H$. Parameters at 0 with $g_k \le 0$ are *active* (they want to go negative) and are fixed.
2. Newton step on the free set: $d = (-H_{FF})^{-1} g_F$ (an ascent direction because $-H$ is positive definite).
3. Backtrack: $\vartheta \leftarrow \max(\vartheta + s d, 0)$ with $s = 1, 1/2, \dots$ until the Armijo condition
   holds and every $\lambda_i > 0$.

### EM / multiplicative updates (the branching interpretation as an algorithm)
Treat "which component produced event $i$" as missing data. The E-step attributes event $i$ to component $k$
with probability $\vartheta_k x_{ik}/\lambda_i$ (for Hawkes: immigrant vs. child of a particular parent). The
M-step for component $k$ maximises $N_k \log\vartheta_k - c_k\vartheta_k$ with $N_k$ the expected count:

$$\vartheta_k \leftarrow \vartheta_k \cdot \frac{\sum_i w_i x_{ik}/\lambda_i}{c_k}. \tag{4.3}$$

Each step increases $\ell$ and preserves positivity automatically (`test_linear_solver_kkt_and_em_monotone`),
but convergence is linear and slow near the boundary; the solver uses ten EM steps to warm-start Newton.

**L1 penalties are free.** With $\vartheta \ge 0$, $\lambda_{\text{pen}}\sum_k|\vartheta_k| = \lambda_{\text{pen}}\sum_k \vartheta_k$
is linear and simply adds to the exposure $c$: sparse network estimation needs no new algorithm.

## 4.2 Profile likelihood for the decay

$$\ell_p(\beta) = \max_{\mu, \alpha \ge 0} \ell(\mu, \alpha, \beta).$$

Each evaluation is the concave problem above. `fit_hawkes` evaluates $\ell_p$ on a log-spaced grid (stored for
plotting; Figure 6, left), then refines with bounded Brent search between the neighbours of the best grid
point. The grid guards against a multimodal profile. For the power law the search is 2-D; $c$ and $\theta$ trade
off along a ridge (a larger onset with a steeper tail gives a similar typical delay), so the search runs over
the median delay $m = c(2^{1/\theta} - 1)$ and $\theta$, which are nearly orthogonal, with L-BFGS-B from the three
best grid points. (An early version searched $(c, \theta)$ with Nelder-Mead and stopped on the ridge at a
likelihood 5 nats below the truth; the reparameterisation fixed it.)

![Estimation](../figures/06_estimation.png)

## 4.3 Direct joint maximisation (the textbook gradient)

Differentiate $\ell(\mu, \alpha, \beta) = \sum_i \log(\mu + \alpha\beta A_i) - \mu T - \alpha\sum_j(1 - e^{-\beta(T - t_j)})$.
With $U_i = -\partial A_i/\partial\beta = \sum_{j<i}(t_i - t_j)e^{-\beta(t_i - t_j)}$ (its own $O(n)$
recursion, `decay.lagged_decay_sums`):

$$\frac{\partial\ell}{\partial\mu} = \sum_i \frac{1}{\lambda_i} - T,\quad
\frac{\partial\ell}{\partial\alpha} = \sum_i \frac{\beta A_i}{\lambda_i} - \sum_j \big(1 - e^{-\beta(T - t_j)}\big),$$
$$\frac{\partial\ell}{\partial\beta} = \sum_i \frac{\alpha (A_i - \beta U_i)}{\lambda_i} - \alpha\sum_j (T - t_j) e^{-\beta(T - t_j)}. \tag{4.7}$$

`fit_exp_direct` optimises over $\log$ parameters (positivity without bounds; chain rule
$\partial/\partial\log p = p\,\partial/\partial p$) with L-BFGS-B. `test_loglik_identities_and_gradient` checks
(4.7) against central finite differences.

## 4.4 EM for the exponential kernel (Veen and Schoenberg 2008)

Latent variables: the parent of each event. E-step probabilities $p_{ii} = \mu/\lambda_i$,
$p_{ij} = \alpha\beta e^{-\beta(t_i - t_j)}/\lambda_i$. Only three sums are needed, and they reduce to decay sums:
$\sum_i p_{ii}$, $N_{\text{off}} = \sum_{ij} p_{ij} = \sum_i \alpha\beta A_i/\lambda_i$ and
$L = \sum_{ij} p_{ij}(t_i - t_j) = \sum_i \alpha\beta U_i/\lambda_i$, so each iteration is $O(n)$. The M-step
maximises the expected complete-data log-likelihood

$$Q = N_{\text{imm}}\log\mu - \mu T + N_{\text{off}}(\log\alpha + \log\beta) - \beta L - \alpha\sum_j\big(1 - e^{-\beta(T - t_j)}\big):$$

$\mu = N_{\text{imm}}/T$, $\alpha = N_{\text{off}}/S_0(\beta)$ and $\beta$ solves
$N_{\text{off}}/\beta - L - N_{\text{off}} S_1(\beta)/S_0(\beta) = 0$ (with $S_0 = \sum_j(1 - e^{-\beta(T-t_j)})$,
$S_1 = \sum_j (T - t_j)e^{-\beta(T - t_j)}$; the edge correction matters when $T$ is short). Figure 7 shows the
E-step matrix next to the true parents of a simulated path.

![EM responsibilities](../figures/07_em_responsibilities.png)

## 4.5 Standard errors

* Linear parameters: inverse observed information $(-H)^{-1}$ from the solver, for parameters not on a bound.
* Shape parameters: the curvature of the *profile* likelihood. For $\ell_p(\psi) = \max_\vartheta \ell(\vartheta, \psi)$,
  $-\ell_p''(\hat\psi)$ equals the inverse of the $(\psi, \psi)$ block of the inverse full information, so it
  gives the correct marginal standard error; computed on $\log\psi$ and mapped back by the delta method.
* Coverage check (experiment HMD-S1, 100 simulated paths of ~2,500 events): nominal 95% intervals covered the
  truth 96% (alpha), 98% (beta) and 93% (mu) of the time.

## Assumptions and limitations

* Parameters on the boundary ($\alpha = 0$) have no standard error and break chi-square asymptotics (chapter 8).
* The MLE can exceed $\alpha = 1$ in finite samples; `alpha_max` imposes stationarity when needed.
* Profile search ranges are data-driven (decays from 2/window length to 1000/median gap); fits that end on a
  range boundary are flagged in `info["at_shape_bound"]`.
