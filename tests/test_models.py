"""Models with known answers: simulation, estimation, likelihood identities, diagnostics."""
import numpy as np
import pytest
from scipy import integrate, stats

from hawkes_detective import diagnostics, discrete, forecast, inference, metrics, simulate
from hawkes_detective import univariate as U
from hawkes_detective import multivariate as M
from hawkes_detective.baseline import PiecewiseBaseline
from hawkes_detective.kernels import ExpKernel, HistogramKernel, PowerLawKernel


@pytest.fixture(scope="module")
def exp_path():
    rng = np.random.default_rng(11)
    T = 8000.0
    s = simulate.simulate_hawkes_branching(0.5, ExpKernel(0.6, 2.0), T, rng, burn_in=200)
    return s.times, T


def test_poisson_closed_form_and_glm():
    rng = np.random.default_rng(12)
    b = PiecewiseBaseline(np.array([0, 2.0, 5.0, 10.0]), period=10.0)
    rates = np.array([3.0, 0.5, 1.5])
    t = simulate.simulate_inhomogeneous(lambda x: b.rate(x, rates), 3.0, 1000.0, rng)
    fit = U.fit_poisson(t, 1000.0, baseline=b)
    se = np.array(fit.se["mu"])
    assert np.all(np.abs(fit.model.mu - rates) < 4 * se)
    # same answer from a Poisson GLM on fine bins (statsmodels as the reference implementation)
    import statsmodels.api as sm
    edges = np.arange(0, 1000.0 + 0.5, 0.5)
    counts, _ = np.histogram(t, edges)
    X = b.features(edges[:-1] + 0.25)
    glm = sm.GLM(counts, X, family=sm.families.Poisson(), exposure=np.full(counts.size, 0.5)).fit()
    np.testing.assert_allclose(np.exp(glm.params), fit.model.mu, rtol=1e-6)


def test_exp_hawkes_three_estimators_agree(exp_path):
    t, T = exp_path
    prof = U.fit_hawkes(t, T)
    direct = U.fit_exp_direct(t, T)
    em = U.fit_exp_em(t, T, n_iter=2000, tol=1e-13)
    for f in (direct, em):
        assert abs(f.loglik - prof.loglik) < 1e-4
        assert abs(f.kernel.alpha - prof.kernel.alpha) < 1e-3
        assert abs(f.kernel.beta - prof.kernel.beta) / prof.kernel.beta < 2e-3
    # truth within 4 standard errors
    assert abs(prof.kernel.alpha - 0.6) < 4 * prof.se["theta"][0]
    assert abs(prof.kernel.beta - 2.0) < 4 * prof.se["beta"]
    assert abs(prof.model.mu[0] - 0.5) < 4 * prof.se["mu"][0]


def test_loglik_identities_and_gradient(exp_path):
    t, T = exp_path
    t = t[t < 1500]
    T = 1500.0
    m = U.HawkesModel.from_kernel(0.5, ExpKernel(0.6, 2.0))
    assert abs(m.loglik(t, T) - U.loglik_exp(t, T, 0.5, 0.6, 2.0)) < 1e-8
    ll, g = U.loglik_exp_grad(t, T, 0.5, 0.6, 2.0)
    h = 1e-6
    for i in range(3):
        p = np.array([0.5, 0.6, 2.0])
        e = np.zeros(3); e[i] = h
        fd = (U.loglik_exp(t, T, *(p + e)) - U.loglik_exp(t, T, *(p - e))) / (2 * h)
        assert abs(fd - g[i]) < 1e-4 * max(1, abs(g[i]))
    # block log-likelihoods sum to the window total
    blocks = m.loglik_blocks(t, np.linspace(0, T, 31))
    assert abs(blocks.sum() - m.loglik(t, T)) < 1e-8


def test_compensator_matches_quadrature():
    rng = np.random.default_rng(13)
    k = PowerLawKernel(0.5, 0.2, 1.1)
    b = PiecewiseBaseline(np.array([0.0, 3.0, 10.0]), period=10.0)
    m = U.HawkesModel.from_kernel([0.8, 0.3], k, baseline=b)
    t = np.sort(rng.uniform(0, 40, 60))
    q = 37.3
    val, _ = integrate.quad(lambda s: float(m.intensity(t, np.array([s]))[0]), 5.0, q, limit=2000,
                            points=list(t[(t > 5) & (t < q)]) + [10.0, 13.0, 20.0, 23.0, 30.0, 33.0])
    assert abs(m.compensator(t, np.array([q]), 5.0)[0] - val) < 1e-5


