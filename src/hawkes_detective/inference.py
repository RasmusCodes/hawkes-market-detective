"""Statistical inference: likelihood-ratio tests on the boundary, numerical Hessians, branching statistics.

Testing "is there any excitation?" (alpha = 0) puts the null on the *boundary* of the parameter space
(alpha >= 0), and for an exponential kernel the decay beta is not even identified under the null (the Davies
problem). The usual chi-square reference is then wrong:
  * one excitation weight on the boundary, other parameters identified: LR ~ 0.5 chi2_0 + 0.5 chi2_1
    (Self & Liang 1987), so p = 0.5 P(chi2_1 > LR);
  * Hawkes vs Poisson with an unidentified decay: no simple limit; use a parametric bootstrap or, as we do
    for the research questions, out-of-sample likelihood comparisons, which need no asymptotics at all.
"""
from __future__ import annotations

import math

import numpy as np
from scipy import stats

__all__ = ["lr_test_boundary", "numerical_hessian", "borel_pmf", "cluster_size_stats", "holm"]


def lr_test_boundary(ll_full: float, ll_restricted: float, n_boundary: int = 1, n_interior: int = 0) -> dict:
    """LR test when ``n_boundary`` restricted parameters sit on a boundary (chi-bar-squared mixture).

    For n_boundary independent boundary parameters the null law is sum_k C(n,k) 2^-n chi2_{k + n_interior}.
    """
    lr = max(2.0 * (ll_full - ll_restricted), 0.0)
    if lr == 0:
        return {"lr": 0.0, "p_value": 1.0}
    n = n_boundary
    p = 0.0
    for k in range(n + 1):
        w = math.comb(n, k) / 2 ** n
        dof = k + n_interior
        p += w * (0.0 if dof == 0 else stats.chi2.sf(lr, dof))   # chi2_0 is a point mass at 0
    return {"lr": lr, "p_value": float(min(p, 1.0))}


def numerical_hessian(f, x, h: float = 1e-4) -> np.ndarray:
    """Central-difference Hessian of a scalar function (step scaled by max(1, |x_i|))."""
    x = np.asarray(x, dtype=float)
    p = x.size
    H = np.zeros((p, p))
    steps = h * np.maximum(1.0, np.abs(x))
    f0 = f(x)
    for i in range(p):
        ei = np.zeros(p); ei[i] = steps[i]
        H[i, i] = (f(x + ei) - 2 * f0 + f(x - ei)) / steps[i] ** 2
        for j in range(i + 1, p):
            ej = np.zeros(p); ej[j] = steps[j]
            H[i, j] = H[j, i] = (f(x + ei + ej) - f(x + ei - ej) - f(x - ei + ej) + f(x - ei - ej)) / (4 * steps[i] * steps[j])
    return H


def borel_pmf(k: np.ndarray, n: float) -> np.ndarray:
    """Cluster-size distribution of a Hawkes process with Poisson(n) offspring (a Borel distribution):
    P(S = k) = e^{-n k} (n k)^{k-1} / k!,  mean 1 / (1 - n)."""
    k = np.asarray(k, dtype=float)
    from scipy.special import gammaln
    return np.exp(-n * k + (k - 1) * np.log(n * k) - gammaln(k + 1))


def cluster_size_stats(cluster_id: np.ndarray) -> dict:
    sizes = np.bincount(cluster_id)
    sizes = sizes[sizes > 0]
    return {"n_clusters": int(sizes.size), "mean": float(sizes.mean()), "max": int(sizes.max()),
            "sizes_hist": np.bincount(sizes).tolist()}


def holm(pvalues) -> np.ndarray:
    """Holm-Bonferroni adjusted p-values (step-down), from scratch."""
    p = np.asarray(pvalues, dtype=float)
    m = p.size
    order = np.argsort(p)
    adj = np.empty(m)
    running = 0.0
    for rank, idx in enumerate(order):
        val = min((m - rank) * p[idx], 1.0)
        running = max(running, val)
        adj[idx] = running
    return adj
