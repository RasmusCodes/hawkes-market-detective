"""Exact simulation of Poisson and Hawkes processes (tutorial chapter 5).

* ``simulate_poisson``          exponential inter-arrival times (inverse-CDF of the exponential).
* ``simulate_inhomogeneous``    Lewis-Shedler thinning: propose at a constant rate lam_max >= lambda(t),
                                keep a proposal with probability lambda(t) / lam_max.
* ``simulate_hawkes_thinning``  Ogata's modified thinning: after each event the intensity only decays
                                until the next event (for non-increasing kernels), so the current
                                intensity is a valid local upper bound. Returns the full proposal trace
                                (accepted and rejected points) for visualisation.
* ``simulate_hawkes_branching`` the cluster representation: immigrants arrive as a Poisson process; every
                                event has Poisson(alpha) children whose delays are drawn from the kernel's
                                density. Exact and fully vectorised per generation; also returns each
                                event's parent and generation (the "family tree").
* multivariate versions of both.

Edge effect: both methods start from an empty history at t = 0, so the first part of a simulated path is
below the stationary rate. Use ``burn_in`` to simulate on [-burn_in, T] and keep [0, T].
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .kernels import ExpKernel, HistogramKernel, Kernel

__all__ = [
    "simulate_poisson",
    "simulate_inhomogeneous",
    "simulate_hawkes_thinning",
    "simulate_hawkes_branching",
    "simulate_multivariate_branching",
    "simulate_multivariate_thinning",
    "BranchingSample",
]


def simulate_poisson(mu: float, T: float, rng: np.random.Generator) -> np.ndarray:
    """Homogeneous Poisson process on [0, T): cumulative sums of Exp(mu) gaps."""
    if mu <= 0:
        return np.empty(0)
    n_guess = int(mu * T + 10 * np.sqrt(mu * T) + 10)
    times = np.cumsum(rng.exponential(1.0 / mu, n_guess))
    while times[-1] < T:
        more = times[-1] + np.cumsum(rng.exponential(1.0 / mu, n_guess))
        times = np.concatenate([times, more])
    return times[times < T]


def simulate_inhomogeneous(rate_fn, lam_max: float, T: float, rng: np.random.Generator,
                           return_trace: bool = False):
    """Lewis-Shedler thinning for a deterministic rate function bounded by lam_max on [0, T)."""
    cand = simulate_poisson(lam_max, T, rng)
    lam = np.asarray(rate_fn(cand), dtype=float)
    if np.any(lam > lam_max * (1 + 1e-12)):
        raise ValueError("rate exceeds lam_max: thinning would be biased")
    u = rng.random(cand.size)
    keep = u * lam_max < lam
    if return_trace:
        return cand[keep], {"candidates": cand, "u": u, "lam": lam, "accepted": keep, "lam_max": lam_max}
    return cand[keep]


def simulate_hawkes_thinning(mu: float, kernel: Kernel, T: float, rng: np.random.Generator,
                             baseline_fn=None, baseline_max: float | None = None, return_trace: bool = False,
                             max_events: int = 2_000_000):
    """Ogata thinning for a univariate Hawkes process with a non-increasing kernel.

    With baseline_fn (a deterministic mu(t)), the bound uses baseline_max >= mu(t).
    For the exponential kernel the excitation is tracked with the O(1) recursion; for other kernels it
    is recomputed from the stored history (O(n) per proposal, fine for tutorial-sized paths).
    """
    is_exp = isinstance(kernel, ExpKernel)
    if isinstance(kernel, HistogramKernel):
        h = kernel.masses / np.diff(kernel.edges)
        if kernel.edges[0] > 0 or np.any(np.diff(h) > 0):
            raise ValueError("thinning needs a non-increasing kernel; use simulate_hawkes_branching")
    mu_max = baseline_max if baseline_fn is not None else mu
    if baseline_fn is not None and baseline_max is None:
        raise ValueError("baseline_max is required with baseline_fn")
    events: list[float] = []
    trace = {"t": [], "bound": [], "lam": [], "accepted": []} if return_trace else None
    t = 0.0
    excite = 0.0          # exponential kernel: excitation at time t (left limit), i.e. alpha beta S(t)
    tiny = np.finfo(float).tiny

    def excitation_at(s, right_limit=False):
        if is_exp:
            return excite * np.exp(-kernel.beta * (s - t))
        if not events:
            return 0.0
        lags = s - np.asarray(events)
        if right_limit:
            # just after s: an event at s itself adds its full jump phi(0+). (Writing s + 1e-15 instead fails
            # once s > ~9, where s + 1e-15 rounds back to s and the newest event's jump drops out of the bound.)
            lags = np.maximum(lags, tiny)
        return float(np.sum(kernel.phi(lags)))

    while True:
        # upper bound: intensity just after the last point (kernel non-increasing, so it can only decay)
        bound = mu_max + (excite if is_exp else excitation_at(t, right_limit=True))
        if bound <= 0:
            break
        w = rng.exponential(1.0 / bound)
        s = t + w
        if s >= T:
            break
        ex = excitation_at(s)
        base = baseline_fn(s) if baseline_fn is not None else mu
        lam = base + ex
        accept = rng.random() * bound <= lam
        if return_trace:
            trace["t"].append(s); trace["bound"].append(bound); trace["lam"].append(lam); trace["accepted"].append(bool(accept))
        if is_exp:
            excite = ex
        t = s
        if accept:
            events.append(s)
            if is_exp:
                excite += kernel.alpha * kernel.beta
            if len(events) >= max_events:
                raise RuntimeError("max_events reached: the process may be explosive (branching ratio >= 1)")
    out = np.asarray(events)
    if return_trace:
        return out, {k: np.asarray(v) for k, v in trace.items()}
    return out


@dataclass
class BranchingSample:
    times: np.ndarray        # sorted event times
    parent: np.ndarray       # index (into the sorted arrays) of the parent; -1 for immigrants
    generation: np.ndarray   # 0 for immigrants
    marks: np.ndarray | None = None

    @property
    def cluster_id(self) -> np.ndarray:
        cid = np.arange(self.times.size)
        # parents always precede children in time, so one pass in time order resolves the roots
        for i in range(self.times.size):
            p = self.parent[i]
            if p >= 0:
                cid[i] = cid[p]
        return cid


def simulate_hawkes_branching(mu: float, kernel: Kernel, T: float, rng: np.random.Generator,
                              baseline_fn=None, baseline_max: float | None = None, burn_in: float = 0.0,
                              max_events: int = 5_000_000) -> BranchingSample:
    """Cluster (branching) simulation. Requires branching ratio alpha < 1 for finite clusters."""
    if kernel.alpha >= 1:
        raise ValueError("branching simulation needs alpha < 1 (subcritical)")
    start = -burn_in
    span = T - start
    if baseline_fn is None:
        imm = start + simulate_poisson(mu, span, rng)
    else:
        imm = start + simulate_inhomogeneous(lambda s: baseline_fn(s + start), baseline_max, span, rng)
    times = [imm]
    parents = [np.full(imm.size, -1)]
    gens = [np.zeros(imm.size, int)]
    cur_t, cur_idx = imm, np.arange(imm.size)
    total = imm.size
    g = 0
    while cur_t.size:
        g += 1
        nchild = rng.poisson(kernel.alpha, cur_t.size)
        par = np.repeat(cur_idx, nchild)
        ct = np.repeat(cur_t, nchild) + kernel.sample_delays(rng, int(nchild.sum()))
        keep = ct < T
        ct, par = ct[keep], par[keep]
        idx = total + np.arange(ct.size)
        total += ct.size
        if total > max_events:
            raise RuntimeError("max_events exceeded")
        times.append(ct); parents.append(par); gens.append(np.full(ct.size, g))
        cur_t, cur_idx = ct, idx
    t_all = np.concatenate(times)
    p_all = np.concatenate(parents)
    g_all = np.concatenate(gens)
    order = np.argsort(t_all, kind="stable")
    rank = np.empty_like(order)
    rank[order] = np.arange(order.size)
    t_sorted = t_all[order]
    p_sorted = p_all[order]
    p_sorted = np.where(p_sorted >= 0, rank[np.clip(p_sorted, 0, None)], -1)
    g_sorted = g_all[order]
    keep = t_sorted >= 0
    # re-index after dropping the burn-in part; parents in the burn-in become -1 (history)
    new_index = np.cumsum(keep) - 1
    p_keep = p_sorted[keep]
    p_keep = np.where((p_keep >= 0) & keep[np.clip(p_keep, 0, None)], new_index[np.clip(p_keep, 0, None)], -1)
    return BranchingSample(t_sorted[keep], p_keep, g_sorted[keep])


def simulate_multivariate_branching(mu, alpha, beta, T: float, rng: np.random.Generator, burn_in: float = 0.0,
                                    max_events: int = 5_000_000) -> BranchingSample:
    """Multivariate exponential Hawkes by branching. alpha[d, e] = mean # of type-d children of a type-e event.

    beta may be a scalar, a (D,) vector (decay of the *target*), or a (D, D) matrix.
    """
    mu = np.asarray(mu, dtype=float)
    alpha = np.asarray(alpha, dtype=float)
    D = mu.size
    if np.max(np.abs(np.linalg.eigvals(alpha))) >= 1:
        raise ValueError("spectral radius of alpha must be < 1")
    B = np.broadcast_to(np.asarray(beta, dtype=float), (D,)) if np.ndim(beta) <= 1 else np.asarray(beta)
    Bmat = np.broadcast_to(B[:, None], (D, D)) if B.ndim == 1 else B
    start = -burn_in
    span = T - start
    ts, ms, ps, gs = [], [], [], []
    for d in range(D):
        imm = start + simulate_poisson(mu[d], span, rng)
        ts.append(imm); ms.append(np.full(imm.size, d)); ps.append(np.full(imm.size, -1)); gs.append(np.zeros(imm.size, int))
    cur_t = np.concatenate(ts); cur_m = np.concatenate(ms)
    cur_idx = np.arange(cur_t.size)
    total = cur_t.size
    g = 0
    while cur_t.size:
        g += 1
        new_t, new_m, new_p = [], [], []
        for d in range(D):
            lamd = alpha[d, cur_m]
            nchild = rng.poisson(lamd)
            if nchild.sum() == 0:
                continue
            par = np.repeat(cur_idx, nchild)
            src = np.repeat(cur_m, nchild)
            delays = rng.exponential(1.0 / Bmat[d, src])
            ct = np.repeat(cur_t, nchild) + delays
            keep = ct < T
            new_t.append(ct[keep]); new_m.append(np.full(int(keep.sum()), d)); new_p.append(par[keep])
        if not new_t:
            break
        ct = np.concatenate(new_t); cm = np.concatenate(new_m); cp = np.concatenate(new_p)
        idx = total + np.arange(ct.size)
        total += ct.size
        if total > max_events:
            raise RuntimeError("max_events exceeded")
        ts.append(ct); ms.append(cm); ps.append(cp); gs.append(np.full(ct.size, g))
        cur_t, cur_m, cur_idx = ct, cm, idx
    t_all = np.concatenate(ts); m_all = np.concatenate(ms); p_all = np.concatenate(ps); g_all = np.concatenate(gs)
    order = np.argsort(t_all, kind="stable")
    rank = np.empty_like(order)
    rank[order] = np.arange(order.size)
    p_sorted = p_all[order]
    p_sorted = np.where(p_sorted >= 0, rank[np.clip(p_sorted, 0, None)], -1)
    t_sorted, m_sorted, g_sorted = t_all[order], m_all[order], g_all[order]
    keep = t_sorted >= 0
    new_index = np.cumsum(keep) - 1
    p_keep = p_sorted[keep]
    p_keep = np.where((p_keep >= 0) & keep[np.clip(p_keep, 0, None)], new_index[np.clip(p_keep, 0, None)], -1)
    return BranchingSample(t_sorted[keep], p_keep, g_sorted[keep], m_sorted[keep])


def simulate_multivariate_thinning(mu, alpha, beta, T: float, rng: np.random.Generator,
                                   max_events: int = 2_000_000):
    """Ogata thinning for a multivariate exponential Hawkes process (beta scalar or per-target (D,)).

    State: excitation[d] = sum over past events of alpha[d, e_j] beta_d e^{-beta_d (t - t_j)}. The total
    intensity just after an event bounds the total intensity until the next event; an accepted proposal
    is assigned to type d with probability lambda_d / sum(lambda).
    """
    mu = np.asarray(mu, dtype=float)
    alpha = np.asarray(alpha, dtype=float)
    D = mu.size
    b = np.broadcast_to(np.asarray(beta, dtype=float), (D,)).copy()
    ex = np.zeros(D)
    t = 0.0
    times, marks = [], []
    while True:
        bound = float(mu.sum() + ex.sum())
        s = t + rng.exponential(1.0 / bound)
        if s >= T:
            break
        ex = ex * np.exp(-b * (s - t))
        lam = mu + ex
        tot = float(lam.sum())
        t = s
        if rng.random() * bound <= tot:
            d = int(rng.choice(D, p=lam / tot))
            times.append(s); marks.append(d)
            ex = ex + alpha[:, d] * b
            if len(times) >= max_events:
                raise RuntimeError("max_events reached")
    return np.asarray(times), np.asarray(marks, dtype=int)
