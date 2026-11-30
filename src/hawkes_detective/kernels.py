"""Excitation kernels phi(t) >= 0, t > 0.

Each kernel is written as  phi(t) = alpha * f(t)  where f is a probability density on (0, inf) and
alpha = integral_0^inf phi(t) dt is the kernel's *branching ratio* (mean number of direct offspring of an
event). This normalisation makes the branching interpretation explicit and matches the convention of the
`tick` library (phi(t) = alpha * beta * exp(-beta t)).

    exponential   f(t) = beta exp(-beta t)                       mean lag 1/beta
    sum of exps   f(t) = sum_k w_k beta_k exp(-beta_k t)          (w_k >= 0, sum w_k = 1)
    power law     f(t) = theta c^theta / (t + c)^(1+theta)        Lomax / Omori; mean lag c/(theta-1) if theta>1
    histogram     f(t) = sum_b h_b 1[t in bin b] / width_b        non-parametric, sum h_b = 1

For each kernel we provide the density, its integral F(t) = integral_0^t f (needed by the compensator), a
sampler for the offspring delays (needed by the branching simulation) and the mean lag.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

__all__ = ["ExpKernel", "SumExpKernel", "PowerLawKernel", "HistogramKernel", "kernel_from_dict"]


class Kernel:
    alpha: float

    def density(self, t):
        raise NotImplementedError

    def cdf(self, t):
        raise NotImplementedError

    def phi(self, t):
        """Kernel value phi(t) = alpha f(t); zero for t <= 0."""
        t = np.asarray(t, dtype=float)
        return self.alpha * self.density(t)

    def integral(self, t):
        """Phi(t) = integral_0^t phi = alpha F(t); zero for t <= 0."""
        return self.alpha * self.cdf(t)

    def sample_delays(self, rng: np.random.Generator, size: int) -> np.ndarray:
        raise NotImplementedError

    def mean_lag(self) -> float:
        raise NotImplementedError

    def to_dict(self) -> dict:
        raise NotImplementedError


@dataclass
class ExpKernel(Kernel):
    alpha: float
    beta: float

    def density(self, t):
        t = np.asarray(t, dtype=float)
        return np.where(t > 0, self.beta * np.exp(-self.beta * np.clip(t, 0, None)), 0.0)

    def cdf(self, t):
        t = np.asarray(t, dtype=float)
        return np.where(t > 0, -np.expm1(-self.beta * np.clip(t, 0, None)), 0.0)

    def sample_delays(self, rng, size):
        return rng.exponential(1.0 / self.beta, size)

    def mean_lag(self):
        return 1.0 / self.beta

    def to_dict(self):
        return {"family": "exponential", "alpha": self.alpha, "beta": self.beta}


@dataclass
class SumExpKernel(Kernel):
    alpha: float
    weights: np.ndarray   # sum to one
    betas: np.ndarray

    def __post_init__(self):
        self.weights = np.asarray(self.weights, dtype=float)
        self.betas = np.asarray(self.betas, dtype=float)
        s = self.weights.sum()
        if s > 0:
            self.weights = self.weights / s

    def density(self, t):
        t = np.asarray(t, dtype=float)
        tt = np.clip(t, 0, None)[..., None]
        val = (self.weights * self.betas * np.exp(-self.betas * tt)).sum(-1)
        return np.where(t > 0, val, 0.0)

    def cdf(self, t):
        t = np.asarray(t, dtype=float)
        tt = np.clip(t, 0, None)[..., None]
        val = (self.weights * -np.expm1(-self.betas * tt)).sum(-1)
        return np.where(t > 0, val, 0.0)

    def sample_delays(self, rng, size):
        comp = rng.choice(self.weights.size, size=size, p=self.weights)
        return rng.exponential(1.0 / self.betas[comp])

    def mean_lag(self):
        return float((self.weights / self.betas).sum())

    def to_dict(self):
        return {"family": "sum_exponential", "alpha": self.alpha, "weights": self.weights.tolist(),
                "betas": self.betas.tolist()}


@dataclass
class PowerLawKernel(Kernel):
    """Lomax (Pareto type II) density: f(t) = theta c^theta (t + c)^-(1+theta)."""
    alpha: float
    c: float
    theta: float

    def density(self, t):
        t = np.asarray(t, dtype=float)
        tt = np.clip(t, 0, None)
        return np.where(t > 0, self.theta * self.c ** self.theta * (tt + self.c) ** (-1.0 - self.theta), 0.0)

    def cdf(self, t):
        t = np.asarray(t, dtype=float)
        tt = np.clip(t, 0, None)
        # 1 - (c / (t + c))^theta, written with expm1/log1p for accuracy at small t
        return np.where(t > 0, -np.expm1(-self.theta * np.log1p(tt / self.c)), 0.0)

    def sample_delays(self, rng, size):
        # inverse CDF: u = (c/(t+c))^theta  =>  t = c (u^(-1/theta) - 1)
        u = rng.random(size)
        return self.c * np.expm1(-np.log(u) / self.theta)

    def mean_lag(self):
        return self.c / (self.theta - 1.0) if self.theta > 1 else float("inf")

    def to_dict(self):
        return {"family": "power_law", "alpha": self.alpha, "c": self.c, "theta": self.theta}


@dataclass
class HistogramKernel(Kernel):
    alpha: float
    edges: np.ndarray     # bin edges, edges[0] >= 0
    masses: np.ndarray    # mass per bin, sums to one

    def __post_init__(self):
        self.edges = np.asarray(self.edges, dtype=float)
        self.masses = np.asarray(self.masses, dtype=float)
        s = self.masses.sum()
        if s > 0:
            self.masses = self.masses / s

    def density(self, t):
        t = np.asarray(t, dtype=float)
        widths = np.diff(self.edges)
        idx = np.searchsorted(self.edges, t, side="right") - 1
        ok = (idx >= 0) & (idx < widths.size) & (t > 0)
        out = np.zeros(t.shape)
        out[ok] = self.masses[idx[ok]] / widths[idx[ok]]
        return out

    def cdf(self, t):
        t = np.asarray(t, dtype=float)
        widths = np.diff(self.edges)
        cum = np.concatenate([[0.0], np.cumsum(self.masses)])
        idx = np.clip(np.searchsorted(self.edges, t, side="right") - 1, 0, widths.size - 1)
        frac = np.clip((t - self.edges[idx]) / widths[idx], 0, 1)
        val = cum[idx] + frac * self.masses[idx]
        val = np.where(t >= self.edges[-1], 1.0, val)
        return np.where(t > self.edges[0], val, 0.0)

    def sample_delays(self, rng, size):
        b = rng.choice(self.masses.size, size=size, p=self.masses)
        return self.edges[b] + rng.random(size) * np.diff(self.edges)[b]

    def mean_lag(self):
        mids = 0.5 * (self.edges[1:] + self.edges[:-1])
        return float((self.masses * mids).sum())

    def to_dict(self):
        return {"family": "histogram", "alpha": self.alpha, "edges": self.edges.tolist(),
                "masses": self.masses.tolist()}


def kernel_from_dict(d: dict) -> Kernel:
    fam = d["family"]
    if fam == "exponential":
        return ExpKernel(d["alpha"], d["beta"])
    if fam == "sum_exponential":
        return SumExpKernel(d["alpha"], d["weights"], d["betas"])
    if fam == "power_law":
        return PowerLawKernel(d["alpha"], d["c"], d["theta"])
    if fam == "histogram":
        return HistogramKernel(d["alpha"], d["edges"], d["masses"])
    raise ValueError(f"unknown kernel family {fam!r}")
