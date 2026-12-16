"""Kernel bases: the features that make a Hawkes intensity linear in its excitation weights.

For fixed shape parameters (a decay rate, a power-law exponent, histogram bin edges) a kernel family is a set
of K basis densities g_1..g_K with integrals G_k, and the self-exciting part of the intensity is

    sum_k theta_k * sum_{t_j < t} g_k(t - t_j).

Each basis computes, for sorted event times t_j and query times q:

    sums(t, q)               ->  (m, K)   sum_{t_j < q} g_k(q - t_j)                      (intensity features)
    integrals(t, T0, T1)     ->  (K,)     sum_j [G_k(T1 - t_j) - G_k(T0 - t_j)]            (exposure on [T0, T1])
    cumulative(t, q, T0)     ->  (m, K)   sum_{t_j < q} [G_k(q - t_j) - G_k(T0 - t_j)]     (compensator from T0)

with G_k(x) = 0 for x <= 0. Events before T0 ("history") excite the window but are not scored.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .decay import decay_sums
from .kernels import ExpKernel, HistogramKernel, PowerLawKernel, SumExpKernel

__all__ = ["ExpBasis", "SumExpBasis", "PowerLawBasis", "HistogramBasis", "make_basis"]


def _sorted(t):
    t = np.asarray(t, dtype=float)
    return t


class Basis:
    n_basis: int
    family: str

    def sums(self, t, q):
        raise NotImplementedError

    def integrals(self, t, T0, T1):
        raise NotImplementedError

    def cumulative(self, t, q, T0):
        raise NotImplementedError

    def kernel(self, theta):
        raise NotImplementedError

    def shape(self) -> dict:
        raise NotImplementedError


@dataclass
class ExpBasis(Basis):
    beta: float
    family = "exponential"
    n_basis = 1

    def sums(self, t, q):
        t = _sorted(t)
        return (self.beta * decay_sums(t, q, self.beta)).reshape(-1, 1)

    def integrals(self, t, T0, T1):
        t = _sorted(t)
        t = t[t < T1]
        a = np.exp(-self.beta * np.clip(T0 - t, 0, None))       # = 1 - G(T0 - t) for t < T0, 1 otherwise
        b = np.exp(-self.beta * (T1 - t))
        return np.array([np.sum(a - b)])

    def cumulative(self, t, q, T0):
        t = _sorted(t)
        q = np.asarray(q, dtype=float)
        n_before_q = np.searchsorted(t, q, side="left")
        n_before_T0 = np.searchsorted(t, T0, side="left")
        s_q = decay_sums(t, q, self.beta)
        s_T0 = decay_sums(t, np.array([T0]), self.beta)[0]
        # events in [T0, q): 1 - e^{-beta(q-t)} ; events < T0: e^{-beta(T0-t)} - e^{-beta(q-t)}
        val = (n_before_q - n_before_T0) + s_T0 - s_q
        return np.clip(val, 0, None).reshape(-1, 1)

    def kernel(self, theta):
        return ExpKernel(float(np.sum(theta)), self.beta)

    def shape(self):
        return {"beta": self.beta}


@dataclass
class SumExpBasis(Basis):
    """Several exponentials with fixed decays: a flexible multi-scale kernel, linear in its K weights."""
    betas: np.ndarray
    family = "sum_exponential"

    def __post_init__(self):
        self.betas = np.asarray(self.betas, dtype=float)
        self.n_basis = self.betas.size

    def sums(self, t, q):
        return np.column_stack([ExpBasis(b).sums(t, q)[:, 0] for b in self.betas])

    def integrals(self, t, T0, T1):
        return np.concatenate([ExpBasis(b).integrals(t, T0, T1) for b in self.betas])

    def cumulative(self, t, q, T0):
        return np.column_stack([ExpBasis(b).cumulative(t, q, T0)[:, 0] for b in self.betas])

    def kernel(self, theta):
        theta = np.asarray(theta, dtype=float)
        a = float(theta.sum())
        w = theta / a if a > 0 else np.full(theta.size, 1.0 / theta.size)
        return SumExpKernel(a, w, self.betas)

    def shape(self):
        return {"betas": self.betas.tolist()}


def _offset_sums(t, q, func, max_lag):
    """sum_{t_j < q, q - t_j < max_lag} func(q - t_j), vectorised over q by walking back one event at a time.

    Cost O(m * K) where K = largest number of events inside a max_lag window. Exact when max_lag = inf.
    """
    t = np.asarray(t, dtype=float)
    q = np.asarray(q, dtype=float)
    out = np.zeros(q.size)
    if t.size == 0 or q.size == 0:
        return out
    hi = np.searchsorted(t, q, side="left")                       # events strictly before q: indices < hi
    lo = np.searchsorted(t, q - max_lag, side="right") if np.isfinite(max_lag) else np.zeros(q.size, int)
    count = hi - lo
    # sort queries by how many events they look back over, so that "queries with count >= k" is a prefix
    order = np.argsort(-count, kind="stable")
    cnt_sorted = count[order]
    hi_sorted = hi[order]
    q_sorted = q[order]
    acc = np.zeros(q.size)
    kmax = int(cnt_sorted[0]) if cnt_sorted.size else 0
    # number of queries with count >= k, for every k, from one searchsorted on the descending counts
    n_ge = np.searchsorted(-cnt_sorted, -np.arange(1, kmax + 1), side="right")
    for k in range(1, kmax + 1):
        m = n_ge[k - 1]
        if m == 0:
            break
        j = hi_sorted[:m] - k
        acc[:m] += func(q_sorted[:m] - t[j])
    out[order] = acc
    return out


@dataclass
class PowerLawBasis(Basis):
    """Lomax / Omori density g(x) = theta c^theta (x + c)^-(1+theta); exact O(n K) sums with an optional cap."""
    c: float
    theta: float
    max_lag: float = np.inf
    family = "power_law"
    n_basis = 1

    def _g(self, x):
        return self.theta * self.c ** self.theta * (x + self.c) ** (-1.0 - self.theta)

    def _tail(self, x):
        # 1 - G(x) = (c / (x + c))^theta
        return np.exp(-self.theta * np.log1p(np.clip(x, 0, None) / self.c))

    def sums(self, t, q):
        return _offset_sums(t, q, self._g, self.max_lag).reshape(-1, 1)

    def integrals(self, t, T0, T1):
        t = np.asarray(t, dtype=float)
        t = t[t < T1]
        a = np.where(t < T0, self._tail(T0 - t), 1.0)
        b = self._tail(T1 - t)
        return np.array([np.sum(a - b)])

    def cumulative(self, t, q, T0):
        t = np.asarray(t, dtype=float)
        q = np.asarray(q, dtype=float)
        n_before_q = np.searchsorted(t, q, side="left")
        n_before_T0 = np.searchsorted(t, T0, side="left")
        tail_q = _offset_sums(t, q, self._tail, np.inf)           # sum_{t_j<q} (1 - G(q - t_j))
        hist = t[t < T0]
        tail_T0 = np.sum(self._tail(T0 - hist)) if hist.size else 0.0
        val = (n_before_q - n_before_T0) + tail_T0 - tail_q
        return np.clip(val, 0, None).reshape(-1, 1)

    def kernel(self, theta):
        return PowerLawKernel(float(np.sum(theta)), self.c, self.theta)

    def shape(self):
        return {"c": self.c, "theta": self.theta}


class PowerLawLaplace:
    """Power-law sums as a superposition of exponentials (tutorial chapter 3, 'Power laws as mixtures of exponentials').

    The Gamma-function identity  (x + c)^-(1+theta) = 1/Gamma(1+theta) * integral_0^inf s^theta e^{-s (x + c)} ds
    turns the Lomax density into a continuous mixture of exponential kernels:

        g(x) = theta c^theta / Gamma(1+theta) * integral s^theta e^{-s c} e^{-s x} ds.

    Substituting s = e^u and applying the trapezoidal rule on an even grid u_m (step h) gives
        g(x) ~= sum_m w_m(c, theta) e^{-s_m x},   w_m = theta c^theta / Gamma(1+theta) s_m^(theta+1) e^{-s_m c} h.
    The trapezoidal rule converges geometrically for such analytic integrands (error ~ e^{-2 pi (pi/2) / h},
    about 1e-9 at h = 0.5), so this is not a crude approximation. The payoff: the decay sums
    S_m(q) = sum_{t_j<q} e^{-s_m (q - t_j)} do not depend on (c, theta), so they are computed once with the
    fast O(n) routine, and every later likelihood evaluation is a matrix-vector product S @ w(c, theta).
    """

    def __init__(self, events, query, s_min: float, s_max: float, h: float = 0.3):
        self.u = np.arange(np.log(s_min), np.log(s_max) + h, h)
        self.s = np.exp(self.u)
        self.h = h
        ev = np.asarray(events, dtype=float)
        q = np.asarray(query, dtype=float)
        self.S = np.column_stack([decay_sums(ev, q, s) for s in self.s]) if q.size else np.zeros((0, self.s.size))

    def weights(self, c: float, theta: float) -> np.ndarray:
        from scipy.special import gammaln
        logw = (np.log(theta) + theta * np.log(c) - gammaln(1.0 + theta) + (theta + 1.0) * self.u
                - self.s * c + np.log(self.h))
        return np.exp(logw)

    def sums(self, c: float, theta: float) -> np.ndarray:
        return self.S @ self.weights(c, theta)

    def density(self, x, c: float, theta: float) -> np.ndarray:
        x = np.asarray(x, dtype=float)
        return np.exp(-np.outer(x, self.s)) @ self.weights(c, theta)


@dataclass
class HistogramBasis(Basis):
    """Piecewise-constant (non-parametric) kernel on bins [e_k, e_{k+1}); g_k = 1[x in bin k] / width_k."""
    edges: np.ndarray
    family = "histogram"

    def __post_init__(self):
        self.edges = np.asarray(self.edges, dtype=float)
        if self.edges[0] < 0:
            raise ValueError("edges must be non-negative")
        self.n_basis = self.edges.size - 1
        self.widths = np.diff(self.edges)

    def sums(self, t, q):
        t = np.asarray(t, dtype=float)
        q = np.asarray(q, dtype=float)
        out = np.zeros((q.size, self.n_basis))
        strict = np.searchsorted(t, q, side="left")
        for k in range(self.n_basis):
            lo, hi = self.edges[k], self.edges[k + 1]
            # lag in [lo, hi)  <=>  t_j in (q - hi, q - lo]; and t_j < q strictly
            n_hi = np.searchsorted(t, q - lo, side="right") if lo > 0 else strict
            n_lo = np.searchsorted(t, q - hi, side="right")
            out[:, k] = (np.minimum(n_hi, strict) - n_lo) / self.widths[k]
        return out

    def _cum_lag(self, t, q, csum):
        """sum_{t_j < q} min(max(q - t_j - lo_k, 0), w_k) / w_k for each bin k, via prefix sums of t."""
        out = np.zeros((q.size, self.n_basis))
        strict = np.searchsorted(t, q, side="left")
        for k in range(self.n_basis):
            lo, hi, w = self.edges[k], self.edges[k + 1], self.widths[k]
            # fully covered: lag >= hi  <=> t_j <= q - hi
            n_full = np.minimum(np.searchsorted(t, q - hi, side="right"), strict)
            # partial: lo < lag < hi <=> q - hi < t_j < q - lo
            n_part_hi = np.minimum(np.searchsorted(t, q - lo, side="left"), strict)
            n_part = np.clip(n_part_hi - n_full, 0, None)
            sum_t = csum[n_part_hi] - csum[n_full]
            partial = n_part * (q - lo) - sum_t
            out[:, k] = (n_full * w + partial) / w
        return out

    def integrals(self, t, T0, T1):
        t = np.asarray(t, dtype=float)
        t = t[t < T1]
        csum = np.concatenate([[0.0], np.cumsum(t)])
        a = self._cum_lag(t, np.array([T1]), csum)[0]
        b = self._cum_lag(t, np.array([T0]), csum)[0]
        return a - b

    def cumulative(self, t, q, T0):
        t = np.asarray(t, dtype=float)
        q = np.asarray(q, dtype=float)
        csum = np.concatenate([[0.0], np.cumsum(t)])
        a = self._cum_lag(t, q, csum)
        b = self._cum_lag(t, np.array([T0]), csum)[0]
        return np.clip(a - b[None, :], 0, None)

    def kernel(self, theta):
        theta = np.asarray(theta, dtype=float)
        a = float(theta.sum())
        m = theta / a if a > 0 else np.full(theta.size, 1.0 / theta.size)
        return HistogramKernel(a, self.edges, m)

    def shape(self):
        return {"edges": self.edges.tolist()}


def make_basis(family: str, shape: dict) -> Basis:
    if family == "exponential":
        return ExpBasis(float(shape["beta"]))
    if family == "sum_exponential":
        return SumExpBasis(np.asarray(shape["betas"], dtype=float))
    if family == "power_law":
        return PowerLawBasis(float(shape["c"]), float(shape["theta"]), float(shape.get("max_lag", np.inf)))
    if family == "histogram":
        return HistogramBasis(np.asarray(shape["edges"], dtype=float))
    raise ValueError(f"unknown family {family!r}")
