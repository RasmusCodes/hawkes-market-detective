"""Maximum likelihood for intensities that are *linear* in their non-negative parameters.

Every model in this package can be written, for fixed "shape" parameters (decay rates, power-law exponents,
bin edges), as

    lambda(t) = sum_k theta_k * x_k(t),      theta_k >= 0,  x_k(t) >= 0                  (tutorial eq. 4.1)

* homogeneous Poisson:       x = [1]                                   theta = [mu]
* piecewise-constant Poisson: x = one-hot(bin of t)                    theta = [mu_1, ..., mu_B]
* exponential Hawkes:         x = [1, beta * S_beta(t)]                theta = [mu, alpha]
* multivariate Hawkes, row d: x = [1, beta S^1(t), ..., beta S^D(t)]   theta = [mu_d, alpha_d1, ..., alpha_dD]
* histogram (non-parametric) kernel, sums of exponentials, exogenous news kernels: same form.

The point-process log-likelihood then becomes

    l(theta) = sum_i w_i log(x_i . theta) - c . theta,     c_k = integral_0^T x_k(s) ds    (tutorial eq. 4.2)

(x_i = features at the i-th event, w_i = event weight or count, c = "exposure" of each feature). This is a
concave function of theta (log of an affine function, minus a linear one), so on the non-negative orthant it
has no spurious local maxima. Two solvers are implemented from scratch:

* ``em_updates``: the multiplicative EM / Richardson-Lucy iteration theta_k <- theta_k * (sum_i w_i x_ik /
  lambda_i) / c_k, which is the EM algorithm of the branching-structure interpretation (each event is
  attributed to the immigrant process or to one parent in proportion to their share of the intensity). It
  increases l at every step and keeps theta >= 0 automatically, but converges slowly.
* ``maximize``: an active-set projected Newton method with Armijo backtracking, warm-started by a few EM
  steps. The Hessian is H = -X' diag(w / lambda^2) X; it is negative semi-definite, which is the
  concavity statement in matrix form.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

__all__ = ["LinearFit", "loglik_linear", "em_updates", "maximize"]


@dataclass
class LinearFit:
    theta: np.ndarray
    loglik: float
    n_iter: int
    converged: bool
    hessian: np.ndarray
    at_bound: np.ndarray
    history: list = field(default_factory=list)

    def standard_errors(self) -> np.ndarray:
        """Inverse observed information on the free parameters (NaN for parameters on a bound)."""
        p = self.theta.size
        se = np.full(p, np.nan)
        free = ~self.at_bound
        if free.sum() == 0:
            return se
        info = -self.hessian[np.ix_(free, free)]
        try:
            cov = np.linalg.inv(info)
            se[free] = np.sqrt(np.clip(np.diag(cov), 0, np.inf))
        except np.linalg.LinAlgError:
            pass
        return se


def loglik_linear(theta, X, c, w=None, offset=None, offset_exposure: float = 0.0) -> float:
    """sum_i w_i log(x_i . theta + offset_i) - c . theta - offset_exposure."""
    lam = X @ theta
    if offset is not None:
        lam = lam + offset
    if np.any(lam <= 0):
        return -np.inf
    if w is None:
        return float(np.sum(np.log(lam)) - c @ theta - offset_exposure)
    return float(np.sum(w * np.log(lam)) - c @ theta - offset_exposure)


def em_updates(theta, X, c, w=None, n_iter: int = 50, offset=None):
    """Multiplicative EM steps. Requires c_k > 0 for every k with theta_k > 0.

    With a fixed offset (a known part of the intensity, e.g. frozen excitation), the offset simply takes
    its share of every event in the E-step and has no parameter to update.
    """
    theta = np.array(theta, dtype=float)
    ww = np.ones(X.shape[0]) if w is None else w
    for _ in range(n_iter):
        lam = X @ theta
        if offset is not None:
            lam = lam + offset
        r = ww / lam
        num = X.T @ r
        with np.errstate(divide="ignore", invalid="ignore"):
            theta = np.where(c > 0, theta * num / c, theta)
    return theta


def maximize(X, c, w=None, theta0=None, upper=None, penalty=None, fixed_zero=None,
             tol: float = 1e-10, max_iter: int = 200, em_warmup: int = 10, offset=None,
             offset_exposure: float = 0.0) -> LinearFit:
    """Maximise sum_i w_i log(x_i . theta) - (c + penalty) . theta subject to 0 <= theta <= upper.

    Parameters
    ----------
    X : (n, p) features at the events (non-negative).
    c : (p,) exposures (integrals of the features over the observation window, non-negative).
    w : optional (n,) weights (event counts for binned data).
    penalty : optional (p,) non-negative L1 penalty. Because theta >= 0, an L1 penalty is linear and simply
        adds to the exposure: sparse estimation of excitation networks costs nothing extra.
    fixed_zero : optional boolean mask of parameters held at zero (restricted models for likelihood-ratio tests).
    """
    X = np.asarray(X, dtype=float)
    n, p = X.shape
    c = np.asarray(c, dtype=float).copy()
    if penalty is not None:
        c = c + np.asarray(penalty, dtype=float)
    ww = np.ones(n) if w is None else np.asarray(w, dtype=float)
    ub = np.full(p, np.inf) if upper is None else np.asarray(upper, dtype=float)
    fz = np.zeros(p, bool) if fixed_zero is None else np.asarray(fixed_zero, bool)
    off = np.zeros(n) if offset is None else np.asarray(offset, dtype=float)
    oexp = float(offset_exposure)
    if n == 0:
        theta = np.zeros(p)
        return LinearFit(theta, 0.0, 0, True, np.zeros((p, p)), np.ones(p, bool), [])
    # columns that can never contribute: zero at every event -> optimum at 0
    dead = (X.max(axis=0) <= 0) | fz
    if theta0 is None:
        # baseline guess: spread the event count over the exposures
        theta = np.where(dead, 0.0, 0.5 * ww.sum() / np.maximum(c, 1e-300) / max(p - dead.sum(), 1))
    else:
        theta = np.where(dead, 0.0, np.asarray(theta0, dtype=float))
    theta = np.minimum(theta, np.where(np.isfinite(ub), 0.5 * ub, np.inf))
    lam = X @ theta + off
    if np.any(lam <= 0):
        # make every event's intensity positive using the column that is positive at that event
        theta = np.where(dead, 0.0, np.maximum(theta, 1e-8))
        lam = X @ theta + off
        if np.any(lam <= 0):
            raise ValueError("some event has zero intensity for every admissible theta (all its features are 0)")
    if em_warmup:
        theta = em_updates(theta, X, c, ww, n_iter=em_warmup, offset=off)
        theta = np.where(dead, 0.0, np.minimum(theta, ub))
    f = loglik_linear(theta, X, c, ww, off, oexp)
    history = [f]
    converged = False
    it = 0
    for it in range(1, max_iter + 1):
        lam = X @ theta + off
        r = ww / lam
        g = X.T @ r - c
        Xs = X * (np.sqrt(ww) / lam)[:, None]
        H = -(Xs.T @ Xs)
        at_lo = (theta <= 0) & (g <= 0)
        at_hi = (theta >= ub) & (g >= 0)
        free = ~(at_lo | at_hi | dead)
        if not np.any(free):
            converged = True
            break
        Hf = H[np.ix_(free, free)]
        gf = g[free]
        try:
            # tiny ridge keeps the solve well defined when features are collinear
            ridge = 1e-12 * max(1.0, np.max(np.abs(np.diag(Hf))))
            d_free = np.linalg.solve(-Hf + ridge * np.eye(Hf.shape[0]), gf)
        except np.linalg.LinAlgError:
            d_free = gf / np.maximum(np.abs(np.diag(Hf)), 1e-300)
        d = np.zeros(p)
        d[free] = d_free
        decrement = float(gf @ d_free)
        if decrement < 0:   # not an ascent direction (numerical trouble): use the gradient
            d = np.zeros(p)
            d[free] = gf
            decrement = float(gf @ gf)
        step = 1.0
        accepted = False
        for _ in range(60):
            cand = np.clip(theta + step * d, 0.0, ub)
            cand[dead] = 0.0
            fc = loglik_linear(cand, X, c, ww, off, oexp)
            if np.isfinite(fc) and fc >= f + 1e-4 * float(g @ (cand - theta)) - 1e-14 * abs(f):
                accepted = True
                break
            step *= 0.5
        if not accepted:
            converged = decrement < 1e-6 * max(1.0, abs(f))
            break
        change = fc - f
        theta, f = cand, fc
        history.append(f)
        if abs(change) <= tol * max(1.0, abs(f)) and decrement <= 1e3 * tol * max(1.0, abs(f)):
            converged = True
            break
    lam = X @ theta + off
    Xs = X * (np.sqrt(ww) / lam)[:, None]
    H = -(Xs.T @ Xs)
    g = X.T @ (ww / lam) - c
    at_bound = dead | ((theta <= 1e-12) & (g <= 1e-8 * max(1.0, abs(f)))) | (theta >= ub)
    return LinearFit(theta=theta, loglik=f, n_iter=it, converged=converged, hessian=H, at_bound=at_bound,
                     history=history)
