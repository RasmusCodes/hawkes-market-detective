"""Standardised, machine-readable experiment outputs (JSON + CSV).

Every experiment writes results/experiments/<EXPERIMENT_ID>/result.json with

    schema, experiment_id, title, question, result_kind (synthetic | historical | out_of_sample | backtest),
    oos (bool), costs, created_utc, package_version, model_version, git_commit, data (provenance of every dataset
    used: name, sha256, source, licence, rows), parameters, metrics (flat numbers), verdict, notes, tables (file
    names of the CSV tables written next to it)

and updates results/index.json. results/rts_experiments.json mirrors the index in the format of the RTS quant
terminal SDK (explicit out-of-sample / cost / period / verdict fields). JSON Schemas live in schemas/.
"""
from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd

from . import MODEL_VERSION, __version__
from .data.provenance import utc_now

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "results"
SCHEMA = "hmd-result-1.0"


def git_commit() -> str | None:
    try:
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True, timeout=10)
        return out.stdout.strip() or None
    except Exception:
        return None


def _clean(x):
    """JSON-safe: numpy scalars to Python, NaN/inf to None, recursively."""
    if isinstance(x, dict):
        return {str(k): _clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_clean(v) for v in x]
    if isinstance(x, np.ndarray):
        return _clean(x.tolist())
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.floating, float)):
        v = float(x)
        return None if (math.isnan(v) or math.isinf(v)) else v
    if isinstance(x, (np.bool_,)):
        return bool(x)
    if isinstance(x, (pd.Timestamp,)):
        return x.isoformat()
    return x


def data_provenance(names: list[str]) -> list[dict]:
    man = ROOT / "data" / "manifest.json"
    if not man.exists():
        return [{"dataset": n, "note": "manifest not available"} for n in names]
    d = json.loads(man.read_text(encoding="utf-8")).get("datasets", {})
    out = []
    for n in names:
        e = d.get(n)
        out.append({k: e.get(k) for k in ("dataset", "file", "sha256", "rows", "source", "licence", "built_utc", "notes")}
                   if e else {"dataset": n, "note": "not in manifest"})
    return out


def write_experiment(experiment_id: str, title: str, question: str, result_kind: str, oos: bool, datasets: list[str],
                     parameters: dict, metrics: dict, verdict: str, notes: str = "", tables: dict | None = None,
                     costs: str = "not applicable", period: str = "", extra: dict | None = None,
                     synthetic: bool = False) -> Path:
    folder = RESULTS / "experiments" / experiment_id
    folder.mkdir(parents=True, exist_ok=True)
    table_files = []
    for name, df in (tables or {}).items():
        f = folder / f"{name}.csv"
        df.to_csv(f, index=False, float_format="%.10g", lineterminator="\n")
        table_files.append(f.name)
    rec = {"schema": SCHEMA, "experiment_id": experiment_id, "title": title, "question": question,
           "result_kind": result_kind, "oos": bool(oos), "costs": costs, "period": period,
           "created_utc": utc_now(), "package_version": __version__, "model_version": MODEL_VERSION,
           "git_commit": git_commit(),
           "data": [{"dataset": "synthetic", "licence": "synthetic"}] if synthetic else data_provenance(datasets),
           "parameters": parameters, "metrics": metrics, "verdict": verdict, "notes": notes, "tables": table_files}
    if extra:
        rec["extra"] = extra
    (folder / "result.json").write_text(json.dumps(_clean(rec), indent=1), encoding="utf-8")
    _update_index(rec)
    return folder / "result.json"


def _update_index(rec: dict) -> None:
    idx_path = RESULTS / "index.json"
    idx = json.loads(idx_path.read_text(encoding="utf-8")) if idx_path.exists() else {"schema": SCHEMA, "experiments": []}
    idx["experiments"] = [e for e in idx["experiments"] if e["experiment_id"] != rec["experiment_id"]]
    idx["experiments"].append({k: rec[k] for k in ("experiment_id", "title", "question", "result_kind", "oos", "verdict",
                                                   "created_utc", "git_commit", "period", "costs")}
                              | {"metrics": rec["metrics"], "path": f"experiments/{rec['experiment_id']}/result.json"})
    idx["experiments"].sort(key=lambda e: e["experiment_id"])
    idx["updated_utc"] = utc_now()
    idx_path.write_text(json.dumps(_clean(idx), indent=1), encoding="utf-8")
    # mirror for the RTS quant terminal SDK (results/rts_experiments.json)
    rts = []
    for e in idx["experiments"]:
        m = {k: v for k, v in (e.get("metrics") or {}).items() if isinstance(v, (int, float)) and v is not None}
        rts.append({"name": f"{e['experiment_id']}: {e['title']}", "metrics": m, "oos": e["oos"], "costs": e["costs"],
                    "result_kind": e["result_kind"], "period": e.get("period", ""), "hypothesis": e["question"],
                    "verdict": e["verdict"], "dataset": e["experiment_id"].split("-")[1] if "-" in e["experiment_id"] else "",
                    "logged": e["created_utc"]})
    (RESULTS / "rts_experiments.json").write_text(json.dumps(_clean(rts), indent=1), encoding="utf-8")
