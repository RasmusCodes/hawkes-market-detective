"""Discrete-time multivariate Hawkes model for binned data (daily events), tutorial chapter 9.

With daily data, events of different assets on the same day are *simultaneous*: the clock cannot tell
which came first, so neither can have caused the other. A continuous-time Hawkes model fitted to such
timestamps would attribute same-day co-movement to excitation. The discrete-time model avoids this by
letting the intensity on day t depend only on days < t:

    lambda_d[t] = mu_d[t] + gamma_d . z_d[t] + sum_e alpha_de F_e[t],
    F_e[t]      = sum_{k >= 1} g(k) N_e[t - k],      g(k) = (1 - a) a^(k-1),  a = e^{-beta_d}     (eq. 9.1)

g is a geometric (discretised exponential) kernel that sums to one, so alpha_de keeps its meaning as a
branching ratio, and F obeys F[t] = a F[t-1] + (1 - a) N[t-1]. z_d[t] >= 0 are optional exogenous inputs known
before day t closes (e.g. "an earnings release falls on this trading day"), with coefficients gamma_d >= 0.
Counts are Poisson given the past: N_d[t] ~ Poisson(lambda_d[t]) (a Poisson autoregression / INGARCH model;
Kirchner 2016 shows the discrete model converges to the continuous Hawkes process as the bin width shrinks).

Same-day dependence is measured separately: the co-occurrence ratio compares observed same-day joint events
with the number expected if, given the past, the two assets' events were independent.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from scipy import optimize, signal
from scipy.special import gammaln

from . import linear

__all__ = ["geometric_features", "DiscreteFit", "fit_discrete", "discrete_loglik", "per_day_loglik", "cooccurrence"]


def geometric_features(N: np.ndarray, beta: float) -> np.ndarray:
    """F[t] = sum_{k>=1} (1-a) a^(k-1) N[t-k], computed with a first-order linear filter (scipy.signal.lfilter)."""
    N = np.asarray(N, dtype=float)
    a = math.exp(-beta)
    return signal.lfilter([0.0, 1.0 - a], [1.0, -a], N, axis=0)


def _period_onehot(periods: np.ndarray | None, n: int):
    if periods is None:
        return np.ones((n, 1)), [None]
    labels, inv = np.unique(np.asarray(periods), return_inverse=True)
    X = np.zeros((n, labels.size))
    X[np.arange(n), inv] = 1.0
    return X, list(labels)


def _exog_for(exog, d, T):
    if exog is None:
        return np.zeros((T, 0))
    e = np.asarray(exog, dtype=float)
    return e[:, d, :] if e.ndim == 3 else e


@dataclass
class DiscreteFit:
    names: list
    mu: np.ndarray                # (D, P) baseline per period
    alpha: np.ndarray             # (D, D) branching matrix, row = target
    beta: np.ndarray              # (D,) decay per target
    loglik_by_target: np.ndarray
    n_params: int
    n_events: np.ndarray
    se_alpha: np.ndarray
    start: int
    stop: int
    gamma: np.ndarray = None      # (D, K) exogenous coefficients
    period_labels: list = field(default_factory=list)
    info: dict = field(default_factory=dict)

    @property
    def loglik(self) -> float:
        return float(self.loglik_by_target.sum())

    @property
    def spectral_radius(self) -> float:
        return float(np.max(np.abs(np.linalg.eigvals(self.alpha))))

    @property
    def aic(self):
        return 2 * self.n_params - 2 * self.loglik

    @property
    def bic(self):
        return self.n_params * math.log(max(int(self.n_events.sum()), 1)) - 2 * self.loglik

    def intensity(self, N: np.ndarray, periods: np.ndarray | None = None, exog=None) -> np.ndarray:
        """lambda[t, d] for every row of N (uses rows < t only, plus exogenous inputs of day t).

        With a per-period baseline, periods not seen in the fitting window (e.g. a later year in an
        out-of-sample test) use the most recent fitted period's baseline: no future information.
        """
        N = np.asarray(N, dtype=float)
        T, D = N.shape
        P = self.mu.shape[1]
        if P == 1 or periods is None:
            idx = np.full(T, P - 1)
        else:
            lookup = {v: i for i, v in enumerate(self.info.get("period_values", []))}
            idx = np.array([lookup.get(p, P - 1) for p in np.asarray(periods)])
        lam = np.zeros((T, D))
        for d in range(D):
            F = geometric_features(N, self.beta[d])
            lam[:, d] = self.mu[d][idx] + F @ self.alpha[d]
            if self.gamma is not None and self.gamma.shape[1] and exog is not None:
                lam[:, d] += _exog_for(exog, d, T) @ self.gamma[d]
        return lam

    def summary(self) -> dict:
        out = {"names": self.names, "alpha": self.alpha.tolist(), "se_alpha": self.se_alpha.tolist(),
               "beta": self.beta.tolist(), "mean_lag_days": (1.0 / (1.0 - np.exp(-self.beta))).tolist(),
               "mu": self.mu.tolist(), "spectral_radius": self.spectral_radius, "loglik": self.loglik,
               "loglik_by_target": self.loglik_by_target.tolist(), "n_params": self.n_params, "aic": self.aic,
               "bic": self.bic, "n_events": self.n_events.tolist(), "start": self.start, "stop": self.stop,
               "period_labels": self.period_labels}
        if self.gamma is not None:
            out["gamma"] = self.gamma.tolist()
        return out


def fit_discrete(N: np.ndarray, start: int = 0, stop: int | None = None, names: list | None = None,
                 periods: np.ndarray | None = None, beta: float | np.ndarray | None = None,
                 beta_bounds: tuple = (0.02, 6.0), n_grid: int = 16, fixed_zero: np.ndarray | None = None,
                 excitation: bool = True, valid: np.ndarray | None = None, exog=None,
                 targets: list | None = None) -> DiscreteFit:
    """Fit the discrete-time model on rows [start, stop) of the count matrix N (T, D).

    Rows before ``start`` are history (they feed F but are not scored), so a model fitted on a training
    window and evaluated on a later window is a clean out-of-sample comparison.
    periods : optional (T,) labels for a piecewise-constant baseline (e.g. calendar year).
    excitation=False gives the (inhomogeneous) Poisson benchmark with the same baseline.
    valid   : optional (T, D) mask; target d is scored only on rows where valid[:, d] (e.g. listed stocks).
    exog    : optional (T, K) or (T, D, K) non-negative exogenous inputs (coefficients gamma >= 0).
    targets : optional subset of target indices to fit (others get zero rows).
    The reported log-likelihood includes the -log N! constant, so it is comparable across models.
    """
    N = np.asarray(N, dtype=float)
    T, D = N.shape
    stop = T if stop is None else stop
    names = names or [f"type{d}" for d in range(D)]
    Xb_all, plabels = _period_onehot(periods, T)
    rows_all = np.arange(start, stop)
    present = Xb_all[rows_all].sum(axis=0) > 0
    Xb_all = Xb_all[:, present]
    plabels = [p for p, keep in zip(plabels, present) if keep]
    P = Xb_all.shape[1]
    V = np.ones((T, D), bool) if valid is None else np.asarray(valid, bool)
    K = _exog_for(exog, 0, T).shape[1]
    feat_cache: dict = {}

    def features(b):
        key = round(b, 12)
        if key not in feat_cache:
            if len(feat_cache) > 64:
                feat_cache.clear()
            feat_cache[key] = geometric_features(N, b)
        return feat_cache[key]

    def target(d, b):
        rows = rows_all[V[rows_all, d]]
        parts = [Xb_all, _exog_for(exog, d, T)]
        if excitation:
            parts.append(features(b))
        X = np.hstack(parts)[rows]
        y = N[rows, d]
        c = X.sum(axis=0)
        ev = y > 0
        fz = np.zeros(X.shape[1], bool)
        if fixed_zero is not None and excitation:
            fz[P + K:] = np.asarray(fixed_zero[d], bool)
        lf = linear.maximize(X[ev], c, w=y[ev], fixed_zero=fz)
        return lf, rows

    tlist = list(range(D)) if targets is None else list(targets)
    betas = np.full(D, np.nan)
    lls = np.zeros(D)
    mus = np.zeros((D, P))
    gam = np.zeros((D, K))
    alphas = np.zeros((D, D))
    ses = np.full((D, D), np.nan)
    profiles = {}
    n_events = np.zeros(D, int)
    for d in tlist:
        if not excitation:
            b = 1.0
        elif beta is not None:
            b = float(np.broadcast_to(np.asarray(beta, dtype=float), (D,))[d])
        else:
            grid = np.exp(np.linspace(math.log(beta_bounds[0]), math.log(beta_bounds[1]), n_grid))
            vals = np.array([target(d, g)[0].loglik for g in grid])
            profiles[d] = vals.tolist()
            k = int(np.argmax(vals))
            lo, hi = math.log(grid[max(k - 1, 0)]), math.log(grid[min(k + 1, n_grid - 1)])
            res = optimize.minimize_scalar(lambda z: -target(d, math.exp(z))[0].loglik, bounds=(lo, hi),
                                           method="bounded", options={"xatol": 1e-6})
            b = math.exp(res.x) if -res.fun >= vals[k] else grid[k]
        lf, rows = target(d, b)
        betas[d] = b if excitation else np.nan
        y = N[rows, d]
        n_events[d] = int(y.sum())
        lls[d] = lf.loglik - float(np.sum(gammaln(y + 1)))
        mus[d] = lf.theta[:P]
        gam[d] = lf.theta[P:P + K]
        se = lf.standard_errors()
        if excitation:
            alphas[d] = lf.theta[P + K:]
            ses[d] = se[P + K:]
    nt = len(tlist)
    n_beta = nt if (excitation and beta is None) else 0
    n_alpha = 0
    if excitation:
        fzm = np.zeros((D, D), bool) if fixed_zero is None else np.asarray(fixed_zero, bool)
        n_alpha = int(sum((~fzm[d]).sum() for d in tlist))
    n_params = nt * (P + K) + n_alpha + n_beta
    plist = [str(p) for p in plabels] if plabels != [None] else ["all"]
    return DiscreteFit(names, mus, alphas, np.nan_to_num(betas, nan=1.0), lls, n_params, n_events, ses, start, stop,
                       gam if K else None, plist,
                       {"beta_profiles": profiles, "period_values": [p for p in plabels if p is not None],
                        "targets": tlist})


def per_day_loglik(fit: DiscreteFit, N: np.ndarray, start: int, stop: int, periods=None, valid=None,
                   exog=None) -> np.ndarray:
    """(stop - start, D) out-of-sample Poisson log-likelihood per day and target (0 where not valid)."""
    lam = fit.intensity(N, periods, exog)[start:stop]
    y = np.asarray(N, dtype=float)[start:stop]
    lam = np.maximum(lam, 1e-300)
    ll = y * np.log(lam) - lam - gammaln(y + 1)
    if valid is not None:
        ll = np.where(np.asarray(valid, bool)[start:stop], ll, 0.0)
    return ll


def discrete_loglik(fit: DiscreteFit, N: np.ndarray, start: int, stop: int, periods=None) -> np.ndarray:
    """Out-of-sample Poisson log-likelihood per day (summed over targets) on rows [start, stop)."""
    return per_day_loglik(fit, N, start, stop, periods).sum(axis=1)


def cooccurrence(N: np.ndarray, lam: np.ndarray, rows: np.ndarray | None = None, valid=None) -> dict:
    """Same-day co-occurrence of events vs. the conditional-independence expectation.

    observed[d, e] = number of days with events in both d and e;
    expected[d, e] = sum_t p_d[t] p_e[t] with p = 1 - exp(-lambda) (event probability given the past),
    over days on which both series are valid. A ratio >> 1 means strong *contemporaneous* dependence that
    lagged excitation cannot explain.
    """
    Nb = np.asarray(N) > 0
    lam = np.asarray(lam, dtype=float)
    V = np.ones(Nb.shape, bool) if valid is None else np.asarray(valid, bool)
    if rows is not None:
        Nb, lam, V = Nb[rows], lam[rows], V[rows]
    p = np.where(V, -np.expm1(-lam), 0.0)
    Ni = np.where(V, Nb, False).astype(float)
    obs = Ni.T @ Ni
    exp_ = p.T @ p
    np.fill_diagonal(exp_, np.nan)
    return {"observed": obs.tolist(), "expected": exp_.tolist(),
            "ratio": np.where(exp_ > 0, obs / exp_, np.nan).tolist()}
