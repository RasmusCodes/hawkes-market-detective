"""API and CLI smoke tests (synthetic only; the API tests skip without fastapi)."""
import json

import numpy as np
import pytest

from hawkes_detective import cli


def test_cli_simulate_and_fit(tmp_path, capsys):
    out = tmp_path / "ev.csv"
    cli.main(["simulate", "--mu", "0.5", "--alpha", "0.5", "--beta", "3", "--T", "2000", "--seed", "3", "--out", str(out)])
    capsys.readouterr()
    cli.main(["fit", str(out), "--T", "2000"])
    res = json.loads(capsys.readouterr().out)
    assert res["family"] == "exponential"
    assert abs(res["branching_ratio"] - 0.5) < 0.15


def test_api_simulate_and_fit():
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient
    from hawkes_detective.api import create_app
    c = TestClient(create_app())
    assert c.get("/api/health").json()["status"] == "ok"
    sim = c.post("/api/simulate", json={"mu": 0.5, "alpha": 0.5, "beta": 2.0, "T": 500, "seed": 2}).json()
    assert len(sim["grid"]) == len(sim["intensity"]) == 800
    fit = c.post("/api/fit", json={"events": sim["events"], "T": 500, "families": ["poisson", "exponential"]}).json()
    assert fit["exponential"]["loglik"] > fit["poisson"]["loglik"]
    assert "ks_D" in fit["exponential"]["residuals"]
    assert c.get("/api/experiments/../../etc").status_code == 404


def _client():
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient
    from hawkes_detective.api import create_app
    return TestClient(create_app(), raise_server_exceptions=False)


def test_api_fit_without_excitation_returns_nulls_not_500():
    # Evenly spaced (anti-clustered) events: the fitted excitation sits on its zero bound, where the kernel's
    # standard errors are undefined. They must come back as null rather than crash the JSON encoder.
    c = _client()
    ev = (np.arange(300) * (400 / 300) + 0.3 + np.random.default_rng(5).uniform(0, 0.05, 300)).tolist()
    r = c.post("/api/fit", json={"events": ev, "T": 400, "families": ["poisson", "exponential"], "baseline_bins": 2})
    assert r.status_code == 200, r.text
    fit = r.json()
    assert fit["exponential"]["excitation_at_zero"] is True
    assert fit["exponential"]["branching_ratio"] == 0.0
    assert abs(fit["exponential"]["loglik"] - fit["poisson"]["loglik"]) < 1e-6
    assert len(fit["poisson"]["mu"]) == 2


@pytest.mark.parametrize("bins", [1, 2, 4])
def test_api_fit_window_after_T0_matches_a_direct_fit(bins):
    # A window [T0, T) that does not start at 0, with the events before T0 acting as history.
    from hawkes_detective import univariate as U
    from hawkes_detective.baseline import ConstantBaseline, PiecewiseBaseline
    from hawkes_detective.kernels import ExpKernel
    from hawkes_detective.simulate import simulate_hawkes_branching
    c = _client()
    ev = simulate_hawkes_branching(0.6, ExpKernel(0.5, 2.0), 600.0, np.random.default_rng(11)).times
    T0, T = 100.0, 600.0
    r = c.post("/api/fit", json={"events": ev.tolist(), "T": T, "T0": T0, "families": ["poisson", "exponential"],
                                 "baseline_bins": bins})
    assert r.status_code == 200, r.text
    fit = r.json()
    for fam in ("poisson", "exponential"):
        assert len(fit[fam]["mu"]) == bins
        assert np.isfinite(fit[fam]["loglik"])
        assert fit[fam]["T0"] == T0 and fit[fam]["T1"] == T
        assert fit[fam]["baseline_edges"][0] == T0 and fit[fam]["baseline_edges"][-1] == T
    sc, hist = ev[(ev >= T0) & (ev < T)] - T0, ev[ev < T0] - T0
    base = ConstantBaseline() if bins == 1 else PiecewiseBaseline(np.linspace(0.0, T - T0, bins + 1))
    direct = U.fit_hawkes(sc, T - T0, 0.0, family="exponential", baseline=base, history=hist)
    assert abs(fit["exponential"]["loglik"] - direct.loglik) < 1e-6
    assert fit["exponential"]["loglik"] > fit["poisson"]["loglik"]


def test_api_fit_rejects_empty_window():
    c = _client()
    assert c.post("/api/fit", json={"events": [1, 2, 3, 4, 5, 6], "T": 5, "T0": 5}).status_code == 422
    assert c.post("/api/fit", json={"events": [1, 2, 3], "T": 10}).status_code == 422


def test_shape_error_names_the_keys():
    from hawkes_detective import univariate as U
    with pytest.raises(ValueError, match='"betas"'):
        U.fit_hawkes(np.arange(1.0, 50.0), 60.0, family="sum_exponential")
    with pytest.raises(ValueError, match='"edges"'):
        U.fit_hawkes(np.arange(1.0, 50.0), 60.0, family="histogram")
