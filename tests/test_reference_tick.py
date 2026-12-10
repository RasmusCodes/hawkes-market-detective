"""This engine vs the `tick` library (frozen outputs in tests/fixtures/tick_reference.json).

Regenerate the fixture with scripts/compare_with_tick.py in an environment that has tick + numpydoc.
"""
import json
from pathlib import Path

import numpy as np
import pytest

from hawkes_detective import univariate as U
from hawkes_detective import multivariate as M
from hawkes_detective.basis import ExpBasis, SumExpBasis
from hawkes_detective.baseline import ConstantBaseline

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
