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


VOLATILE = ("created_utc", "git_commit")   # differ between runs of identical code on identical data


def _stable(rec: dict) -> dict:
    return {k: v for k, v in rec.items() if k not in VOLATILE}


def _write_text(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8", newline="\n")


def write_experiment(experiment_id: str, title: str, question: str, result_kind: str, oos: bool, datasets: list[str],
                     parameters: dict, metrics: dict, verdict: str, notes: str = "", tables: dict | None = None,
                     costs: str = "not applicable", period: str = "", extra: dict | None = None,
                     synthetic: bool = False) -> Path:
    """Write one experiment record and its tables; idempotent.

    If a record already exists and everything except its timestamp and commit is identical (same protocol, data
    provenance, metrics, verdict and byte-identical tables), nothing is rewritten: a re-run that reproduces the
    published numbers leaves the repository unchanged, and the record keeps the commit that first produced it.
    """
    folder = RESULTS / "experiments" / experiment_id
    folder.mkdir(parents=True, exist_ok=True)
    csv_text = {f"{name}.csv": df.to_csv(index=False, float_format="%.10g", lineterminator="\n")
                for name, df in (tables or {}).items()}
    rec = {"schema": SCHEMA, "experiment_id": experiment_id, "title": title, "question": question,
           "result_kind": result_kind, "oos": bool(oos), "costs": costs, "period": period,
           "created_utc": utc_now(), "package_version": __version__, "model_version": MODEL_VERSION,
           "git_commit": git_commit(),
           "data": [{"dataset": "synthetic", "licence": "synthetic"}] if synthetic else data_provenance(datasets),
           "parameters": parameters, "metrics": metrics, "verdict": verdict, "notes": notes, "tables": list(csv_text)}
    if extra:
        rec["extra"] = extra
    rec = json.loads(json.dumps(_clean(rec)))            # the exact form it will have on disk
    path = folder / "result.json"
    if path.exists():
        old = json.loads(path.read_text(encoding="utf-8"))
        same_tables = all((folder / n).exists() and (folder / n).read_bytes().replace(b"\r\n", b"\n") == t.encode("utf-8")
                          for n, t in csv_text.items())
        if _stable(old) == _stable(rec) and same_tables:
            _update_index(old)
            return path
    for name, text in csv_text.items():
        _write_text(folder / name, text)
    _write_text(path, json.dumps(rec, indent=1))
    _update_index(rec)
    return path


def _update_index(rec: dict) -> None:
    idx_path = RESULTS / "index.json"
    idx = json.loads(idx_path.read_text(encoding="utf-8")) if idx_path.exists() else {"schema": SCHEMA, "experiments": []}
    before = json.loads(json.dumps(_clean(idx["experiments"])))
    exps = [e for e in idx["experiments"] if e["experiment_id"] != rec["experiment_id"]]
    exps.append({k: rec[k] for k in ("experiment_id", "title", "question", "result_kind", "oos", "verdict",
                                     "created_utc", "git_commit", "period", "costs")}
                | {"metrics": rec["metrics"], "path": f"experiments/{rec['experiment_id']}/result.json"})
    exps.sort(key=lambda e: e["experiment_id"])
    exps = json.loads(json.dumps(_clean(exps)))
    if exps == before and (RESULTS / "rts_experiments.json").exists():
        return                                           # nothing changed: keep both files byte for byte
    idx["experiments"] = exps
    idx["updated_utc"] = utc_now()
    _write_text(idx_path, json.dumps(_clean(idx), indent=1))
    # mirror for the RTS quant terminal SDK (results/rts_experiments.json)
    rts = []
    for e in idx["experiments"]:
        m = {k: v for k, v in (e.get("metrics") or {}).items() if isinstance(v, (int, float)) and v is not None}
        rts.append({"name": f"{e['experiment_id']}: {e['title']}", "metrics": m, "oos": e["oos"], "costs": e["costs"],
                    "result_kind": e["result_kind"], "period": e.get("period", ""), "hypothesis": e["question"],
                    "verdict": e["verdict"], "dataset": e["experiment_id"].split("-")[1] if "-" in e["experiment_id"] else "",
                    "logged": e["created_utc"]})
    _write_text(RESULTS / "rts_experiments.json", json.dumps(_clean(rts), indent=1))
