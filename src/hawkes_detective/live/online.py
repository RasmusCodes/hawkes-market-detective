"""Streaming Hawkes intensity in O(K) per event, with live diagnostics and exact simulation (tutorial chapter 10).

Kernel: a sum of K exponentials, phi(u) = sum_k theta_k beta_k e^{-beta_k u} (K = 1 is the exponential kernel
alpha beta e^{-beta u}, theta = alpha). With a constant baseline mu, the intensity just before time t (left limit:
an event at t does not count at t itself, the convention of the batch code) is

    lambda(t-) = mu + sum_k theta_k beta_k S_k(t-),          S_k(t-) = sum_{t_j < t} e^{-beta_k (t - t_j)}.

Only the K numbers S_k have to be remembered. Between events they decay,

    S_k(t-) = S_k(s+) e^{-beta_k (t - s)}        (no events in (s, t)),

and an event at s adds one, S_k(s+) = S_k(s-) + 1. The cost per event is O(K) whatever the length of the history:
the recursion behind the O(n) likelihood of eq. 3.4, run forward in time.

Integrating the decaying excitation gives the compensator over an event-free stretch:

    Lambda(s, t) = mu (t - s) + sum_k theta_k S_k(s+) (1 - e^{-beta_k (t - s)}).

Two live diagnostics follow at no extra cost:
  * time-rescaled gaps xi_i = Lambda(t_{i-1}, t_i), i.i.d. Exp(1) when the model is right (chapter 8);
  * the prequential log-likelihood: each event adds log lambda(t_i-) and each stretch of time subtracts Lambda,
    with parameters fixed before the events arrive. Summed over blocks and compared with a Poisson model, it is
    the out-of-sample test of chapter 8, run continuously.

Ties: several events at the same instant do not excite each other (left limits), exactly as in the batch code.
Late events (older than the state's clock) are folded into S exactly for every later time; their own intensity
is not defined and they are counted separately.

Exact simulation (Dassios & Zhao 2013). Just after an event, each kernel component k carries the excitation
E_k = theta_k beta_k S_k(s+), which decays as E_k e^{-beta_k u}. The waiting time until it produces an event solves
E_k (1 - e^{-beta_k W}) / beta_k = -log U with U ~ U(0, 1):

    W_k = -log(1 + beta_k log(U) / E_k) / beta_k     if 1 + beta_k log(U) / E_k > 0, else infinity (it dies out).

The baseline gives an Exp(mu) waiting time. These sources are independent Poisson processes until the next
event, so the next event comes after the smallest of the K + 1 waiting times: no thinning, nothing rejected.
"""
from __future__ import annotations

import math

import numpy as np

__all__ = ["OnlineHawkes", "next_event_time", "simulate_online"]


