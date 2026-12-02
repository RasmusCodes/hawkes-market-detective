"""Closed-form forecasts against simulation and special cases."""
import numpy as np

from hawkes_detective import forecast, simulate
from hawkes_detective.kernels import SumExpKernel


def test_sumexp_expected_count_reduces_to_exponential():
    lam0, mu, a, b, h = 3.0, 0.5, 0.6, 2.0, 1.7
    one = forecast.expected_count_exp(lam0, mu, a, b, h)
    # split the same kernel into two identical components
    two = forecast.expected_count_sumexp(mu, [a / 2, a / 2], [b, b], [[(lam0 - mu) / 2, (lam0 - mu) / 2]], h)[0]
    assert abs(one - two) < 1e-10


def test_sumexp_expected_count_vs_monte_carlo():
    rng = np.random.default_rng(31)
    mu, w, betas, alpha = 0.8, np.array([0.5, 0.5]), np.array([5.0, 0.2]), 0.6
    k = SumExpKernel(alpha, w, betas)
    m0 = np.array([1.5, 0.4])                      # excitation per component at the origin
    h = 3.0

    def base(s):
        return mu + m0[0] * np.exp(-betas[0] * s) + m0[1] * np.exp(-betas[1] * s)

    counts = [simulate.simulate_hawkes_thinning(mu, k, h, rng, baseline_fn=base, baseline_max=mu + m0.sum()).size
              for _ in range(4000)]
    pred = forecast.expected_count_sumexp(mu, alpha * w, betas, [m0], h)[0]
    assert abs(np.mean(counts) - pred) < 4 * np.std(counts) / np.sqrt(len(counts))


def test_next_mark_probability_vs_simulation():
    rng = np.random.default_rng(32)
    mu = np.array([0.3, 0.5])
    E = np.array([[4.0, 0.5]])
    betas = np.array([20.0, 1.0])
    p = forecast.next_mark_probability_exp(mu, E, betas)[0]
    # simulate the first event of two independent inhomogeneous Poisson processes (no further excitation needed)
    wins = []
    for _ in range(20000):
        t_first, d_first = np.inf, -1
        for d in range(2):
            lam_max = mu[d] + E[0, d]
            t = 0.0
            while True:
                t += rng.exponential(1 / lam_max)
                if t > 200:
                    break
                if rng.random() * lam_max <= mu[d] + E[0, d] * np.exp(-betas[d] * t):
                    break
            if t < t_first:
                t_first, d_first = t, d
        wins.append(d_first)
    emp = np.mean(np.array(wins) == 0)
    assert abs(emp - p[0]) < 4 * np.sqrt(p[0] * (1 - p[0]) / len(wins))
