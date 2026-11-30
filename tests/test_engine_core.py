"""Core numerical primitives: decay sums, the concave solver, kernels, baselines."""
import numpy as np
import pytest
from scipy import integrate, optimize

from hawkes_detective import decay, linear
from hawkes_detective.baseline import ConstantBaseline, PiecewiseBaseline
from hawkes_detective.basis import (ExpBasis, HistogramBasis, PowerLawBasis, PowerLawLaplace,
                                    SumExpBasis)
from hawkes_detective.kernels import ExpKernel, HistogramKernel, PowerLawKernel, SumExpKernel


@pytest.fixture
def tied_times():
    rng = np.random.default_rng(0)
    return np.sort(np.round(rng.uniform(0, 50, 300), 1))   # many exact ties


@pytest.mark.parametrize("beta", [1e-3, 0.3, 7.0, 900.0])
def test_decay_sums_three_ways(tied_times, beta):
    t = tied_times
    q = np.sort(np.random.default_rng(1).uniform(-1, 55, 200))
    bf_q = decay.decay_sums_bruteforce(t, q, beta)
    np.testing.assert_allclose(decay.decay_sums(t, q, beta, chunk=17), bf_q, rtol=1e-11, atol=1e-300)
    bf_t = decay.decay_sums_bruteforce(t, t, beta)
    np.testing.assert_allclose(decay.decay_sums_loop(t, beta), bf_t, rtol=1e-11, atol=1e-300)
    np.testing.assert_allclose(decay.decay_sums(t, t, beta, chunk=23), bf_t, rtol=1e-11, atol=1e-300)


def test_decay_sums_extreme_beta_no_overflow():
    rng = np.random.default_rng(8)
    t = np.sort(rng.uniform(0, 23400, 20000))          # a trading day in seconds
    for beta in (5.0, 300.0):                          # beta * T up to 7e6: exp(beta t) would overflow
        q = t[::100] + 1e-3
        s = decay.decay_sums(t, q, beta)
        assert np.all(np.isfinite(s))
        np.testing.assert_allclose(s, decay.decay_sums_bruteforce(t, q, beta), rtol=1e-9, atol=1e-300)


def test_ties_do_not_excite():
    t = np.array([1.0, 1.0, 1.0, 2.0])
    np.testing.assert_allclose(decay.decay_sums(t, t, 1.0), [0, 0, 0, 3 * np.exp(-1.0)])
    np.testing.assert_allclose(decay.decay_sums_loop(t, 1.0), [0, 0, 0, 3 * np.exp(-1.0)])


def test_lagged_decay_sums(tied_times):
    t = tied_times
    q = np.sort(np.random.default_rng(2).uniform(0, 55, 100))
    ref = np.array([np.sum((x - t[t < x]) * np.exp(-0.7 * (x - t[t < x]))) for x in q])
    np.testing.assert_allclose(decay.lagged_decay_sums(t, q, 0.7), ref, rtol=1e-11, atol=1e-12)


def _random_problem(rng, n=400, p=4):
    X = np.abs(rng.normal(size=(n, p)))
    X[:, 0] = 1.0
    c = np.abs(rng.normal(size=p)) * n / 3 + 1
    return X, c


def test_linear_solver_matches_scipy():
    rng = np.random.default_rng(3)
    for _ in range(5):
        X, c = _random_problem(rng)
        fit = linear.maximize(X, c)
        res = optimize.minimize(lambda th: -linear.loglik_linear(th, X, c), np.full(X.shape[1], 0.5),
                                jac=lambda th: -(X.T @ (1 / (X @ th)) - c), method="L-BFGS-B",
                                bounds=[(1e-12, None)] * X.shape[1], options={"ftol": 1e-15, "gtol": 1e-12})
        assert fit.converged
        assert fit.loglik >= -res.fun - 1e-6
        np.testing.assert_allclose(fit.theta, np.clip(res.x, 0, None), atol=2e-4)


def test_linear_solver_kkt_and_em_monotone():
    rng = np.random.default_rng(4)
    X, c = _random_problem(rng, p=6)
    c[3] *= 50          # make one parameter want to be zero
    fit = linear.maximize(X, c)
    g = X.T @ (1 / (X @ fit.theta)) - c
    free = fit.theta > 1e-9
    assert np.all(np.abs(g[free]) < 1e-6 * np.abs(c[free]).max())
    assert np.all(g[~free] <= 1e-8)
    th = np.full(X.shape[1], 0.3)
    prev = linear.loglik_linear(th, X, c)
    for _ in range(30):
        th = linear.em_updates(th, X, c, n_iter=1)
        cur = linear.loglik_linear(th, X, c)
        assert cur >= prev - 1e-9          # EM never decreases the likelihood
        prev = cur


