"""Re-extract an ITCH file with the current extractor and compare every output array with a reference extraction.

    python scripts/verify_itch_extract.py --file <ITCH file, raw or .gz> --reference data/processed/itch/20191230-nasdaq

Used to check that the streaming (.gz) path and the memory-mapped path give byte-identical trades, quotes and
crosses on a real exchange day. Writes data/processed/itch/verification/<file name>.json (git-ignored).
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hawkes_detective.data.itch import extract  # noqa: E402

PARTS = ("trades", "quotes", "crosses")


def compare(new: Path, ref: Path, symbols: list[str]) -> dict:
    out = {}
    for s in symbols:
        rows = {}
        for part in PARTS:
            a_p, b_p = new / f"{s}_{part}.npz", ref / f"{s}_{part}.npz"
            if not a_p.exists() or not b_p.exists():
                rows[part] = "missing" if a_p.exists() != b_p.exists() else "absent in both"
                continue
            with np.load(a_p) as a, np.load(b_p) as b:
                same = sorted(a.files) == sorted(b.files) and all(
                    a[k].dtype == b[k].dtype and np.array_equal(a[k], b[k]) for k in a.files)
                rows[part] = {"identical": bool(same), "rows": int(a[a.files[0]].shape[0])}
        out[s] = rows
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--reference", required=True)
    ap.add_argument("--keep", default="", help="folder to keep the new extraction in (default: temporary)")
    a = ap.parse_args()
    ref = Path(a.reference)
    ref_man = json.loads((ref / "manifest.json").read_text(encoding="utf-8"))
    symbols = sorted(ref_man["symbols"])
    work = Path(a.keep) if a.keep else Path(tempfile.mkdtemp(prefix="itch_verify_"))
    t0 = time.time()
    man = extract(a.file, symbols, work, log=lambda s: print(s, flush=True))
    cmp = compare(work, ref, symbols)
    ok = all(isinstance(v, dict) and v["identical"] for rows in cmp.values() for v in rows.values())
    counts_same = all(man["counts"].get(k) == v for k, v in ref_man["counts"].items())
    summary = {"file": Path(a.file).name, "compressed": man["compressed"], "reference": ref.name,
               "seconds": round(time.time() - t0, 1), "symbols": len(symbols), "all_arrays_identical": ok,
               "reference_counts_reproduced": counts_same, "counts": man["counts"],
               "reference_counts": ref_man["counts"], "per_symbol": cmp,
               "checked_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    dst = ROOT / "data" / "processed" / "itch" / "verification" / f"{Path(a.file).name}.json"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(json.dumps(summary, indent=1), encoding="utf-8")
    if not a.keep:
        shutil.rmtree(work, ignore_errors=True)
    print(json.dumps({k: summary[k] for k in ("file", "compressed", "seconds", "symbols", "all_arrays_identical",
                                               "reference_counts_reproduced", "counts")}), flush=True)
    raise SystemExit(0 if ok and counts_same else 1)


if __name__ == "__main__":
    main()
