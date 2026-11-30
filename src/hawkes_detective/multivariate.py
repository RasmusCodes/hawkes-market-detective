"""Multivariate (mutually exciting) Hawkes processes.

For D event types (assets, event classes) the intensity of type d is

    lambda_d(t) = mu_d(t) + sum_e sum_{t^e_j < t} phi_de(t - t^e_j),     phi_de = alpha_de f_d   (tutorial eq. 6.1)

alpha_de is the expected number of type-d events directly triggered by one type-e event; the D x D matrix
G = [alpha_de] (row = target, column = source, as in the `tick` library) is the *branching matrix*. The process
is stationary iff its spectral radius rho(G) < 1, and then the mean rates solve m = mu + G m, i.e.
m = (I - G)^{-1} mu (eq. 6.3).

The log-likelihood is a sum over targets, l = sum_d l_d, and l_d involves only (mu_d, alpha_d., shape_d). With
the kernel shape allowed to differ by *target*, the D problems are independent: each is a univariate-style
concave problem in (mu_d, alpha_d1..alpha_dD) for fixed shape plus a 1-D profile search. That separability is
what makes 10-20 dimensional networks estimable on a laptop.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from scipy import optimize

from . import linear
from .baseline import Baseline, ConstantBaseline
from .basis import Basis, make_basis
from .univariate import default_shape_bounds

__all__ = ["MultiHawkesModel", "MultiFit", "fit_multivariate", "split_by_mark"]


def split_by_mark(times, marks, D):
    t = np.asarray(times, dtype=float)
    m = np.asarray(marks, dtype=int)
    order = np.argsort(t, kind="stable")
    t, m = t[order], m[order]
    return [t[m == d] for d in range(D)]


@dataclass
class MultiHawkesModel:
    """theta[d, e, k]: weight of basis k for source e on target d; bases[d] = kernel shape of target d."""
    baselines: list
    mu: list
    bases: list
    theta: np.ndarray
    names: list = field(default_factory=list)

    @property
    def D(self) -> int:
        return self.theta.shape[0]

    @property
    def branching_matrix(self) -> np.ndarray:
        return self.theta.sum(axis=2)

    @property
    def spectral_radius(self) -> float:
        return float(np.max(np.abs(np.linalg.eigvals(self.branching_matrix))))

    def stationary_rates(self) -> np.ndarray:
        mu = np.array([float(np.mean(m)) for m in self.mu])
        G = self.branching_matrix
        if self.spectral_radius >= 1:
            return np.full(self.D, np.inf)
        return np.linalg.solve(np.eye(self.D) - G, mu)

    def intensity(self, per_type, grid) -> np.ndarray:
        """(len(grid), D) intensities given a list of per-type sorted event arrays."""
        grid = np.asarray(grid, dtype=float)
        out = np.zeros((grid.size, self.D))
        for d in range(self.D):
            lam = self.baselines[d].rate(grid, self.mu[d])
            for e in range(self.D):
                if per_type[e].size and np.any(self.theta[d, e] > 0):
                    lam = lam + self.bases[d].sums(per_type[e], grid) @ self.theta[d, e]
            out[:, d] = lam
        return out

    def compensator(self, per_type, query, d, T0=0.0) -> np.ndarray:
        q = np.asarray(query, dtype=float)
        val = self.baselines[d].cumulative(q, T0) @ self.mu[d]
        for e in range(self.D):
            if per_type[e].size and np.any(self.theta[d, e] > 0):
                val = val + self.bases[d].cumulative(per_type[e], q, T0) @ self.theta[d, e]
        return val

    def loglik_target(self, per_type, d, T1, T0=0.0) -> float:
        X, c = _design_target(per_type, d, T0, T1, self.baselines[d], self.bases[d])
        th = np.concatenate([self.mu[d], self.theta[d].ravel()])
        return linear.loglik_linear(th, X, c)

    def loglik(self, per_type, T1, T0=0.0) -> float:
        return float(sum(self.loglik_target(per_type, d, T1, T0) for d in range(self.D)))

    def loglik_blocks(self, per_type, edges) -> np.ndarray:
        """(n_blocks,) log-likelihood contribution of each block, summed over targets."""
        edges = np.asarray(edges, dtype=float)
        T0 = edges[0]
        total = np.zeros(edges.size - 1)
        for d in range(self.D):
            td = per_type[d]
            sc = td[(td >= T0) & (td < edges[-1])]
            lam = self.intensity(per_type, sc)[:, d] if sc.size else np.zeros(0)
            comp = self.compensator(per_type, edges, d, T0)
            idx = np.searchsorted(edges, sc, side="right") - 1
            total += np.bincount(idx, weights=np.log(lam), minlength=edges.size - 1) - np.diff(comp)
        return total

    def to_dict(self) -> dict:
        return {"names": self.names, "mu": [m.tolist() for m in self.mu],
                "branching_matrix": self.branching_matrix.tolist(), "spectral_radius": self.spectral_radius,
                "shapes": [b.shape() for b in self.bases], "family": self.bases[0].family,
                "baselines": [b.to_dict() for b in self.baselines]}


def _design_target(per_type, d, T0, T1, baseline: Baseline, basis: Basis):
    td = per_type[d]
    sc = td[(td >= T0) & (td < T1)]
    cols = [baseline.features(sc)]
    cs = [baseline.exposure(T0, T1)]
    for e, te in enumerate(per_type):
        te = te[te < T1]
        if te.size:
            cols.append(basis.sums(te, sc))
            cs.append(basis.integrals(te, T0, T1))
        else:
            cols.append(np.zeros((sc.size, basis.n_basis)))
            cs.append(np.zeros(basis.n_basis))
    return np.hstack(cols), np.concatenate(cs)


@dataclass
class MultiFit:
    model: MultiHawkesModel
    T0: float
    T1: float
    n_events: np.ndarray
    loglik_by_target: np.ndarray
    n_params: int
    converged: bool
    se_theta: np.ndarray            # same shape as theta (NaN on bounds)
    info: dict = field(default_factory=dict)

    @property
    def loglik(self) -> float:
        return float(self.loglik_by_target.sum())

    @property
    def aic(self) -> float:
        return 2 * self.n_params - 2 * self.loglik

    @property
    def bic(self) -> float:
        return self.n_params * math.log(max(int(self.n_events.sum()), 1)) - 2 * self.loglik

    def summary(self) -> dict:
        m = self.model
        return {"names": m.names, "family": m.bases[0].family, "T0": self.T0, "T1": self.T1,
                "n_events": self.n_events.tolist(), "loglik": self.loglik,
                "loglik_by_target": self.loglik_by_target.tolist(), "n_params": self.n_params, "aic": self.aic,
                "bic": self.bic, "converged": self.converged, "mu": [x.tolist() for x in m.mu],
                "branching_matrix": m.branching_matrix.tolist(), "spectral_radius": m.spectral_radius,
                "se_branching": np.sqrt(np.nansum(self.se_theta ** 2, axis=2)).tolist(),
                "shapes": [b.shape() for b in m.bases]}


def fit_multivariate(per_type, T1: float, T0: float = 0.0, family: str = "exponential",
                     baselines: list | Baseline | None = None, shape: dict | list | None = None,
                     decay: str = "per_target", shape_bounds: dict | None = None, n_grid: int = 20,
                     fixed_zero: np.ndarray | None = None, penalty: float | np.ndarray | None = None,
                     names: list | None = None, history_included: bool = True) -> MultiFit:
    """Fit a D-dimensional Hawkes process.

    per_type : list of D sorted arrays of event times (events before T0 act as history).
    family   : "exponential" (decay optimised), "sum_exponential" (shape={"betas": [...]}) or "histogram".
    decay    : "per_target" (one decay per target, D independent 1-D searches), "shared" (one global decay)
               or "fixed" (use ``shape``).
    fixed_zero : optional (D, D) boolean mask of excitations forced to zero (restricted model for LR tests).
    penalty  : optional L1 penalty on the excitation weights (scalar or (D, D)); 0 on baselines.
    """
    D = len(per_type)
    per_type = [np.sort(np.asarray(x, dtype=float)) for x in per_type]
    if baselines is None:
        baselines = [ConstantBaseline() for _ in range(D)]
    elif isinstance(baselines, Baseline):
        baselines = [baselines for _ in range(D)]
    names = names or [f"type{d}" for d in range(D)]
    pooled = np.sort(np.concatenate([x[(x >= T0) & (x < T1)] for x in per_type]))

    def target_fit(d, shape_d):
        basis = make_basis(family, shape_d)
        X, c = _design_target(per_type, d, T0, T1, baselines[d], basis)
        B = baselines[d].n_params
        K = basis.n_basis
        fz = np.zeros(B + D * K, bool)
        if fixed_zero is not None:
            for e in range(D):
                if fixed_zero[d, e]:
                    fz[B + e * K: B + (e + 1) * K] = True
        pen = None
        if penalty is not None:
            P = np.broadcast_to(np.asarray(penalty, dtype=float), (D, D))
            pen = np.concatenate([np.zeros(B), np.repeat(P[d], K)])
        lf = linear.maximize(X, c, fixed_zero=fz, penalty=pen)
        if pen is not None:      # report the unpenalised log-likelihood of the penalised estimate
            lf.loglik = linear.loglik_linear(lf.theta, X, c)
        return basis, lf

    info: dict = {"decay": decay}
    shapes: list = [None] * D
    if family == "exponential" and decay != "fixed":
        lo, hi = (shape_bounds or default_shape_bounds(pooled, T0, T1, "exponential"))["beta"]
        grid = np.exp(np.linspace(math.log(lo), math.log(hi), n_grid))
        prof = np.array([[target_fit(d, {"beta": b})[1].loglik for b in grid] for d in range(D)])
        info["profile"] = {"beta": grid.tolist(), "loglik": prof.tolist()}
        if decay == "shared":
            tot = prof.sum(axis=0)
            k = int(np.argmax(tot))
            a, bnd = math.log(grid[max(k - 1, 0)]), math.log(grid[min(k + 1, n_grid - 1)])
            res = optimize.minimize_scalar(
                lambda lb: -sum(target_fit(d, {"beta": math.exp(lb)})[1].loglik for d in range(D)),
                bounds=(a, bnd), method="bounded", options={"xatol": 1e-6})
            b = math.exp(res.x) if -res.fun >= tot[k] else grid[k]
            shapes = [{"beta": b} for _ in range(D)]
        else:
            for d in range(D):
                k = int(np.argmax(prof[d]))
                a, bnd = math.log(grid[max(k - 1, 0)]), math.log(grid[min(k + 1, n_grid - 1)])
                res = optimize.minimize_scalar(lambda lb: -target_fit(d, {"beta": math.exp(lb)})[1].loglik,
                                               bounds=(a, bnd), method="bounded", options={"xatol": 1e-6})
                shapes[d] = {"beta": math.exp(res.x) if -res.fun >= prof[d, k] else grid[k]}
    else:
        if shape is None:
            raise ValueError("shape is required for this family / decay option")
        shapes = list(shape) if isinstance(shape, (list, tuple)) else [shape for _ in range(D)]

    bases, mus, lls, conv = [], [], [], []
    thetas = None
    ses = None
    n_shape = 0
    for d in range(D):
        basis, lf = target_fit(d, shapes[d])
        B, K = baselines[d].n_params, basis.n_basis
        if thetas is None:
            thetas = np.zeros((D, D, K))
            ses = np.full((D, D, K), np.nan)
        mus.append(lf.theta[:B])
        thetas[d] = lf.theta[B:].reshape(D, K)
        se = lf.standard_errors()
        ses[d] = se[B:].reshape(D, K)
        bases.append(basis)
        lls.append(lf.loglik)
        conv.append(lf.converged)
    if family == "exponential" and decay == "per_target":
        n_shape = D
    elif family == "exponential" and decay == "shared":
        n_shape = 1
    n_free_theta = thetas.size - (0 if fixed_zero is None else int(np.asarray(fixed_zero).sum()) * thetas.shape[2])
    n_params = sum(b.n_params for b in baselines) + n_free_theta + n_shape
    model = MultiHawkesModel(baselines, mus, bases, thetas, names)
    n_events = np.array([int(((x >= T0) & (x < T1)).sum()) for x in per_type])
    return MultiFit(model, T0, T1, n_events, np.array(lls), n_params, all(conv), ses, info)