def test_time_rescaling_true_model_is_exponential(exp_path):
    t, T = exp_path
    m = U.HawkesModel.from_kernel(0.5, ExpKernel(0.6, 2.0))
    xi = diagnostics.rescaled_gaps(m.compensator(t, t, 0.0))
    ks = diagnostics.ks_exponential(xi)
    ref = stats.kstest(xi, "expon")
    assert abs(ks["D"] - ref.statistic) < 1e-12
    assert ks["p_value"] > 0.001
    # a Poisson model leaves the clustering in the residuals
    p = U.HawkesModel.from_kernel(t.size / T)
    xi_p = diagnostics.rescaled_gaps(p.compensator(t, t, 0.0))
    assert diagnostics.ks_exponential(xi_p)["p_value"] < 1e-6


def test_powerlaw_recovery():
    rng = np.random.default_rng(14)
    s = simulate.simulate_hawkes_branching(1.0, PowerLawKernel(0.5, 0.5, 1.5), 3000.0, rng, burn_in=300)
    f = U.fit_hawkes(s.times, 3000.0, family="power_law")
    k = f.kernel
    assert abs(k.alpha - 0.5) < 0.08
    assert abs(f.info["loglik_laplace"] - f.info["loglik_exact"]) < 0.05
    # median delay is what the data pin down best
    med_fit = k.c * np.expm1(np.log(2) / k.theta)
    assert abs(med_fit - 0.5 * np.expm1(np.log(2) / 1.5)) < 0.15


def test_histogram_kernel_recovers_masses():
    rng = np.random.default_rng(15)
    true = HistogramKernel(0.6, [0, 0.5, 2.0, 6.0], [0.6, 0.3, 0.1])
    s = simulate.simulate_hawkes_branching(0.4, true, 20000.0, rng, burn_in=100)
    f = U.fit_hawkes(s.times, 20000.0, family="histogram", shape={"edges": [0, 0.5, 2.0, 6.0]})
    np.testing.assert_allclose(f.model.theta, 0.6 * np.array([0.6, 0.3, 0.1]), atol=0.03)


def test_thinning_and_branching_agree():
    rng = np.random.default_rng(16)
    k = ExpKernel(0.5, 1.0)
    n1 = [simulate.simulate_hawkes_thinning(1.0, k, 200.0, rng).size for _ in range(150)]
    n2 = [simulate.simulate_hawkes_branching(1.0, k, 200.0, rng).times.size for _ in range(150)]
    # both start empty at 0: E N(T) = m T - m alpha/(beta (1-alpha)) (1 - e^{-beta(1-alpha)T}) / ... approx m T - transient
    assert abs(np.mean(n1) - np.mean(n2)) < 4 * np.sqrt(np.var(n1) / 150 + np.var(n2) / 150)


def test_cluster_sizes_follow_borel():
    rng = np.random.default_rng(17)
    s = simulate.simulate_hawkes_branching(0.2, ExpKernel(0.5, 50.0), 50000.0, rng)
    sizes = np.bincount(np.bincount(s.cluster_id)[np.bincount(s.cluster_id) > 0])
    k = np.arange(1, 6)
    emp = sizes[1:6] / sizes[1:].sum()
    se = np.sqrt(emp * (1 - emp) / sizes[1:].sum())          # ~0.005 for the singleton share
    assert np.all(np.abs(emp - inference.borel_pmf(k, 0.5)) < 4 * se + 1e-3)


def test_multivariate_recovery_and_lr():
    rng = np.random.default_rng(18)
    A = np.array([[0.3, 0.0, 0.0], [0.4, 0.2, 0.0], [0.2, 0.3, 0.1]])
    s = simulate.simulate_multivariate_branching([0.2, 0.1, 0.1], A, 1.5, 20000.0, rng, burn_in=100)
    per = M.split_by_mark(s.times, s.marks, 3)
    f = M.fit_multivariate(per, 20000.0, decay="per_target")
    se = np.sqrt(np.nansum(f.se_theta ** 2, axis=2))
    G = f.model.branching_matrix
    big = A > 0
    assert np.all(np.abs(G[big] - A[big]) < 4 * se[big] + 1e-3)
    assert np.all(G[~big] < 0.03)
    from hawkes_detective.causality import pairwise_lr_tests
    tests = {(r["target"], r["source"]): r for r in pairwise_lr_tests(per, 20000.0, full_fit=f, pairs=[(1, 0), (0, 1)])}
    assert tests[(1, 0)]["p_value"] < 1e-6
    assert tests[(0, 1)]["p_value"] > 0.01
    # stationary mean rates m = (I - G)^-1 mu against the simulated counts
    m = f.model.stationary_rates()
    np.testing.assert_allclose(m, [x.size / 20000.0 for x in per], rtol=0.06)


