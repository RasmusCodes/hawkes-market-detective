"""Standardised, machine-readable experiment outputs (JSON + CSV).

Every experiment writes results/experiments/<EXPERIMENT_ID>/result.json with

    schema, experiment_id, title, question, result_kind (synthetic | historical | out_of_sample | backtest | live),
    oos (bool), costs, created_utc, package_version, model_version, git_commit, data (provenance of every dataset
    used: name, sha256, source, licence, rows), parameters, metrics (flat numbers), verdict, notes, tables (file
    names of the CSV tables written next to it)

and updates results/index.json. results/terminal_experiments.json mirrors the index in the format of the quant
terminal SDK (explicit out-of-sample / cost / period / verdict fields). JSON Schemas live in schemas/.
"""
from __future__ import annotations

import json
import math
import os
import subprocess
import time
from contextlib import contextmanager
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


def _write_text(path: Path, text: str, attempts: int = 50) -> None:
    """Write atomically: a reader never sees a half-written file. On Windows the final rename fails while another
    process has the target open, so it is retried for up to about 5 seconds."""
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    for i in range(attempts):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if i == attempts - 1:
                raise
            time.sleep(0.1)


@contextmanager
def _index_lock(timeout: float = 120.0, stale: float = 600.0):
    """Serialise the read-modify-write of results/index.json between processes (two studies run at once would
    otherwise drop each other's entries). The lock is a file created with O_EXCL; one older than `stale` seconds is
    left over from a killed run and is taken over."""
    lock = RESULTS / ".index.lock"
    RESULTS.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + timeout
    while True:
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
            break
        except FileExistsError:
            try:
                if time.time() - lock.stat().st_mtime > stale:
                    os.replace(lock, lock.with_name(f".index.lock.stale.{os.getpid()}"))
                    os.remove(lock.with_name(f".index.lock.stale.{os.getpid()}"))
                    continue
            except FileNotFoundError:
                continue
            if time.monotonic() > deadline:
                raise TimeoutError(f"{lock} held by another process for more than {timeout:.0f} s")
            time.sleep(0.05)
    try:
        yield
    finally:
        try:
            os.remove(lock)
        except FileNotFoundError:
            pass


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
    with _index_lock():
        idx_path = RESULTS / "index.json"
        idx = (json.loads(idx_path.read_text(encoding="utf-8")) if idx_path.exists()
               else {"schema": SCHEMA, "experiments": []})
        before = json.loads(json.dumps(_clean(idx["experiments"])))
        exps = [e for e in idx["experiments"] if e["experiment_id"] != rec["experiment_id"]]
        exps.append({k: rec[k] for k in ("experiment_id", "title", "question", "result_kind", "oos", "verdict",
                                         "created_utc", "git_commit", "period", "costs")}
                    | {"metrics": rec["metrics"], "path": f"experiments/{rec['experiment_id']}/result.json"})
        exps.sort(key=lambda e: e["experiment_id"])
        exps = json.loads(json.dumps(_clean(exps)))
        if exps != before:
            idx["experiments"] = exps
            idx["updated_utc"] = utc_now()
            _write_text(idx_path, json.dumps(_clean(idx), indent=1))
        write_terminal_mirror(exps)


