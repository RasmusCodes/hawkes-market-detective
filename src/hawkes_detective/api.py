"""Local HTTP API (FastAPI). Optional: `pip install -e ".[api]"`, then `hawkes-detective serve`.

Endpoints (all JSON unless noted; see docs/API.md):
    GET  /api/health                          liveness + versions
    GET  /api/project                         machine-readable project metadata (project.json)
    GET  /api/experiments                     experiment index (results/index.json)
    GET  /api/experiments/{id}                one experiment record (result.json)
    GET  /api/experiments/{id}/tables/{name}  one result table (CSV)
    POST /api/simulate                        simulate a univariate Hawkes path; returns events + intensity
    POST /api/fit                             fit Poisson / Hawkes models to posted event times
    GET  /api/live/status                     live session status (or a summary of the saved snapshot)
    GET  /api/live/snapshot                   full live snapshot, schema hmd-live-1.0 (aggregates only)
    GET  /api/live/stream                     server-sent events: one status message per second
    GET  /api/live/daily                      latest end-of-day burst alerts (results/live/daily_alerts.json)
The research terminal in web/ is served at / when present. The live endpoints answer from the running session
when the API is started by `hawkes-detective live ... --serve`, and from the saved snapshot otherwise.

(No `from __future__ import annotations` here: FastAPI must see the request models as real classes, not
strings, or it reads them as query parameters.)
"""
import asyncio
import json
from pathlib import Path

import numpy as np

from . import MODEL_VERSION, __version__
from . import diagnostics as Dg
from . import simulate as S
from . import univariate as U
from .baseline import ConstantBaseline, PiecewiseBaseline
from .export import _clean
from .kernels import ExpKernel, PowerLawKernel

ROOT = Path(__file__).resolve().parents[2]


def _snapshot_summary(snap: dict) -> dict:
    keys = ("stream", "label", "n_events", "rate_last_minute", "alert_active", "n_alerts")
    return {"session": snap.get("session"), "mode": snap.get("mode"), "running": False,
            "generated_utc": snap.get("generated_utc"), "from_snapshot": True,
            "streams": [{k: s.get(k) for k in keys} | {"params_version": (s.get("params") or {}).get("version"),
                                                       "branching_ratio": (s.get("params") or {}).get("alpha")}
                        for s in snap.get("streams", [])]}


def create_app(live=None, snapshot_path=None):
    """live: a running live.service.LiveService (optional); snapshot_path: saved snapshot used when there is none."""
    from fastapi import FastAPI, HTTPException, Request
    from fastapi.responses import FileResponse, PlainTextResponse, StreamingResponse
    from fastapi.staticfiles import StaticFiles
    from pydantic import BaseModel, Field

    app = FastAPI(title="Hawkes Market Detective API", version=__version__)
    snap_file = Path(snapshot_path) if snapshot_path else ROOT / "results" / "live" / "session_snapshot.json"

    def saved_snapshot() -> dict:
        if not snap_file.exists():
            raise HTTPException(404, "no live session in this process and no saved snapshot")
        d = json.loads(snap_file.read_text(encoding="utf-8"))
        return d["session"] if isinstance(d.get("session"), dict) else d     # web/data/live.json wraps the snapshot

    @app.get("/api/live/status")
    def live_status():
        return live.status() if live is not None else _snapshot_summary(saved_snapshot())

    @app.get("/api/live/snapshot")
    def live_snapshot():
        return live.snapshot() if live is not None else saved_snapshot()

    @app.get("/api/live/daily")
    def live_daily():
        p = ROOT / "results" / "live" / "daily_alerts.json"
        if not p.exists():
            raise HTTPException(404, "no daily alerts yet; run `hawkes-detective live daily`")
        return json.loads(p.read_text(encoding="utf-8"))

    @app.get("/api/live/stream")
    async def live_stream(request: Request):
        if live is None:
            raise HTTPException(503, "no live session in this process; start one with `hawkes-detective live run --serve`")
        q = live.subscribe()

        async def gen():
            try:
                yield "retry: 3000\n\n"
                yield f"data: {json.dumps(live.status())}\n\n"
                while True:
                    if await request.is_disconnected():
                        break
                    try:
                        msg = await asyncio.wait_for(q.get(), timeout=15)
                    except asyncio.TimeoutError:
                        yield ": keep-alive\n\n"
                        continue
                    yield f"data: {json.dumps(msg)}\n\n"
            finally:
                live.unsubscribe(q)

        return StreamingResponse(gen(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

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
        if not req.T > req.T0:
            raise HTTPException(422, "T must be greater than T0")
        t = np.sort(np.asarray(req.events, dtype=float))
        scored = t[(t >= req.T0) & (t < req.T)]
        if scored.size < 5 or t.size > 200_000:
            raise HTTPException(422, "need between 5 and 200,000 events, at least 5 of them in [T0, T)")
        # Fit on the window's own clock: baseline bin edges start at 0, so times are shifted by T0. Events before
        # T0 are history for the Hawkes models (they excite the window but are not scored).
        span = req.T - req.T0
        sc, hist = scored - req.T0, t[t < req.T0] - req.T0
        edges = np.linspace(0.0, span, req.baseline_bins + 1)
        base = ConstantBaseline() if req.baseline_bins == 1 else PiecewiseBaseline(edges)
        out = {}
        for fam in req.families:
            if fam == "poisson":
                f, past = U.fit_poisson(sc, span, 0.0, baseline=base), sc
            elif fam in ("exponential", "power_law"):
                f = U.fit_hawkes(sc, span, 0.0, family=fam, baseline=base, history=hist if hist.size else None)
                past = np.concatenate([hist, sc])
            else:
                raise HTTPException(422, f"unknown family {fam}")
            xi = Dg.rescaled_gaps(f.model.compensator(past, sc, 0.0))
            s = f.summary() | {"T0": req.T0, "T1": req.T, "baseline_edges": (edges + req.T0).tolist(),
                               "residuals": Dg.residual_report(xi), "qq": Dg.qq_exponential(xi, 100)}
            if fam != "poisson":
                # On the zero bound the model equals Poisson and the kernel's standard errors are undefined (null).
                s["excitation_at_zero"] = bool(s.get("branching_ratio", 0.0) <= 1e-12)
            out[fam] = s
        return _clean(out)

    web = ROOT / "web"
    if (web / "index.html").exists():
        app.mount("/", StaticFiles(directory=web, html=True), name="web")
    else:
        @app.get("/")
        def root():
            return FileResponse(ROOT / "README.md")

    return app