def test_pooled_common_excitation_across_windows():
    """One window: identical to fit_hawkes. Several windows: LR detects different excitation, not equal one."""
    from hawkes_detective.pooled import fit_common_exponential
    base = PiecewiseBaseline(np.arange(0.0, 3001.0, 750.0))
    rng = np.random.default_rng(23)
    sim = lambda a: simulate.simulate_hawkes_branching(0.6, ExpKernel(a, 4.0), 3000.0, rng, burn_in=50).times  # noqa: E731
    w1 = sim(0.5)
    one = fit_common_exponential([w1], 3000.0, base)
    ref = U.fit_hawkes(w1, 3000.0, baseline=base)
    assert abs(one["loglik"] - ref.loglik) < 1e-7 * abs(ref.loglik)
    assert abs(one["beta"] / ref.kernel.beta - 1) < 1e-3 and abs(one["alpha"] - ref.branching_ratio) < 1e-4
    np.testing.assert_allclose(one["mu"][0], ref.model.mu, rtol=1e-3)

    def lr(windows):
        own = sum(U.fit_hawkes(w, 3000.0, baseline=base).loglik for w in windows)
        return 2 * (own - fit_common_exponential(windows, 3000.0, base)["loglik"])
    same = [sim(0.5) for _ in range(3)]
    diff = [sim(0.15), sim(0.5), sim(0.8)]
    assert -1e-6 < lr(same) < stats.chi2.ppf(0.999, 4)
    assert lr(diff) > stats.chi2.ppf(0.9999, 4)


def test_fast_placebo_matches_slow_placebo():
    """Fixed-decay placebo (addendum 1) against the original refit-everything placebo on the same offsets."""
    from hawkes_detective.causality import placebo_shift_test, placebo_shift_test_fast
    rng = np.random.default_rng(21)
    A = np.array([[0.3, 0.0], [0.4, 0.2]])                   # type 0 excites type 1, not the reverse
    s = simulate.simulate_multivariate_branching([0.2, 0.2], A, 1.5, 8000.0, rng, burn_in=100)
    per = M.split_by_mark(s.times, s.marks, 2)
    slow = placebo_shift_test(per, 8000.0, 1, 0, n_shifts=6, rng=np.random.default_rng(5), n_grid=10)
    fast = placebo_shift_test_fast(per, 8000.0, 1, 0, shifts=slow["shifts"], n_grid=10)
    assert fast["observed"] == slow["observed"]
    np.testing.assert_allclose(fast["null"], slow["null"], atol=0.02)
    assert slow["observed"] > 0.25 and max(fast["null"]) < 0.1 and fast["p_value"] == 1 / 7
    # the vectorised draws of the fast test reproduce the scalar draws of the slow one (same seed, same offsets)
    again = placebo_shift_test_fast(per, 8000.0, 1, 0, n_shifts=6, rng=np.random.default_rng(5), n_grid=10)
    np.testing.assert_array_equal(again["shifts"], slow["shifts"])
    assert again["null"] == fast["null"]


def test_multivariate_thinning_matches_rates():
    rng = np.random.default_rng(19)
    A = np.array([[0.2, 0.3], [0.1, 0.4]])
    t, mk = simulate.simulate_multivariate_thinning([0.3, 0.2], A, 2.0, 20000.0, rng)
    m = np.linalg.solve(np.eye(2) - A, [0.3, 0.2])
    np.testing.assert_allclose([np.mean(mk == 0) * t.size / 20000.0, np.mean(mk == 1) * t.size / 20000.0], m, rtol=0.06)


def test_discrete_model_recovery():
    rng = np.random.default_rng(20)
    T = 60000
    a = np.exp(-0.5)
    A = np.array([[0.25, 0.30], [0.0, 0.30]])
    mu = np.array([0.05, 0.04])
    N = np.zeros((T, 2))
    F = np.zeros(2)
    for t in range(1, T):
        F = a * F + (1 - a) * N[t - 1]
        N[t] = rng.poisson(mu + A @ F)
    f = discrete.fit_discrete(N)
    assert np.all(np.abs(f.alpha - A) < 4 * np.nan_to_num(f.se_alpha, nan=0.02) + 0.01)
    np.testing.assert_allclose(f.beta, [0.5, 0.5], atol=0.12)
    # Poisson benchmark has lower likelihood
    p = discrete.fit_discrete(N, excitation=False)
    assert f.loglik > p.loglik + 100


