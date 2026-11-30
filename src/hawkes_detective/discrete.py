"""Discrete-time multivariate Hawkes model for binned data (daily events), tutorial chapter 9.

With daily data, events of different assets on the same day are *simultaneous*: the clock cannot tell
which came first, so neither can have caused the other. A continuous-time Hawkes model fitted to such
timestamps would attribute same-day co-movement to excitation. The discrete-time model avoids this by
letting the intensity on day t depend only on days < t:

    lambda_d[t] = mu_d[t] + sum_e alpha_de F_e[t],
    F_e[t]      = sum_{k >= 1} g(k) N_e[t - k],      g(k) = (1 - a) a^(k-1),  a = e^{-beta}     (eq. 9.1)

g is a geometric (discretised exponential) kernel that sums to one, so alpha_de keeps its meaning as a
branching ratio, and F obeys F[t] = a F[t-1] + (1 - a) N[t-1]. Counts are Poisson given the past:
N_d[t] ~ Poisson(lambda_d[t]) (this is a Poisson autoregression / INGARCH model; Kirchner 2016 shows the
discrete model converges to the continuous Hawkes process as the bin width shrinks).

Same-day dependence is measured separately: the co-occurrence ratio compares observed same-day joint events
with the number expected if, given the past, the two assets' events were independent.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from scipy import optimize, signal

from . import linear

__all__ = ["geometric_features", "DiscreteFit", "fit_discrete", "discrete_loglik", "cooccurrence"]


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

    def intensity(self, N: np.ndarray, periods: np.ndarray | None = None) -> np.ndarray:
        """lambda[t, d] for every row of N (uses rows < t only).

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
        return lam

    def summary(self) -> dict:
        return {"names": self.names, "alpha": self.alpha.tolist(), "se_alpha": self.se_alpha.tolist(),
                "beta": self.beta.tolist(), "mean_lag_days": (1.0 / (1.0 - np.exp(-self.beta))).tolist(),
                "mu": self.mu.tolist(), "spectral_radius": self.spectral_radius, "loglik": self.loglik,
                "n_params": self.n_params, "aic": self.aic, "bic": self.bic, "n_events": self.n_events.tolist(),
                "start": self.start, "stop": self.stop, "period_labels": self.period_labels}


def _poisson_const(N):
    from scipy.special import gammaln
    return float(np.sum(gammaln(np.asarray(N, dtype=float) + 1)))


