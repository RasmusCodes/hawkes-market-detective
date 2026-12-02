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

__all__ = ["expected_intensity_exp", "expected_count_exp", "expected_count_multivariate", "expected_count_sumexp",
           "next_mark_probability_exp", "alert_series", "alert_episodes"]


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


def expected_count_sumexp(mu: float, alphas, betas, m0, h: float) -> np.ndarray:
    """E[N(t, t+h)] for a univariate Hawkes process whose kernel is a sum of exponentials (eq. 11.4).

    With x_k(t) the excitation carried by component k (alpha_k beta_k e^{-beta_k u} per past event), the
    expected components m_k(s) = E[x_k(t+s) | history] solve the linear ODE
        m' = A m + b,  A = -diag(beta) + (alpha*beta) 1',  b = alpha*beta*mu,
    so m(s) = m* + e^{A s} (m(0) - m*) with m* = -A^{-1} b, and
        E[N(t, t+h)] = mu h + 1' [ m* h + A^{-1} (e^{A h} - I) (m(0) - m*) ].
    m0 : (n, K) component excitations at the forecast origins.
    """
    a = np.asarray(alphas, dtype=float)
    b = np.asarray(betas, dtype=float)
    K = a.size
    A = -np.diag(b) + np.outer(a * b, np.ones(K))
    bb = a * b * mu
    m_star = -np.linalg.solve(A, bb)
    Mh = np.linalg.solve(A, expm(A * h) - np.eye(K))
    m0 = np.atleast_2d(np.asarray(m0, dtype=float))
    return mu * h + float(m_star.sum() * h) + (m0 - m_star) @ Mh.T @ np.ones(K)


def next_mark_probability_exp(mu, excite, betas, n_grid: int = 400, s_min: float = 1e-9, s_max: float = 1e5):
    """P(the next event is of type d) for a D-type exponential Hawkes process with per-target decays.

    After the last event, with no further events, lambda_d(s) = mu_d + E_d e^{-beta_d s} (E_d = excitation of
    target d just after the event). The next event is of type d with probability
        P_d = integral_0^inf lambda_d(s) S(s) ds,   S(s) = exp(-sum_e [mu_e s + E_e (1 - e^{-beta_e s}) / beta_e]),
    evaluated with the trapezoidal rule on a log-spaced grid in s (vectorised over events).
    The instantaneous ratio lambda_d / sum(lambda) is a poor stand-in when the kernels decay much faster
    than the typical waiting time to the next event.
    """
    mu = np.asarray(mu, dtype=float)
    E_all = np.atleast_2d(np.asarray(excite, dtype=float))
    b = np.asarray(betas, dtype=float)
    s = np.concatenate([[0.0], np.exp(np.linspace(np.log(s_min), np.log(s_max), n_grid))])
    ds = np.diff(s)
    decay = np.exp(-b[None, :] * s[:, None])                     # (S, D)
    ramp = -np.expm1(-b[None, :] * s[:, None]) / b[None, :]      # (S, D)
    out = np.empty_like(E_all)
    for lo in range(0, E_all.shape[0], 2000):                    # chunks keep memory small
        E = E_all[lo:lo + 2000]
        lam = mu[None, None, :] + E[:, None, :] * decay[None, :, :]
        cum = (mu[None, None, :] * s[None, :, None] + E[:, None, :] * ramp[None, :, :]).sum(axis=2)
        dens = lam * np.exp(-cum)[:, :, None]
        P = (0.5 * (dens[:, 1:, :] + dens[:, :-1, :]) * ds[None, :, None]).sum(axis=1)
        out[lo:lo + 2000] = P / P.sum(axis=1, keepdims=True)
    return out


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