# Headline statistics under the names the quant terminal reads (t_stat, p_value, auc; hit_rate in percent). Only
# where an experiment has a genuine single headline test. Entries are (alias, metric key[, scale]) from the record's
# metrics, or (alias, "table", csv name, column, "min" | "max", rows) from one of its tables, where rows "new" keeps
# the six addendum days. For experiments judged series by series, the headline is the weakest series: the largest
# Holm-adjusted p-value and the smallest t-statistic. Experiments judged by counts or shares carry no alias.
TERMINAL_HEADLINE = {
    "HMD-L1-LIVE-CRYPTO": [("t_stat", "nw_t_min")],
    "HMD-M1-ITCH-MID": [("p_value", "table", "by_day_symbol", "H1_vs_P1_p_holm", "max", "new"),
                        ("t_stat", "table", "by_day_symbol", "H1_vs_P1_t", "min", "new")],
    "HMD-M1-ITCH-TRADES": [("p_value", "table", "by_day_symbol", "H1_vs_P1_p_holm", "max", "new"),
                           ("t_stat", "table", "by_day_symbol", "H1_vs_P1_t", "min", "new")],
    "HMD-M3-ITCH-DAYS": [("auc", "median_auc_hawkes_new")],
    "HMD-M5-ITCH-BX-DAYS": [("t_stat", "pooled_nw_t_new")],
    "HMD-M6-PLACEBO": [("p_value", "max_placebo_p")],
    "HMD-M7-ITCH-TRANSFER": [("t_stat", "pooled_nw_t")],
    "HMD-Q1-ITCH-MID": [("p_value", "table", "by_symbol", "H1_vs_P1_p_holm", "max", None),
                        ("t_stat", "table", "by_symbol", "H1_vs_P1_t", "min", None)],
    "HMD-Q1-ITCH-TRADES": [("p_value", "table", "by_symbol", "H1_vs_P1_p_holm", "max", None),
                           ("t_stat", "table", "by_symbol", "H1_vs_P1_t", "min", None)],
    "HMD-Q3-DAILY": [("t_stat", "test_t_hawkes_vs_ewma"), ("p_value", "test_p_hawkes_vs_ewma")],
    "HMD-Q3-ITCH": [("auc", "median_auc_hawkes")],
    "HMD-Q4-DAILY": [("t_stat", "oos_test_t_network_vs_own")],
    "HMD-Q5-DAILY": [("t_stat", "pooled_fresh_t")],
    "HMD-Q5-ITCH-BX": [("t_stat", "pooled_nw_t")],
    # R2: the pooled t without the stock whose carried-forward Poisson rate is zero (the full-universe t is that one
    # stock's artifact, see the record's verdict)
    "HMD-R2-PIT-UNIVERSE": [("t_stat", "nondegenerate_pooled_t_H1_vs_P1")],
    "HMD-R3-VOLUME-DAILY": [("t_stat", "pooled_t_logscore_gain"), ("p_value", "pooled_p_logscore_gain")],
    "HMD-R3-VOLUME-ITCH": [("p_value", "sign_test_p_hawkes_x_size_vs_ewma_shares")],
    "HMD-R4-TSM-DAILY": [("t_stat", "oos_test_t_network_vs_own")],
    "HMD-X1-BASELINE": [("p_value", "full_day_sign_test_p")],
    "HMD-X1-BASELINE-DAYS": [("p_value", "full_day_sign_test_p_new")],
    "HMD-X2-DIRECTION-DAILY": [("t_stat", "test_pooled_t"), ("hit_rate", "test_median_hit_rate", 100.0)],
    "HMD-X2-DIRECTION-DAYS": [("t_stat", "t_net_new"), ("hit_rate", "median_hit_rate_model_new", 100.0)],
    "HMD-X2-DIRECTION-ITCH": [("hit_rate", "median_hit_rate_model", 100.0)],
    "HMD-X3-ALERTS-DAILY": [("t_stat", "test_precision_diff_z")],
    "HMD-X4-CREDIT": [("t_stat", "t_H1_vs_P1_first")],
    "HMD-X4-NEWS": [("t_stat", "earnings_t_H1s_vs_P1s")],
}
TERMINAL_KIND = {"synthetic": "synthetic_demo", "historical": "statistical_study", "out_of_sample": "statistical_study",
            "backtest": "historical_backtest", "live": "live"}
ORIGINAL_ITCH_DAY = 20191230


def _headline(e: dict) -> dict:
    """Headline aliases for one index entry; a Yahoo-only re-run (id ending in -YF) uses its CRSP study's spec."""
    out = {}
    for spec in TERMINAL_HEADLINE.get(e["experiment_id"].removesuffix("-YF"), []):
        alias = spec[0]
        if len(spec) >= 2 and spec[1] == "table":
            _, _, name, col, how, rows = spec
            p = RESULTS / "experiments" / e["experiment_id"] / f"{name}.csv"
            if not p.exists():
                continue
            df = pd.read_csv(p)
            if rows == "new":
                df = df[df["day"] != ORIGINAL_ITCH_DAY]
            v = df[col].max() if how == "max" else df[col].min()
        else:
            v = (e.get("metrics") or {}).get(spec[1])
            if v is not None and len(spec) == 3:
                v = v * spec[2]
        if isinstance(v, (int, float, np.floating)) and v is not None and math.isfinite(float(v)):
            out[alias] = float(v)
    return out


def write_terminal_mirror(exps: list[dict]) -> None:
    """results/terminal_experiments.json in the format of the quant terminal SDK (terminal_sdk.log_experiment).

    The terminal reads `metrics` with its own vocabulary, so each entry carries the headline aliases above next to
    the record's own numeric metrics, and the terminal's result kinds (statistical_study, historical_backtest, live,
    synthetic_demo). Written only when its content changes."""
    qt = []
    for e in exps:
        m = {k: v for k, v in (e.get("metrics") or {}).items() if isinstance(v, (int, float)) and not isinstance(v, bool)}
        m = _headline(e) | m
        qt.append({"name": f"{e['experiment_id']}: {e['title']}", "metrics": m, "oos": e["oos"],
                    "costs": "stated" if e["costs"] not in ("not applicable", "", None) else "not applicable",
                    "costs_detail": e["costs"], "result_kind": TERMINAL_KIND.get(e["result_kind"], e["result_kind"]),
                    "period": e.get("period", ""), "hypothesis": e["question"], "verdict": e["verdict"],
                    "dataset": e["experiment_id"].split("-")[1] if "-" in e["experiment_id"] else "",
                    "logged": e["created_utc"]})
    text = json.dumps(_clean(qt), indent=1)
    path = RESULTS / "terminal_experiments.json"
    if not path.exists() or path.read_text(encoding="utf-8").replace("\r\n", "\n") != text:
        _write_text(path, text)
