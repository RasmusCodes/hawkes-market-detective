"""Provenance records for every dataset and experiment output.

Each processed dataset gets a manifest entry: source (name/URL, never a local absolute path), licence class,
retrieval time, row counts, a SHA-256 of the processed file, and the code version that built it. Experiment
outputs carry an experiment id, model version, data manifests and timestamps (see export.py).
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
from pathlib import Path

from .. import MODEL_VERSION, __version__

LICENCE_CLASSES = {
    "open": "Public data that may be redistributed (SEC EDGAR, U.S. government works).",
    "exchange_sample": "Free exchange sample file; redistribution not permitted, derived statistics only.",
    "vendor": "Licensed or terms-restricted vendor data (CRSP via WRDS, Yahoo Finance); derived statistics only.",
    "exchange_feed": "Public exchange market-data feed read without a key (Coinbase, Kraken); raw trades stay local, "
                     "derived statistics only.",
    "synthetic": "Simulated by this repository; fully reproducible from the seed.",
}


def utc_now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat()


def sha256_file(path: str | Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def record(name: str, path: str | Path, source: str, licence: str, rows: int, notes: str = "", extra: dict | None = None) -> dict:
    if licence not in LICENCE_CLASSES:
        raise ValueError(licence)
    p = Path(path)
    return {"dataset": name, "file": p.name, "sha256": sha256_file(p) if p.exists() else None, "rows": int(rows),
            "source": source, "licence": licence, "built_utc": utc_now(), "package_version": __version__,
            "model_version": MODEL_VERSION, "notes": notes, **(extra or {})}


def update_manifest(manifest_path: str | Path, entry: dict) -> None:
    p = Path(manifest_path)
    data = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"datasets": {}}
    data["datasets"][entry["dataset"]] = entry
    data["updated_utc"] = utc_now()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=1), encoding="utf-8")