def test_forecast_expected_count_vs_monte_carlo():
    rng = np.random.default_rng(21)
    k = ExpKernel(0.5, 2.0)
    mu = 1.0
    # condition on an event burst: intensity right after 5 events at t=0
    lam0 = mu + 5 * k.alpha * k.beta
    h = 1.5
    sims = []
    for _ in range(3000):
        # simulate forward with the 5 history events as a branching source
        t = simulate.simulate_hawkes_thinning(mu, k, h, rng, baseline_fn=lambda s: mu + 5 * k.alpha * k.beta * np.exp(-k.beta * s),
                                              baseline_max=lam0)
        sims.append(t.size)
    pred = forecast.expected_count_exp(lam0, mu, k.alpha, k.beta, h)
    assert abs(np.mean(sims) - pred) < 4 * np.std(sims) / np.sqrt(len(sims))
    pm = forecast.expected_count_multivariate([lam0], [mu], [[k.alpha]], k.beta, h)
    assert abs(pm[0] - pred) < 1e-6


def test_metrics_against_libraries():
    from sklearn.metrics import roc_auc_score
    from statsmodels.stats.diagnostic import acorr_ljungbox
    from statsmodels.stats.multitest import multipletests
    rng = np.random.default_rng(22)
    y = rng.random(500) < 0.2
    s = y * 0.5 + rng.normal(size=500)
    s[:50] = np.round(s[:50], 1)         # ties
    assert abs(metrics.auc(y, s) - roc_auc_score(y, s)) < 1e-12
    x = rng.normal(size=400)
    lb = diagnostics.ljung_box(x, 8)
    ref = acorr_ljungbox(x, lags=[8])
    assert abs(lb["Q"] - float(ref["lb_stat"].iloc[0])) < 1e-8
    p = rng.random(12) ** 2
    np.testing.assert_allclose(inference.holm(p), multipletests(p, method="holm")[1])


def test_newey_west_matches_statsmodels():
    import statsmodels.api as sm
    rng = np.random.default_rng(23)
    e = rng.normal(size=600)
    d = 0.1 + np.convolve(e, [1, 0.6, 0.3], mode="same")
    nw = diagnostics.newey_west_tstat(d, lags=5)
    ols = sm.OLS(d, np.ones_like(d)).fit(cov_type="HAC", cov_kwds={"maxlags": 5, "use_correction": False})
    assert abs(nw["t"] - float(ols.tvalues[0])) < 1e-8


def test_zero_excitation_fit_is_scored_as_its_poisson_counterpart():
    # Evenly spaced daily events cannot self-excite, so the fitted branching ratio sits on zero. The optimiser's
    # last digits must not turn into a "significant" difference between two identical models (it gave t = -5).
    import pandas as pd
    from hawkes_detective.research import daily_studies as Dd
    dates = pd.bdate_range("2000-01-03", periods=3000)
    N1 = np.zeros((3000, 1), dtype=int)
    N1[5::37, 0] = 1
    V1 = np.ones((3000, 1), dtype=bool)
    years = dates.year.to_numpy()
    fits = Dd._four_models(N1, V1, years, (0, 2000))
    assert float(fits["H0"].alpha.max()) <= Dd.ALPHA_ZERO and float(fits["H1"].alpha.max()) <= Dd.ALPHA_ZERO
    o = Dd._oos(fits, N1, V1, years, (2000, 3000), dates)
    assert np.array_equal(o["H0"], o["P0"]) and np.array_equal(o["H1"], o["P1"])
    nw = diagnostics.newey_west_tstat(o["H1"] - o["P1"])
    assert nw["t"] == 0.0 and nw.get("identical") is True


def test_boundary_lr_mixture():
    # simulate the null: LR for one boundary parameter is 0.5 chi2_0 + 0.5 chi2_1
    assert abs(inference.lr_test_boundary(1.0 + 1.92, 1.0)["p_value"] - 0.5 * stats.chi2.sf(3.84, 1)) < 1e-12
    assert inference.lr_test_boundary(1.0, 1.0)["p_value"] == 1.0
