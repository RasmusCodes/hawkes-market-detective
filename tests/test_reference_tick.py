"""This engine vs the `tick` library (frozen outputs in tests/fixtures/tick_reference.json).

Regenerate the fixture with scripts/compare_with_tick.py in an environment that has tick + numpydoc.
"""
import json
from pathlib import Path

import numpy as np
import pytest

from hawkes_detective import simulate as S
from hawkes_detective import univariate as U
from hawkes_detective import multivariate as M
from hawkes_detective.basis import ExpBasis, SumExpBasis
from hawkes_detective.baseline import ConstantBaseline
from hawkes_detective.kernels import ExpKernel, PowerLawKernel

FIX = Path(__file__).parent / "fixtures" / "tick_reference.json"
pytestmark = pytest.mark.skipif(not FIX.exists(), reason="tick fixture not generated")


@pytest.fixture(scope="module")
def ref():
    return json.loads(FIX.read_text(encoding="utf-8"))["cases"]


def test_univariate_exp_loglik_and_fit(ref):
    c = ref["univariate_exp"]
    ev = np.array(c["events"][0])
    T = c["T"]
    for (mu, a, b), ll_tick in zip(c["probes"], c["tick_loglik"]):
        assert abs(U.loglik_exp(ev, T, mu, a, b) - ll_tick) < 1e-7 * abs(ll_tick)
    fit = U.fit_hawkes(ev, T, shape={"beta": c["fixed_beta"]})
    assert abs(fit.model.mu[0] - c["tick_fit"]["mu"][0]) < 1e-5
    assert abs(fit.model.theta[0] - c["tick_fit"]["alpha"][0]) < 1e-5
    assert fit.loglik >= c["tick_fit"]["loglik"] - 1e-7


def test_multivariate_exp_loglik_and_fit(ref):
    c = ref["multivariate_exp"]
    per = [np.array(x) for x in c["events"]]
    T = c["T"]
    D = len(per)
    for probe, ll_tick in zip(c["probes"], c["tick_loglik"]):
        p = np.array(probe)
        model = M.MultiHawkesModel([ConstantBaseline()] * D, [np.array([p[d]]) for d in range(D)],
                                   [ExpBasis(c["fixed_beta"])] * D, p[D:].reshape(D, D, 1))
        assert abs(model.loglik(per, T) - ll_tick) < 1e-7 * abs(ll_tick)
    fit = M.fit_multivariate(per, T, decay="fixed", shape={"beta": c["fixed_beta"]})
    np.testing.assert_allclose([m[0] for m in fit.model.mu], c["tick_fit"]["mu"], atol=2e-4)
    np.testing.assert_allclose(fit.model.branching_matrix, np.array(c["tick_fit"]["alpha"]), atol=5e-4)
    assert fit.loglik >= c["tick_fit"]["loglik"] - 1e-6


def test_sum_exponential_loglik(ref):
    c = ref["univariate_sumexp"]
    ev = np.array(ref["univariate_exp"]["events"][0])
    T = c["T"]
    basis = SumExpBasis(np.array(c["decays"]))
    for probe, ll_tick in zip(c["probes"], c["tick_loglik"]):
        m = U.HawkesModel(ConstantBaseline(), np.array([probe[0]]), basis, np.array(probe[1:]))
        assert abs(m.loglik(ev, T) - ll_tick) < 1e-7 * abs(ll_tick)
    fit = U.fit_hawkes(ev, T, family="sum_exponential", shape={"betas": c["decays"]})
    # tick's model + L-BFGS-B stopped early on this problem; this engine's optimum must be at least as good
    assert fit.loglik >= c["tick_fit"]["loglik"] - 1e-6


def test_nonparametric_em_matches_histogram_mle(ref):
    c = ref["univariate_em"]
    ev = np.array(ref["univariate_exp"]["events"][0])
    edges = np.linspace(0, c["kernel_support"], c["kernel_size"] + 1)
    fit = U.fit_hawkes(ev, c["T"], family="histogram", shape={"edges": edges.tolist()})
    heights = fit.model.theta / np.diff(edges)          # tick reports kernel heights, the engine estimates bin masses
    np.testing.assert_allclose(heights, c["tick_fit"]["kernel_heights"], atol=0.01)
    assert abs(fit.model.mu[0] - c["tick_fit"]["mu"][0]) < 0.003


