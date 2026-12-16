"""Exponential Hawkes fits pooled over independent windows (trading days) with shared excitation.

Model. Window k (k = 1..K) is observed on [T0, T1) and has its own piecewise-constant baseline; the excitation
is common to all windows and only events of the same window excite each other:

    lambda_k(t) = mu_{k, b(t)} + alpha * beta * sum_{t_j < t, j in window k} exp(-beta (t - t_j)).

Log-likelihood, with s_i = beta * sum exp(-beta (t_i - t_j)) (the decay sum at event i), g(i) the (window, bin)
group of event i, E_g the length of that bin and S = sum_k sum_j (1 - exp(-beta (T1 - t_j))) the summed kernel
integrals:

    l(mu, alpha; beta) = sum_i log(mu_{g(i)} + alpha s_i) - sum_g mu_g E_g - alpha S.

For a fixed beta this is concave in (mu, alpha) (log of a linear function minus a linear function). Its Hessian
is an "arrowhead": every event belongs to exactly one group, so the mu-block is diagonal,

    d2l/dmu_g^2 = -sum_{i in g} 1/lambda_i^2,   d2l/dmu_g dalpha = -sum_{i in g} s_i/lambda_i^2,
    d2l/dalpha^2 = -sum_i s_i^2/lambda_i^2,

and the Newton system is solved through the Schur complement of the diagonal block in O(n + groups) time and
memory (a dense design matrix for seven busy trading days would need gigabytes). beta is profiled on a log grid
and refined by a bounded scalar search, exactly as in the single-window fits (univariate.fit_hawkes); with one
window the result equals fit_hawkes with the same piecewise baseline (tests/test_models.py checks this).

Use: likelihood-ratio test of common excitation across days, 2 * (sum_k l_k(own alpha_k, beta_k) - l_pooled),
with 2 (K - 1) degrees of freedom.
"""
from __future__ import annotations

import math

import numpy as np
from scipy import optimize

from .baseline import Baseline
from .decay import decay_sums

__all__ = ["fit_common_exponential"]


def _fixed_beta(s, grp, E, S, tol=1e-10, max_iter=300):
    G = E.size
    cnt = np.bincount(grp, minlength=G).astype(float)
    mu = np.where(cnt > 0, 0.5 * cnt / E, 0.0)
    a = 0.3 if S > 0 else 0.0

    def ll(mu_, a_):
        lam = mu_[grp] + a_ * s
        if np.any(lam <= 0):
            return -np.inf
        return float(np.sum(np.log(lam)) - mu_ @ E - a_ * S)

    for _ in range(10):                          # EM warm-up: each event split between baseline and excitation
        lam = mu[grp] + a * s
        mu = np.bincount(grp, weights=mu[grp] / lam, minlength=G) / E
        a = a * float(np.sum(s / lam)) / S if S > 0 else 0.0
    f = ll(mu, a)
    converged, it = False, 0
    for it in range(1, max_iter + 1):
        lam = mu[grp] + a * s
        r = 1.0 / lam
        r2 = r * r
        gmu = np.bincount(grp, weights=r, minlength=G) - E
        ga = float(np.sum(s * r) - S)
        A = np.bincount(grp, weights=r2, minlength=G)
        b = np.bincount(grp, weights=s * r2, minlength=G)
        c = float(np.sum(s * s * r2))
        free_mu = ~((mu <= 0) & (gmu <= 0)) & (A > 0)
        free_a = not (a <= 0 and ga <= 0) and c > 0
        inv = np.where(free_mu, 1.0 / np.where(A > 0, A, 1.0), 0.0)
        if free_a:
            schur = c - float(np.sum(b * b * inv))
            da = (ga - float(np.sum(b * gmu * inv))) / schur if schur > 1e-300 else ga / c
            dmu = (gmu - b * da) * inv
        else:
            da = 0.0
            dmu = gmu * inv
        decrement = float(gmu @ dmu + ga * da)
        if not np.any(free_mu) and not free_a:
            converged = True
            break
        if decrement <= 0:                       # numerical trouble: plain projected gradient
            dmu, da = np.where(free_mu, gmu, 0.0), (ga if free_a else 0.0)
            decrement = float(gmu @ dmu + ga * da)
        step, accepted = 1.0, False
        for _ in range(60):
            cm = np.maximum(mu + step * dmu, 0.0)
            ca = max(a + step * da, 0.0)
            fc = ll(cm, ca)
            if np.isfinite(fc) and fc >= f + 1e-4 * (float(gmu @ (cm - mu)) + ga * (ca - a)) - 1e-14 * abs(f):
                accepted = True
                break
            step *= 0.5
        if not accepted:
            converged = decrement < 1e-6 * max(1.0, abs(f))
            break
        change = fc - f
        mu, a, f = cm, ca, fc
        if abs(change) <= tol * max(1.0, abs(f)) and decrement <= 1e3 * tol * max(1.0, abs(f)):
            converged = True
            break
    return mu, a, f, converged, it


def fit_common_exponential(windows: list, T1: float, baseline: Baseline, T0: float = 0.0, n_grid: int = 24,
                           beta_bounds: tuple | None = None) -> dict:
    """Shared (alpha, beta), window-specific piecewise baselines. Returns alpha, beta, loglik, mu (K x bins)."""
    windows = [np.sort(np.asarray(w, dtype=float)) for w in windows]
    windows = [w[(w >= T0) & (w < T1)] for w in windows]
    K = len(windows)
    B = baseline.n_params
    E1 = np.asarray(baseline.exposure(T0, T1), dtype=float)
    E = np.tile(E1, K)
    grp_parts = []
    for k, w in enumerate(windows):
        F = baseline.features(w)
        if w.size and not np.allclose(F.sum(axis=1), 1.0):
            raise ValueError("fit_common_exponential needs a one-hot (piecewise-constant) baseline")
        grp_parts.append(k * B + (F.argmax(axis=1) if w.size else np.zeros(0, int)))
    grp = np.concatenate(grp_parts).astype(np.int64)
    if beta_bounds is None:
        meds = [float(np.median(np.diff(w)[np.diff(w) > 0])) for w in windows if w.size > 2]
        span = T1 - T0
        beta_bounds = (2.0 / span, max(1000.0 / min(meds), 4.0 / span))

    def run(beta):
        s = np.concatenate([beta * decay_sums(w, w, beta) for w in windows])
        S = float(sum(np.sum(-np.expm1(-beta * (T1 - w))) for w in windows))
        return _fixed_beta(s, grp, E, S)

    lo, hi = beta_bounds
    grid = np.exp(np.linspace(math.log(lo), math.log(hi), n_grid))
    vals = np.array([run(b)[2] for b in grid])
    k = int(np.nanargmax(vals))
    a_, b_ = math.log(grid[max(k - 1, 0)]), math.log(grid[min(k + 1, n_grid - 1)])
    res = optimize.minimize_scalar(lambda lb: -run(math.exp(lb))[2], bounds=(a_, b_), method="bounded",
                                   options={"xatol": 1e-7})
    beta = math.exp(res.x)
    mu, alpha, f, conv, it = run(beta)
    if vals[k] > f:                                # flat profile: keep the grid point
        beta = float(grid[k])
        mu, alpha, f, conv, it = run(beta)
    return {"alpha": float(alpha), "beta": float(beta), "loglik": float(f), "mu": mu.reshape(K, B),
            "converged": bool(conv), "n_iter": int(it), "n_windows": K,
            "n_events": [int(w.size) for w in windows], "at_beta_bound": bool(k == 0 or k == n_grid - 1),
            "profile": {"beta": grid.tolist(), "loglik": vals.tolist()}}
