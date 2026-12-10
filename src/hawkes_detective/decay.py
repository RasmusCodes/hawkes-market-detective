"""Exponentially decaying sums over past events: the workhorse of every exponential-kernel computation.

For event times t_1 <= ... <= t_n and query times q, the quantity

    S(q) = sum_{j : t_j < q} exp(-beta * (q - t_j))                                   (tutorial eq. 3.4)

appears in the intensity (lambda(q) = mu + alpha * beta * S(q)), in the compensator and in the EM algorithm.
The strict inequality matters: an event never excites itself, and events with the *same* timestamp cannot
excite each other (with coarse clocks, such as daily data, they are simultaneous, not causal).

Three implementations are provided and cross-checked in the tests:

* ``decay_sums_bruteforce``  O(n*m) pairwise sum. Obviously correct; the reference.
* ``decay_sums_loop``        the textbook recursion A_i = exp(-beta*dt_i) * (1 + A_{i-1}). O(n), pure Python.
* ``decay_sums``             vectorised and numerically stable for any beta*T: a chunked cumulative log-sum-exp.

Why the vectorised version needs care: the "obvious" trick S(q) = exp(-beta q) * cumsum(exp(beta t_j))
overflows as soon as beta*t > 709 (e.g. a 1 ms decay over a 6.5 hour trading day gives beta*T ~ 2e7).
Working in logs with ``np.logaddexp.accumulate`` removes the overflow, and restarting the accumulation in
chunks, relative to the chunk's first event, keeps the magnitudes (and so the rounding error) small.
"""
from __future__ import annotations

import math

import numpy as np

__all__ = [
    "decay_sums",
    "decay_sums_loop",
    "decay_sums_bruteforce",
    "decay_sums_marked",
    "lagged_decay_sums",
]

_CHUNK = 4096


def _as_sorted(times: np.ndarray) -> np.ndarray:
    t = np.asarray(times, dtype=float)
    if t.ndim != 1:
        raise ValueError("times must be one-dimensional")
    if t.size > 1 and np.any(np.diff(t) < 0):
        raise ValueError("times must be sorted in non-decreasing order")
    return t


def decay_sums_bruteforce(times, query, beta: float) -> np.ndarray:
    """Reference O(n*m) implementation: S(q) = sum_{t_j < q} exp(-beta (q - t_j))."""
    t = np.asarray(times, dtype=float)
    q = np.asarray(query, dtype=float)
    out = np.zeros(q.size)
    for k, qk in enumerate(q):
        lag = qk - t[t < qk]
        out[k] = np.exp(-beta * lag).sum()
    return out


def decay_sums_loop(times, beta: float) -> np.ndarray:
    """Textbook recursion evaluated at the event times themselves (query = times).

    A_1 = 0,  A_i = exp(-beta (t_i - t_{i-1})) * (A_{i-1} + 1)   if t_i > t_{i-1}
              A_i = A_{i-1}                                       if t_i == t_{i-1}  (ties do not excite)

    The tie rule keeps A_i = sum over *strictly* earlier events. With ties, the "+1" of the previous
    event must be held back until time moves on, so the loop carries a count of pending simultaneous events.
    """
    t = _as_sorted(times)
    n = t.size
    out = np.zeros(n)
    a = 0.0          # sum over strictly earlier events, evaluated at t_{i-1}
    pending = 0      # events at time t_{i-1} (not yet added to a)
    prev = -math.inf
    for i in range(n):
        ti = t[i]
        if ti > prev:
            if prev > -math.inf:
                a = math.exp(-beta * (ti - prev)) * (a + pending)
            pending = 0
            prev = ti
        out[i] = a
        pending += 1
    return out


