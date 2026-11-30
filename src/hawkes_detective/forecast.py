"""Forecasting with a fitted intensity, and an event-intensity alert rule (tutorial chapter 11).

Expected future intensity for an exponential kernel. Let m(s) = E[lambda(t + s) | history up to t]. Each
future event adds alpha beta e^{-beta u} to the intensity, so m solves the linear ODE

    m'(s) = -beta (m(s) - mu) + alpha beta m(s)     =>     m(s) = m_inf + (lambda(t) - m_inf) e^{-beta (1 - alpha) s}

with m_inf = mu / (1 - alpha) (eq. 11.2). The expected number of events in (t, t + h] is its integral:

    E[N(t, t+h)] = m_inf h + (lambda(t) - m_inf) (1 - e^{-beta (1 - alpha) h}) / (beta (1 - alpha)).

Multivariate with a shared decay: m(s) = m_inf + expm(-beta (I - G) s) (lambda(t) - m_inf), m_inf = (I - G)^{-1} mu.

Alert rule: raise an alert when the intensity ratio lambda(t) / lambda_bar exceeds a threshold fixed on the
training window. Everything used at time t is computed from events strictly before t, so an alert can be
acted on in real time.
"""
from __future__ import annotations

import numpy as np
from scipy.linalg import expm

__all__ = ["expected_intensity_exp", "expected_count_exp", "expected_count_multivariate",
           "alert_series", "alert_episodes"]


def expected_intensity_exp(lam_now, mu, alpha, beta, s):
    s = np.asarray(s, dtype=float)
    if alpha >= 1:
        raise ValueError("non-stationary model (alpha >= 1)")
    m_inf = mu / (1 - alpha)
    return m_inf + (np.asarray(lam_now)[..., None] - m_inf) * np.exp(-beta * (1 - alpha) * s)


def expected_count_exp(lam_now, mu, alpha, beta, h):
    lam_now = np.asarray(lam_now, dtype=float)
    if alpha >= 1:
        raise ValueError("non-stationary model (alpha >= 1)")
    k = beta * (1 - alpha)
    m_inf = mu / (1 - alpha)
    return m_inf * h + (lam_now - m_inf) * (-np.expm1(-k * h)) / k


def expected_count_multivariate(lam_now, mu, G, beta, h, n_steps: int = 64):
    """E[N_d(t, t+h)] for a multivariate exponential Hawkes process with one shared decay (Simpson rule)."""
    mu = np.asarray(mu, dtype=float)
    G = np.asarray(G, dtype=float)
    D = mu.size
    A = np.eye(D) - G
    m_inf = np.linalg.solve(A, mu)
    s = np.linspace(0, h, 2 * n_steps + 1)
    vals = np.array([m_inf + expm(-beta * A * x) @ (np.asarray(lam_now) - m_inf) for x in s])
    w = np.ones(s.size)
    w[1:-1:2] = 4
    w[2:-1:2] = 2
    return (h / (3 * 2 * n_steps)) * (w[:, None] * vals).sum(axis=0)


def alert_series(intensity: np.ndarray, reference: float, threshold: float) -> np.ndarray:
    """Boolean alert indicator: intensity / reference >= threshold."""
    return np.asarray(intensity, dtype=float) / reference >= threshold


def alert_episodes(times: np.ndarray, flag: np.ndarray) -> list[tuple[float, float]]:
    """Contiguous runs of True in ``flag`` on the grid ``times`` -> list of (start, end)."""
    times = np.asarray(times)
    flag = np.asarray(flag, bool)
    out = []
    i = 0
    n = flag.size
    while i < n:
        if flag[i]:
            j = i
            while j + 1 < n and flag[j + 1]:
                j += 1
            out.append((float(times[i]), float(times[j])))
            i = j + 1
        else:
            i += 1
    return out
