"""Goodness of fit for point processes (tutorial chapter 8).

Time-rescaling theorem (Papangelou 1972; Brown et al. 2002): if events t_1 < t_2 < ... come from a process
with compensator Lambda(t) = integral lambda, then tau_i = Lambda(t_i) is a unit-rate Poisson process. So the
residual gaps xi_i = Lambda(t_i) - Lambda(t_{i-1}) must be i.i.d. Exp(1), and u_i = 1 - exp(-xi_i) i.i.d.
Uniform(0, 1). Misspecification shows up as:
  * too many small and large gaps (residual clustering left unexplained)  -> KS / QQ deviations;
  * serial dependence of the gaps                                         -> Ljung-Box on xi_i.

All tests are implemented from scratch and compared with scipy / statsmodels in the test-suite.
Caveat (important with real data): the KS p-value assumes known parameters. With parameters estimated on
the same data it is conservative-ish but not exact; with 10^5 events it will reject tiny departures. The
research therefore reports KS statistics *out of sample* and compares models by their statistics, not only
p-values.
"""
from __future__ import annotations

import math

import numpy as np

__all__ = [
    "rescaled_gaps",
    "ks_exponential",
    "kolmogorov_sf",
    "ljung_box",
    "qq_exponential",
    "residual_report",
    "newey_west_tstat",
]


def rescaled_gaps(compensator_at_events: np.ndarray, start: float = 0.0) -> np.ndarray:
    """xi_i = Lambda(t_i) - Lambda(t_{i-1}) with Lambda(t_0) = ``start`` (compensator at the window start)."""
    lam = np.asarray(compensator_at_events, dtype=float)
    return np.diff(np.concatenate([[start], lam]))


def kolmogorov_sf(x: float, n_terms: int = 200) -> float:
    """Survival function of the Kolmogorov distribution: P(sqrt(n) D_n > x) = 2 sum (-1)^(k-1) e^{-2 k^2 x^2}."""
    if x <= 0:
        return 1.0
    if x < 0.2:
        return 1.0
    k = np.arange(1, n_terms + 1)
    s = 2.0 * np.sum((-1.0) ** (k - 1) * np.exp(-2.0 * k * k * x * x))
    return float(min(max(s, 0.0), 1.0))


def ks_exponential(xi: np.ndarray) -> dict:
    """One-sample KS test of xi against Exp(1).

    D_n = sup |F_n(x) - F(x)|; evaluated at the order statistics as max(i/n - u_(i), u_(i) - (i-1)/n)
    with u = 1 - e^{-xi}. Asymptotic p-value from the Kolmogorov distribution with the Stephens (1970)
    small-sample correction sqrt(n) + 0.12 + 0.11/sqrt(n).
    """
    xi = np.asarray(xi, dtype=float)
    n = xi.size
    if n == 0:
        return {"n": 0, "D": float("nan"), "p_value": float("nan")}
    u = np.sort(-np.expm1(-xi))
    i = np.arange(1, n + 1)
    d_plus = np.max(i / n - u)
    d_minus = np.max(u - (i - 1) / n)
    D = float(max(d_plus, d_minus))
    sq = math.sqrt(n)
    p = kolmogorov_sf((sq + 0.12 + 0.11 / sq) * D)
    return {"n": int(n), "D": D, "p_value": p}


def ljung_box(x: np.ndarray, lags: int = 10) -> dict:
    """Ljung-Box Q = n (n + 2) sum_{k=1}^{h} r_k^2 / (n - k) ~ chi2(h) under independence."""
    from scipy import stats

    x = np.asarray(x, dtype=float)
    n = x.size
    if n <= lags + 1:
        return {"Q": float("nan"), "p_value": float("nan"), "acf": []}
    y = x - x.mean()
    den = float(np.dot(y, y))
    acf = np.array([float(np.dot(y[k:], y[:-k])) / den for k in range(1, lags + 1)])
    Q = n * (n + 2) * float(np.sum(acf ** 2 / (n - np.arange(1, lags + 1))))
    return {"Q": Q, "p_value": float(stats.chi2.sf(Q, lags)), "acf": acf.tolist()}


def qq_exponential(xi: np.ndarray, n_points: int = 200) -> dict:
    """Quantile pairs (theoretical Exp(1), empirical) on a probability grid, for QQ plots."""
    xi = np.sort(np.asarray(xi, dtype=float))
    n = xi.size
    if n == 0:
        return {"theoretical": [], "empirical": []}
    p = (np.arange(1, n_points + 1) - 0.5) / n_points
    emp = np.quantile(xi, p)
    theo = -np.log1p(-p)
    return {"p": p.tolist(), "theoretical": theo.tolist(), "empirical": emp.tolist()}


def residual_report(xi: np.ndarray, lags: int = 10) -> dict:
    ks = ks_exponential(xi)
    lb = ljung_box(xi, lags)
    return {"n": ks["n"], "ks_D": ks["D"], "ks_p": ks["p_value"], "lb_Q": lb["Q"], "lb_p": lb["p_value"],
            "mean_gap": float(np.mean(xi)) if len(xi) else float("nan"),
            "var_gap": float(np.var(xi)) if len(xi) else float("nan")}


def newey_west_tstat(d: np.ndarray, lags: int | None = None) -> dict:
    """t-statistic of mean(d) with a Newey-West (Bartlett kernel) long-run variance.

    Used for Diebold-Mariano-style comparisons: d_k = out-of-sample log-likelihood of model A minus model B
    in block k. Default lag = floor(4 (n/100)^(2/9)).
    """
    from scipy import stats

    d = np.asarray(d, dtype=float)
    d = d[np.isfinite(d)]
    n = d.size
    if n < 3:
        return {"mean": float("nan"), "t": float("nan"), "p_value": float("nan"), "n": int(n), "lags": 0}
    if np.max(np.abs(d)) < 1e-9:
        # the two models coincide (e.g. an excitation estimate on its zero bound): rounding noise is not evidence
        return {"mean": 0.0, "t": 0.0, "p_value": 1.0, "n": int(n), "lags": 0, "total": 0.0, "identical": True}
    if lags is None:
        lags = int(math.floor(4 * (n / 100.0) ** (2.0 / 9.0)))
    m = d.mean()
    e = d - m
    lrv = float(np.dot(e, e)) / n
    for k in range(1, lags + 1):
        w = 1.0 - k / (lags + 1.0)
        lrv += 2 * w * float(np.dot(e[k:], e[:-k])) / n
    se = math.sqrt(max(lrv, 1e-300) / n)
    t = m / se
    return {"mean": float(m), "t": float(t), "p_value": float(2 * stats.norm.sf(abs(t))), "n": int(n), "lags": int(lags),
            "total": float(d.sum())}