def test_recovers_parameters_from_tick_simulation(ref):
    c = ref["tick_simulated"]
    ev = np.array(c["events"][0])
    fit = U.fit_hawkes(ev, c["T"])
    truth = c["truth"]
    assert abs(fit.model.mu[0] - truth["mu"]) < 4 * fit.se["mu"][0]
    assert abs(fit.kernel.alpha - truth["alpha"]) < 4 * fit.se["theta"][0]
    assert abs(fit.kernel.beta - truth["beta"]) < 4 * fit.se["beta"]


def test_power_law_kernel_matches_tick(ref):
    # tick: multiplier (cutoff + t)^-exponent on [0, support]; here alpha theta c^theta (t + c)^-(1+theta)
    for s in ref["power_law_kernel"]["sets"]:
        k = PowerLawKernel(s["alpha"], s["c"], s["theta"])
        t = np.array(s["t"])
        pos = t > 0                      # this engine's phi is 0 at t = 0 (an event does not excite itself)
        np.testing.assert_allclose(k.phi(t[pos]), np.array(s["values"])[pos], rtol=1e-12)
        np.testing.assert_allclose(k.alpha * k.cdf(t), s["primitive"], rtol=1e-10, atol=1e-15)
        # tick integrates up to its support (1e8): with a heavy tail (theta 0.4) that misses 1e-4 of the mass
        assert abs(s["norm"] - k.alpha * float(k.cdf(1e8))) < 1e-9


def test_power_law_loglik_matches_tick_and_recovers_parameters(ref):
    c = ref["power_law_simulated"]
    ev, T = np.array(c["events"][0]), c["T"]
    for (mu, a, cc, th), ll_tick in zip(c["probes"], c["tick_loglik"]):
        m = U.HawkesModel.from_kernel(mu, PowerLawKernel(a, cc, th))
        assert abs(m.loglik(ev, T) - ll_tick) < 1e-9 * abs(ll_tick)
    fit = U.fit_hawkes(ev, T, family="power_law")
    # the Laplace-accelerated profile search and the exact final likelihood agree
    assert abs(fit.info["loglik_laplace"] - fit.info["loglik_exact"]) < 1e-6 * abs(fit.loglik)
    tr = c["truth"]
    assert abs(fit.model.mu[0] - tr["mu"]) < 4 * fit.se["mu"][0]
    assert abs(fit.kernel.alpha - tr["alpha"]) < 4 * fit.se["theta"][0]
    assert abs(np.log(fit.kernel.c / tr["c"])) < 4 * fit.se["log_c"]
    assert abs(np.log(fit.kernel.theta / tr["theta"])) < 4 * fit.se["log_tail_theta"]


@pytest.mark.parametrize("case", ["simulator_exp", "simulator_power_law"])
def test_simulators_match_tick_in_distribution(ref, case):
    # 400 paths from tick's simulator (fixed seeds) vs 400 from each of this engine's two simulators: the same
    # mean count, and the same distributions of path counts and of gaps between events (two-sample KS).
    from scipy import stats
    c = ref[case]
    tr, T, n = c["truth"], c["T"], c["n_paths"]
    kern = ExpKernel(tr["alpha"], tr["beta"]) if "beta" in tr else PowerLawKernel(tr["alpha"], tr["c"], tr["theta"])
    tick_counts, tick_gaps = np.array(c["counts"]), np.array(c["gaps"])
    if "beta" in tr:                     # started empty at t = 0: E N(T) has a closed form for the exponential kernel
        a, b, mu = tr["alpha"], tr["beta"], tr["mu"]
        expected = mu * T / (1 - a) - mu * a / (b * (1 - a) ** 2) * (-np.expm1(-b * (1 - a) * T))
        assert abs(tick_counts.mean() - expected) < 3.5 * tick_counts.std(ddof=1) / np.sqrt(n)
    rng = np.random.default_rng(2026)
    for sim in (S.simulate_hawkes_branching, S.simulate_hawkes_thinning):
        paths = []
        for _ in range(n):
            out = sim(tr["mu"], kern, T, rng)
            paths.append(np.asarray(out.times if hasattr(out, "times") else out))
        counts = np.array([p.size for p in paths])
        gaps = np.concatenate([np.diff(p) for p in paths])
        gaps = rng.choice(gaps, size=tick_gaps.size, replace=False)
        se = np.sqrt(counts.var(ddof=1) / n + tick_counts.var(ddof=1) / n)
        assert abs(counts.mean() - tick_counts.mean()) < 3.5 * se, sim.__name__
        assert stats.ks_2samp(counts, tick_counts).pvalue > 0.001, sim.__name__
        assert stats.ks_2samp(gaps, tick_gaps).pvalue > 0.001, sim.__name__