class OnlineHawkes:
    """O(K) streaming state of a Hawkes process with a sum-of-exponentials kernel and a constant baseline."""

    def __init__(self, mu: float, theta, betas):
        self.mu = float(mu)
        self.theta = np.atleast_1d(np.asarray(theta, dtype=float)).copy()
        self.betas = np.atleast_1d(np.asarray(betas, dtype=float)).copy()
        if self.theta.shape != self.betas.shape:
            raise ValueError("theta and betas must have the same length")
        if self.mu < 0 or np.any(self.theta < 0) or np.any(self.betas <= 0):
            raise ValueError("need mu >= 0, theta >= 0, beta > 0")
        self.jump = self.theta * self.betas          # intensity added by one event, per component
        self.tau: float | None = None                # clock of the state
        self.s_minus = np.zeros_like(self.betas)     # S_k(tau-): events strictly before tau
        self.n_at_tau = 0                            # events exactly at tau
        self.start: float | None = None
        self.compensator = 0.0                       # Lambda(start, tau)
        self.n_events = 0
        self.n_late = 0

    # -------------------------------------------------------------------------------------------- set-up
    @classmethod
    def from_model(cls, model) -> "OnlineHawkes":
        """From a fitted univariate.HawkesModel with a constant baseline and an exponential-type kernel."""
        from ..baseline import ConstantBaseline
        from ..basis import ExpBasis, SumExpBasis
        if not isinstance(model.baseline, ConstantBaseline):
            raise TypeError("the online state needs a constant baseline")
        b = model.basis
        if b is None:
            return cls(float(model.mu[0]), [0.0], [1.0])
        if isinstance(b, ExpBasis):
            return cls(float(model.mu[0]), model.theta, [b.beta])
        if isinstance(b, SumExpBasis):
            return cls(float(model.mu[0]), model.theta, b.betas)
        raise TypeError("the online state needs an exponential or sum-of-exponentials kernel")

    def start_at(self, t: float, history=()) -> "OnlineHawkes":
        """Anchor the clock at t; ``history`` holds past event times (<= t) that still excite the process."""
        h = np.asarray(history, dtype=float)
        if h.size and float(h.max()) > t:
            raise ValueError("history contains events after the start time")
        before = h[h < t]
        s = np.zeros_like(self.betas)
        for lo in range(0, before.size, 200_000):          # chunks keep the (n, K) matrix small
            s += np.exp(-np.outer(t - before[lo:lo + 200_000], self.betas)).sum(axis=0)
        self.s_minus = s
        self.n_at_tau = int(np.sum(h == t))
        self.tau = float(t)
        self.start = float(t)
        self.compensator = 0.0
        return self

    # ------------------------------------------------------------------------------------------- queries
    @property
    def branching_ratio(self) -> float:
        return float(self.theta.sum())

    def _s_at(self, t: float) -> np.ndarray:
        if self.tau is None:
            return np.zeros_like(self.betas)
        dt = t - self.tau
        if dt < 0:
            raise ValueError(f"query time {t} is before the state's clock {self.tau}")
        if dt == 0:
            return self.s_minus
        return (self.s_minus + self.n_at_tau) * np.exp(-self.betas * dt)

    def excitation(self, t: float) -> float:
        return float(self.jump @ self._s_at(t))

    def intensity(self, t: float) -> float:
        """lambda(t-), for any t at or after the state's clock."""
        return self.mu + self.excitation(t)

    def excitation_after(self) -> np.ndarray:
        """Per-component excitation just after the state's clock (includes events at tau)."""
        return self.jump * (self.s_minus + self.n_at_tau)

    # ------------------------------------------------------------------------------------------- updates
    def advance(self, t: float) -> float:
        """Move the clock to t (no events in (tau, t)); returns Lambda(tau, t) and adds it to the compensator."""
        if self.tau is None:
            self.tau = self.start = float(t)
            return 0.0
        dt = t - self.tau
        if dt < 0:
            raise ValueError(f"time went backwards: {t} < {self.tau}")
        if dt == 0:
            return 0.0
        s_plus = self.s_minus + self.n_at_tau
        x = -self.betas * dt
        grow = -np.expm1(x)                                   # 1 - e^{-beta dt}, accurate for small dt
        inc = self.mu * dt + float(self.theta @ (s_plus * grow))
        self.s_minus = s_plus * np.exp(x)
        self.n_at_tau = 0
        self.tau = float(t)
        self.compensator += inc
        return inc

    def update(self, t: float) -> tuple[float, float]:
        """Register an event at t. Returns (lambda(t-), Lambda(previous clock, t)).

        A late event (t before the clock) is folded in exactly for all later times; (nan, nan) is returned."""
        if self.tau is not None and t < self.tau:
            age = self.tau - t
            self.s_minus = self.s_minus + np.exp(-self.betas * age)
            self.compensator += float(self.theta @ (-np.expm1(-self.betas * age)))
            self.n_late += 1
            self.n_events += 1
            return math.nan, math.nan
        inc = self.advance(t)
        lam = self.intensity(t)
        self.n_at_tau += 1
        self.n_events += 1
        return lam, inc

    def mean_rate(self) -> float:
        """Stationary rate mu / (1 - n); infinite when the branching ratio is at least one."""
        n = self.branching_ratio
        return self.mu / (1.0 - n) if n < 1 else math.inf


def next_event_time(state: OnlineHawkes, rng: np.random.Generator) -> float:
    """Exact time of the next event after the state's clock (Dassios & Zhao 2013). Uses K + 1 uniforms."""
    if state.tau is None:
        raise ValueError("anchor the state first (start_at)")
    wait = rng.exponential(1.0 / state.mu) if state.mu > 0 else math.inf
    ex = state.excitation_after()
    for k in range(ex.size):
        u = 1.0 - rng.random()                               # in (0, 1]
        if ex[k] <= 0:
            continue
        d = 1.0 + state.betas[k] * math.log(u) / ex[k]
        if d > 0:
            wait = min(wait, -math.log(d) / state.betas[k])
    return state.tau + wait


def simulate_online(mu: float, theta, betas, T: float, rng: np.random.Generator, t0: float = 0.0,
                    max_events: int = 5_000_000) -> np.ndarray:
    """A whole path on [t0, t0 + T) with the exact event-by-event sampler (empty history at t0)."""
    st = OnlineHawkes(mu, theta, betas).start_at(t0)
    out = []
    while True:
        t = next_event_time(st, rng)
        if t >= t0 + T:
            break
        st.update(t)
        out.append(t)
        if len(out) >= max_events:
            raise RuntimeError("max_events reached: the process may be explosive (branching ratio >= 1)")
    return np.asarray(out)