@pytest.mark.parametrize("kernel", [ExpKernel(0.6, 2.0), SumExpKernel(0.5, [0.3, 0.7], [0.5, 20.0]),
                                    PowerLawKernel(0.4, 0.3, 1.2), HistogramKernel(0.5, [0, 0.5, 2, 6], [0.5, 0.3, 0.2])])
def test_kernel_integral_and_sampler(kernel):
    tot, _ = integrate.quad(lambda x: float(kernel.phi(np.array([x]))[0]), 0, np.inf, limit=500)
    assert abs(tot - kernel.alpha) < 1e-6
    for x in [0.1, 1.0, 5.0]:
        part, _ = integrate.quad(lambda s: float(kernel.phi(np.array([s]))[0]), 0, x, limit=200,
                                 points=[p for p in getattr(kernel, "edges", []) if 0 < p < x] or None)
        assert abs(part - float(kernel.integral(np.array([x]))[0])) < 1e-7
    d = kernel.sample_delays(np.random.default_rng(5), 200000)
    emp = np.mean(d <= 1.0)
    assert abs(emp - float(kernel.cdf(np.array([1.0]))[0])) < 0.005


@pytest.mark.parametrize("basis,kernel", [
    (ExpBasis(1.5), ExpKernel(1.0, 1.5)),
    (SumExpBasis([0.5, 8.0]), None),
    (PowerLawBasis(0.2, 0.8), PowerLawKernel(1.0, 0.2, 0.8)),
    (HistogramBasis([0.0, 0.3, 1.0, 4.0]), None),
])
def test_basis_against_bruteforce(basis, kernel, tied_times):
    t = tied_times
    q = np.sort(np.random.default_rng(6).uniform(0, 52, 150))
    T0, T1 = 10.0, 52.0
    S = basis.sums(t, q)
    I = basis.integrals(t, T0, T1)
    C = basis.cumulative(t, q[q > T0], T0)
    for k in range(basis.n_basis):
        th = np.zeros(basis.n_basis); th[k] = 1.0
        ker = basis.kernel(th) if kernel is None else kernel
        ref_s = np.array([np.sum(ker.phi(x - t[t < x])) for x in q])
        np.testing.assert_allclose(S[:, k], ref_s, rtol=1e-10, atol=1e-12)
        ref_i = np.sum(ker.integral(T1 - t[t < T1]) - ker.integral(np.clip(T0 - t[t < T1], 0, None)))
        assert abs(I[k] - ref_i) < 1e-8 * max(1, abs(ref_i))
        qq = q[q > T0]
        ref_c = np.array([np.sum(ker.integral(x - t[t < x]) - ker.integral(np.clip(T0 - t[t < x], 0, None))) for x in qq])
        np.testing.assert_allclose(C[:, k], ref_c, rtol=1e-9, atol=1e-9)


def test_powerlaw_laplace_representation():
    rng = np.random.default_rng(7)
    t = np.sort(rng.uniform(0, 500, 800))
    lap = PowerLawLaplace(t, t, 1e-9, 1e7)
    for c, th in [(0.5, 1.5), (0.01, 0.1), (5.0, 4.0), (0.05, 3.0)]:
        exact = PowerLawBasis(c, th).sums(t, t)[:, 0]
        np.testing.assert_allclose(lap.sums(c, th), exact, rtol=2e-6, atol=1e-12)


def test_piecewise_baseline_exposure():
    b = PiecewiseBaseline(np.array([0.0, 1.0, 3.0, 4.0]), period=4.0)
    # [0, 10): two full periods + [8,10) covers bin0 fully and half of bin1
    np.testing.assert_allclose(b.exposure(0.0, 10.0), [3.0, 5.0, 2.0])
    # [2.5, 10): bin0 gets [4,5) and [8,9); bin1 gets [2.5,3), [5,7), [9,10); bin2 gets [3,4), [7,8)
    np.testing.assert_allclose(b.exposure(2.5, 10.0), [2.0, 3.5, 2.0])
    f = b.features(np.array([0.5, 1.5, 3.5, 4.2, 7.9]))
    np.testing.assert_array_equal(f.argmax(axis=1), [0, 1, 2, 0, 2])
    c = ConstantBaseline()
    assert c.exposure(2.0, 7.5)[0] == 5.5
