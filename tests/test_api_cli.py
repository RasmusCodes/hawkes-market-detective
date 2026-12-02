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