def fit_discrete(N: np.ndarray, start: int = 0, stop: int | None = None, names: list | None = None,
                 periods: np.ndarray | None = None, beta: float | np.ndarray | None = None,
                 beta_bounds: tuple = (0.02, 6.0), n_grid: int = 16, fixed_zero: np.ndarray | None = None,
                 excitation: bool = True) -> DiscreteFit:
    """Fit the discrete-time model on rows [start, stop) of the count matrix N (T, D).

    Rows before ``start`` are history (they feed F but are not scored), so a model fitted on a training
    window and evaluated on a later window is a clean out-of-sample comparison.
    periods : optional (T,) labels for a piecewise-constant baseline (e.g. calendar year).
    excitation=False gives the (inhomogeneous) Poisson benchmark with the same baseline.
    The reported log-likelihood includes the -log N! constant, so it is comparable across models.
    """
    N = np.asarray(N, dtype=float)
    T, D = N.shape
    stop = T if stop is None else stop
    names = names or [f"type{d}" for d in range(D)]
    Xb_all, plabels = _period_onehot(periods, T)
    rows = np.arange(start, stop)
    # periods that do not occur in the window get a zero baseline (they never enter the likelihood)
    present = Xb_all[rows].sum(axis=0) > 0
    Xb_all = Xb_all[:, present]
    plabels = [p for p, keep in zip(plabels, present) if keep]
    P = Xb_all.shape[1]

    def target(d, b):
        if excitation:
            F = geometric_features(N, b)
            X_all = np.hstack([Xb_all, F])
        else:
            X_all = Xb_all
        X = X_all[rows]
        y = N[rows, d]
        c = X.sum(axis=0)
        ev = y > 0
        fz = None
        if fixed_zero is not None and excitation:
            fz = np.concatenate([np.zeros(P, bool), np.asarray(fixed_zero[d], bool)])
        lf = linear.maximize(X[ev], c, w=y[ev], fixed_zero=fz)
        return lf, X

    betas = np.zeros(D)
    lls, mus, alphas, ses = [], [], np.zeros((D, D)), np.full((D, D), np.nan)
    profiles = []
    for d in range(D):
        if not excitation:
            b = 1.0
        elif beta is not None:
            b = float(np.broadcast_to(np.asarray(beta, dtype=float), (D,))[d])
        else:
            grid = np.exp(np.linspace(math.log(beta_bounds[0]), math.log(beta_bounds[1]), n_grid))
            vals = np.array([target(d, g)[0].loglik for g in grid])
            profiles.append(vals.tolist())
            k = int(np.argmax(vals))
            lo, hi = math.log(grid[max(k - 1, 0)]), math.log(grid[min(k + 1, n_grid - 1)])
            res = optimize.minimize_scalar(lambda z: -target(d, math.exp(z))[0].loglik, bounds=(lo, hi),
                                           method="bounded", options={"xatol": 1e-6})
            b = math.exp(res.x) if -res.fun >= vals[k] else grid[k]
        lf, X = target(d, b)
        betas[d] = b
        y = N[rows, d]
        lls.append(lf.loglik - _poisson_const(y))
        mus.append(lf.theta[:P])
        se = lf.standard_errors()
        if excitation:
            alphas[d] = lf.theta[P:]
            ses[d] = se[P:]
    n_beta = D if (excitation and beta is None) else 0
    n_alpha = (D * D - (0 if fixed_zero is None else int(np.asarray(fixed_zero).sum()))) if excitation else 0
    n_params = D * P + n_alpha + n_beta
    plist = [str(p) for p in plabels] if plabels != [None] else ["all"]
    return DiscreteFit(names, np.array(mus), alphas, betas, np.array(lls), n_params,
                       N[rows].sum(axis=0).astype(int), ses, start, stop, plist,
                       {"beta_profiles": profiles, "period_values": [p for p in plabels if p is not None]})


def discrete_loglik(fit: DiscreteFit, N: np.ndarray, start: int, stop: int, periods=None) -> np.ndarray:
    """Out-of-sample Poisson log-likelihood per day (summed over targets) on rows [start, stop)."""
    from scipy.special import gammaln

    lam = fit.intensity(N, periods)[start:stop]
    y = np.asarray(N, dtype=float)[start:stop]
    lam = np.maximum(lam, 1e-300)
    return np.sum(y * np.log(lam) - lam - gammaln(y + 1), axis=1)


def cooccurrence(N: np.ndarray, lam: np.ndarray, rows: np.ndarray | None = None) -> dict:
    """Same-day co-occurrence of events vs. the conditional-independence expectation.

    observed[d, e] = number of days with events in both d and e;
    expected[d, e] = sum_t p_d[t] p_e[t] with p = 1 - exp(-lambda) (event probability given the past).
    A ratio >> 1 means strong *contemporaneous* dependence that lagged excitation cannot explain.
    """
    N = np.asarray(N) > 0
    lam = np.asarray(lam, dtype=float)
    if rows is not None:
        N, lam = N[rows], lam[rows]
    p = -np.expm1(-lam)
    obs = N.T.astype(float) @ N.astype(float)
    exp_ = p.T @ p
    np.fill_diagonal(exp_, np.nan)
    return {"observed": obs.tolist(), "expected": exp_.tolist(),
            "ratio": np.where(exp_ > 0, obs / exp_, np.nan).tolist()}
