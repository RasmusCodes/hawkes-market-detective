"""Extract every downloaded ITCH day (data/raw/itch/<day>-<venue>/*.gz) into data/processed/itch/<day>-<venue>/.

    python scripts/extract_itch_days.py              # all downloaded days, 4 in parallel
    python scripts/extract_itch_days.py --jobs 6 20190730 20191030

The compressed files are streamed (no decompressed copy on disk); reading each stream to its end also verifies
the gzip CRC-32 and length trailer, which is recorded in the manifest. A day that is already extracted from the
same file is skipped. Per-day logs go to logs/extract_<day>-<venue>.log.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
RAW = ROOT / "data" / "raw" / "itch"
OUT = ROOT / "data" / "processed" / "itch"
LOGS = ROOT / "logs"

from extract_itch import SYMBOLS  # noqa: E402


def one(folder: str) -> dict:
    from hawkes_detective.data.itch import extract
    src = sorted((RAW / folder).glob("*.gz"))[0]
    out = OUT / folder
    man_path = out / "manifest.json"
    if man_path.exists():
        old = json.loads(man_path.read_text(encoding="utf-8"))
        if old.get("source_file") == src.name and old.get("source_bytes") == src.stat().st_size:
            return {"folder": folder, "skipped": True, "counts": old["counts"]}
    LOGS.mkdir(exist_ok=True)
    with open(LOGS / f"extract_{folder}.log", "w", encoding="utf-8") as lf:
        def log(s):
            lf.write(s + "\n")
            lf.flush()
        t0 = time.time()
        man = extract(src, SYMBOLS, out, log=log)
        man["gzip_crc32_verified"] = True       # extract() read the stream to EOF; gzip raises on a bad trailer
        man_path.write_text(json.dumps(man, indent=1), encoding="utf-8")
        log(f"done in {time.time() - t0:.0f}s; counts {man['counts']}")
    return {"folder": folder, "skipped": False, "counts": man["counts"], "seconds": man["seconds"]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("days", nargs="*")
    ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args()
    folders = sorted(p.name for p in RAW.iterdir() if p.is_dir() and any(p.glob("*.gz")))
    if a.days:
        folders = [f for f in folders if f.split("-")[0] in a.days]
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    print("extracting", folders, flush=True)
    bad = []
    with ProcessPoolExecutor(max_workers=a.jobs) as ex:
        futs = {ex.submit(one, f): f for f in folders}
        for fut in as_completed(futs):
            r = fut.result()
            c = r["counts"]
            ok = c["length_mismatch"] == 0 and c["unknown_ref"] == 0 and c.get("trailing_bytes", 0) == 0
            if not ok:
                bad.append(r["folder"])
            print(f"{r['folder']}: {'skipped (already extracted)' if r['skipped'] else 'extracted'}; "
                  f"{c['messages']:,} messages, {c['target_messages']:,} for the study symbols, "
                  f"length mismatches {c['length_mismatch']}, unknown refs {c['unknown_ref']}"
                  + ("" if ok else "  <-- CHECK"), flush=True)
    print("ALL EXTRACTIONS DONE" + (f"; problems in {bad}" if bad else ""), flush=True)
    raise SystemExit(1 if bad else 0)


if __name__ == "__main__":
    main()