def decay_sums(times, query, beta: float, chunk: int = _CHUNK) -> np.ndarray:
    """Vectorised S(q) = sum_{t_j < q} exp(-beta (q - t_j)) for sorted ``times`` and any ``query``.

    Algorithm (chunked log-sum-exp):
      1. split the events into chunks of ``chunk`` consecutive events; c0 = first time of the chunk;
      2. inside a chunk, L_j = logaddexp.accumulate(beta * (t_j - c0)) is the log of
         sum_{chunk events <= j} exp(beta (t_j - c0)), with magnitudes bounded by beta * chunk span;
      3. a carried value G = log sum_{events before the chunk} exp(-beta (c0 - t_j)) links the chunks;
      4. for a query q whose last strictly-earlier event k lies in the chunk,
         log S(q) = logaddexp(G, L_k) - beta (q - c0).
    """
    t = _as_sorted(times)
    q = np.asarray(query, dtype=float)
    out = np.zeros(q.shape)
    if t.size == 0 or q.size == 0:
        return out
    if beta <= 0:
        raise ValueError("beta must be positive")
    qf = q.ravel()
    # index of the last event strictly before each query (-1 if none)
    last = np.searchsorted(t, qf, side="left") - 1
    res = np.zeros(qf.size)
    n = t.size
    log_carry = -np.inf
    prev_c0 = None
    for start in range(0, n, chunk):
        stop = min(start + chunk, n)
        c0 = t[start]
        if prev_c0 is not None:
            # move the carry from the previous chunk's origin to this chunk's origin
            log_carry = log_carry - beta * (c0 - prev_c0)
        rel = beta * (t[start:stop] - c0)
        acc = np.logaddexp.accumulate(rel)
        sel = (last >= start) & (last < stop)
        if np.any(sel):
            k = last[sel] - start
            logs = np.logaddexp(log_carry, acc[k]) - beta * (qf[sel] - c0)
            res[sel] = np.exp(logs)
        # carry now includes every event of this chunk, expressed at origin c0
        log_carry = np.logaddexp(log_carry, acc[-1])
        prev_c0 = c0
    out = res.reshape(q.shape)
    return out


def decay_sums_marked(times, marks, n_marks: int, query, beta: float, chunk: int = _CHUNK) -> np.ndarray:
    """Per-mark decay sums: S[q, e] = sum_{t_j < q, mark_j = e} exp(-beta (q - t_j)). Shape (len(query), n_marks)."""
    t = _as_sorted(times)
    m = np.asarray(marks, dtype=int)
    q = np.asarray(query, dtype=float)
    out = np.zeros((q.size, n_marks))
    for e in range(n_marks):
        te = t[m == e]
        if te.size:
            out[:, e] = decay_sums(te, q, beta, chunk=chunk)
    return out


def lagged_decay_sums(times, query, beta: float) -> np.ndarray:
    """U(q) = sum_{t_j < q} (q - t_j) exp(-beta (q - t_j)) = -dS/dbeta. O(n + m) recursion, pure Python.

    Needed only for the analytic gradient of the direct (joint) maximum-likelihood fit. With the
    previous event as reference point both S and U obey simple recursions:
        S(q) = exp(-beta d) (S_prev + 1),   U(q) = exp(-beta d) (U_prev + d (S_prev + 1)),  d = q - t_prev,
    where S_prev, U_prev are evaluated at t_prev and exclude events at t_prev itself.
    """
    t = _as_sorted(times)
    q = np.asarray(query, dtype=float)
    order = np.argsort(q, kind="stable")
    out = np.zeros(q.size)
    # state at the latest *distinct* event time strictly before the current query
    s_at = 0.0       # S evaluated at time `tp`, excluding events at tp
    u_at = 0.0
    cnt_at = 0       # number of events exactly at tp
    tp = -math.inf
    j = 0
    n = t.size
    for idx in order:
        qq = q[idx]
        # absorb all events strictly before qq
        while j < n and t[j] < qq:
            tj = t[j]
            if tj > tp:
                if tp > -math.inf:
                    d = tj - tp
                    e = math.exp(-beta * d)
                    u_at = e * (u_at + d * (s_at + cnt_at))
                    s_at = e * (s_at + cnt_at)
                tp = tj
                cnt_at = 0
            cnt_at += 1
            j += 1
        if tp == -math.inf:
            out[idx] = 0.0
        else:
            d = qq - tp
            e = math.exp(-beta * d)
            out[idx] = e * (u_at + d * (s_at + cnt_at))
    return out
