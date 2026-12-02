"""Local HTTP API (FastAPI). Optional: `pip install -e ".[api]"`, then `hawkes-detective serve`.

Endpoints (all JSON unless noted; see docs/API.md):
    GET  /api/health                          liveness + versions
    GET  /api/project                         machine-readable project metadata (project.json)
    GET  /api/experiments                     experiment index (results/index.json)
    GET  /api/experiments/{id}                one experiment record (result.json)
    GET  /api/experiments/{id}/tables/{name}  one result table (CSV)
    POST /api/simulate                        simulate a univariate Hawkes path; returns events + intensity
    POST /api/fit                             fit Poisson / Hawkes models to posted event times
The research terminal in web/ is served at / when present.

(No `from __future__ import annotations` here: FastAPI must see the request models as real classes, not
strings, or it reads them as query parameters.)
"""
import json
from pathlib import Path

import numpy as np

from . import MODEL_VERSION, __version__
from . import diagnostics as Dg
from . import simulate as S
from . import univariate as U
from .baseline import ConstantBaseline, PiecewiseBaseline
from .kernels import ExpKernel, PowerLawKernel

ROOT = Path(__file__).resolve().parents[2]


def create_app():
    from fastapi import FastAPI, HTTPException
    from fastapi.responses import FileResponse, PlainTextResponse
    from fastapi.staticfiles import StaticFiles
    from pydantic import BaseModel, Field

    app = FastAPI(title="Hawkes Market Detective API", version=__version__)

    class SimRequest(BaseModel):
        family: str = Field("exponential", pattern="^(exponential|power_law)$")
        mu: float = Field(0.5, gt=0, le=1000)
        alpha: float = Field(0.6, ge=0, lt=1)
        beta: float = Field(2.0, gt=0, le=1e6)
        c: float = Field(0.1, gt=0)
        theta: float = Field(1.0, gt=0)
        T: float = Field(200.0, gt=0, le=1e6)
        seed: int = 1
        grid_points: int = Field(800, ge=10, le=5000)

    class FitRequest(BaseModel):
        events: list[float]
        T: float = Field(..., gt=0)
        T0: float = 0.0
        families: list[str] = ["poisson", "exponential"]
        baseline_bins: int = Field(1, ge=1, le=48)

    @app.get("/api/health")
    def health():
        return {"status": "ok", "package_version": __version__, "model_version": MODEL_VERSION}

    @app.get("/api/project")
    def project():
        return json.loads((ROOT / "project.json").read_text(encoding="utf-8"))

    @app.get("/api/experiments")
    def experiments():
        p = ROOT / "results" / "index.json"
        if not p.exists():
            raise HTTPException(404, "no results yet; run scripts/run_research.py")
        return json.loads(p.read_text(encoding="utf-8"))

    @app.get("/api/experiments/{exp_id}")
    def experiment(exp_id: str):
        p = ROOT / "results" / "experiments" / exp_id / "result.json"
        if not p.exists() or ".." in exp_id:
            raise HTTPException(404, "unknown experiment")
        return json.loads(p.read_text(encoding="utf-8"))

    @app.get("/api/experiments/{exp_id}/tables/{name}", response_class=PlainTextResponse)
    def table(exp_id: str, name: str):
        p = ROOT / "results" / "experiments" / exp_id / f"{name}.csv"
        if not p.exists() or ".." in exp_id or ".." in name:
            raise HTTPException(404, "unknown table")
        return p.read_text(encoding="utf-8")

    @app.post("/api/simulate")
    def simulate(req: SimRequest):
        rng = np.random.default_rng(req.seed)
        k = ExpKernel(req.alpha, req.beta) if req.family == "exponential" else PowerLawKernel(req.alpha, req.c, req.theta)
        sample = S.simulate_hawkes_branching(req.mu, k, req.T, rng, burn_in=min(req.T, 50.0 / max(req.mu, 1e-9)))
        if sample.times.size > 200_000:
            raise HTTPException(413, "too many events; lower T, mu or alpha")
        m = U.HawkesModel.from_kernel(req.mu, k)
        grid = np.linspace(0, req.T, req.grid_points)
        return {"events": sample.times.tolist(), "parent": sample.parent.tolist(), "generation": sample.generation.tolist(),
                "grid": grid.tolist(), "intensity": m.intensity(sample.times, grid).tolist(),
                "branching_ratio": req.alpha, "stationary_rate": req.mu / (1 - req.alpha)}

    @app.post("/api/fit")
    def fit(req: FitRequest):
        t = np.sort(np.asarray(req.events, dtype=float))
        if t.size < 5 or t.size > 200_000:
            raise HTTPException(422, "need between 5 and 200,000 events")
        base = ConstantBaseline() if req.baseline_bins == 1 else PiecewiseBaseline(
            np.linspace(req.T0, req.T, req.baseline_bins + 1) - req.T0)
        out = {}
        for fam in req.families:
            if fam == "poisson":
                f = U.fit_poisson(t, req.T, req.T0, baseline=base)
            elif fam in ("exponential", "power_law"):
                f = U.fit_hawkes(t, req.T, req.T0, family=fam, baseline=base)
            else:
                raise HTTPException(422, f"unknown family {fam}")
            sc = t[(t >= req.T0) & (t < req.T)]
            xi = Dg.rescaled_gaps(f.model.compensator(t, sc, req.T0))
            out[fam] = f.summary() | {"residuals": Dg.residual_report(xi), "qq": Dg.qq_exponential(xi, 100)}
        return out

    web = ROOT / "web"
    if (web / "index.html").exists():
        app.mount("/", StaticFiles(directory=web, html=True), name="web")
    else:
        @app.get("/")
        def root():
            return FileResponse(ROOT / "README.md")

    return app
