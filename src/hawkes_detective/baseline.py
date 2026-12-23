"""Baseline (immigrant) intensities mu(t) that are linear in non-negative parameters.

* ``ConstantBaseline``   mu(t) = mu
* ``PiecewiseBaseline``  mu(t) = mu_k for t in bin k; bins may repeat with a period (an intraday profile
  that repeats every trading day, or a weekly profile).

Each baseline exposes features(t) (one column per parameter), exposure(T0, T1) = integral of each column
over [T0, T1], and cumulative(t, T0) = integral from T0 to t (for the compensator / time-rescaling).

Getting the baseline right is not cosmetic. A Hawkes model with a *constant* baseline fitted to data whose
background rate varies (the intraday U-shape of trading, earnings seasons, recessions) attributes the slow
variation to self-excitation and overstates the branching ratio. Experiments HMD-X1-BASELINE (real trades),
HMD-X1-BASELINE-DAYS (seven days) and HMD-S2-BASELINE (synthetic, known answer) measure this.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

__all__ = ["ConstantBaseline", "PiecewiseBaseline", "baseline_from_dict"]


class Baseline:
    n_params: int

    def features(self, t) -> np.ndarray:
        raise NotImplementedError

    def cumulative(self, t, T0: float = 0.0) -> np.ndarray:
        raise NotImplementedError

    def exposure(self, T0: float, T1: float) -> np.ndarray:
        return self.cumulative(np.array([T1]), T0)[0]

    def rate(self, t, mu) -> np.ndarray:
        return self.features(t) @ np.asarray(mu, dtype=float)

    def labels(self) -> list[str]:
        raise NotImplementedError

    def to_dict(self) -> dict:
        raise NotImplementedError


class ConstantBaseline(Baseline):
    n_params = 1

    def features(self, t):
        t = np.asarray(t, dtype=float)
        return np.ones((t.size, 1))

    def cumulative(self, t, T0=0.0):
        t = np.asarray(t, dtype=float)
        return np.clip(t - T0, 0, None).reshape(-1, 1)

    def labels(self):
        return ["mu"]

    def to_dict(self):
        return {"type": "constant"}


@dataclass
class PiecewiseBaseline(Baseline):
    """Piecewise-constant baseline on ``edges`` (which must start at 0); repeats every ``period`` if given."""
    edges: np.ndarray
    period: float | None = None

    def __post_init__(self):
        self.edges = np.asarray(self.edges, dtype=float)
        if self.edges[0] != 0:
            raise ValueError("edges must start at 0")
        if self.period is not None and not np.isclose(self.edges[-1], self.period):
            raise ValueError("for a periodic baseline the last edge must equal the period")
        self.n_params = self.edges.size - 1

    def _phase(self, t):
        t = np.asarray(t, dtype=float)
        if self.period is None:
            return np.zeros_like(t), t
        k = np.floor(t / self.period)
        return k, t - k * self.period

    def features(self, t):
        t = np.asarray(t, dtype=float)
        _, ph = self._phase(t)
        idx = np.clip(np.searchsorted(self.edges, ph, side="right") - 1, 0, self.n_params - 1)
        out = np.zeros((t.size, self.n_params))
        out[np.arange(t.size), idx] = 1.0
        return out

    def _cum_from_zero(self, t):
        t = np.asarray(t, dtype=float)
        lo, hi = self.edges[:-1], self.edges[1:]
        w = hi - lo
        k, ph = self._phase(t)
        partial = np.clip(ph[:, None] - lo[None, :], 0, None)
        partial = np.minimum(partial, w[None, :])
        return k[:, None] * w[None, :] + partial

    def cumulative(self, t, T0=0.0):
        t = np.asarray(t, dtype=float)
        tt = np.maximum(t, T0)
        return self._cum_from_zero(tt) - self._cum_from_zero(np.array([T0]))

    def labels(self):
        return [f"mu[{a:g},{b:g})" for a, b in zip(self.edges[:-1], self.edges[1:])]

    def to_dict(self):
        return {"type": "piecewise", "edges": self.edges.tolist(), "period": self.period}


def baseline_from_dict(d: dict) -> Baseline:
    if d["type"] == "constant":
        return ConstantBaseline()
    if d["type"] == "piecewise":
        return PiecewiseBaseline(np.asarray(d["edges"]), d.get("period"))
    raise ValueError(d)
