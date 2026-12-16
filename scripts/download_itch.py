"""Download the Nasdaq TotalView-ITCH 5.0 sample days used by the multi-day study (free public files).

    python scripts/download_itch.py            # all days listed below, resumable, sizes verified
    python scripts/download_itch.py --verify   # sizes vs the server, local MD5/SHA-256, published .md5sum if served

Each file goes into its own folder data/raw/itch/<day>-<venue>/ (git-ignored; not redistributable). Files stay
compressed: scripts/extract_itch.py reads the .gz stream directly.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "itch"
BASE = "https://emi.nasdaq.com/ITCH"
UA = {"User-Agent": "hawkes-market-detective research script"}
FILES = [  # (day, venue, folder, file name) - small first so extraction can start early
    ("20190730", "nasdaq", "Nasdaq%20ITCH", "07302019.NASDAQ_ITCH50.gz"),
    ("20190730", "bx", "Nasdaq%20BX%20ITCH", "20190730.BX_ITCH_50.gz"),
    ("20191030", "nasdaq", "Nasdaq%20ITCH", "10302019.NASDAQ_ITCH50.gz"),
    ("20191030", "bx", "Nasdaq%20BX%20ITCH", "20191030.BX_ITCH_50.gz"),
    ("20190830", "nasdaq", "Nasdaq%20ITCH", "08302019.NASDAQ_ITCH50.gz"),
    ("20190830", "bx", "Nasdaq%20BX%20ITCH", "20190830.BX_ITCH_50.gz"),
    ("20190130", "nasdaq", "Nasdaq%20ITCH", "01302019.NASDAQ_ITCH50.gz"),
    ("20190130", "bx", "Nasdaq%20BX%20ITCH", "20190130.BX_ITCH_50.gz"),
    ("20190327", "nasdaq", "Nasdaq%20ITCH", "03272019.NASDAQ_ITCH50.gz"),
    ("20190327", "bx", "Nasdaq%20BX%20ITCH", "20190327.BX_ITCH_50.gz"),
    ("20200130", "nasdaq", "Nasdaq%20ITCH", "01302020.NASDAQ_ITCH50.gz"),
    ("20200130", "bx", "Nasdaq%20BX%20ITCH", "20200130.BX_ITCH_50.gz"),
]


def download(url: str, dst: Path, log=print) -> int:
    head = requests.head(url, headers=UA, timeout=60, allow_redirects=True)
    head.raise_for_status()
    total = int(head.headers["Content-Length"])
    have = dst.stat().st_size if dst.exists() else 0
    if have == total:
        log(f"  have {dst.name} ({total / 1e9:.3f} GB)")
        return total
    if have > total:
        raise SystemExit(f"{dst} is larger than the server's file; move it aside")
    headers = dict(UA)
    if have:
        headers["Range"] = f"bytes={have}-"
    t0, last = time.time(), time.time()
    with requests.get(url, headers=headers, stream=True, timeout=120) as r:
        r.raise_for_status()
        if have and r.status_code != 206:
            raise SystemExit("server ignored the Range request; delete the partial file and retry")
        with open(dst, "ab") as f:
            for chunk in r.iter_content(chunk_size=8 << 20):
                f.write(chunk)
                have += len(chunk)
                if time.time() - last > 30:
                    rate = (have / 1e6) / max(time.time() - t0, 1e-9)
                    log(f"  {dst.name}: {have / 1e9:.2f}/{total / 1e9:.2f} GB ({rate:.1f} MB/s)")
                    last = time.time()
    if dst.stat().st_size != total:
        raise SystemExit(f"{dst.name}: size {dst.stat().st_size} != {total}")
    log(f"  done {dst.name} ({total / 1e9:.3f} GB) in {time.time() - t0:.0f}s")
    return total


def download_with_retries(url: str, dst: Path, log=print, attempts: int = 40) -> int:
    """Network drops and DNS hiccups are routine over a 30 GB transfer: back off and resume from the partial file."""
    for k in range(1, attempts + 1):
        try:
            return download(url, dst, log)
        except requests.exceptions.RequestException as e:
            wait = min(300, 10 * 2 ** min(k - 1, 5))
            log(f"  attempt {k} failed ({type(e).__name__}); retrying in {wait}s")
            time.sleep(wait)
    raise SystemExit(f"giving up on {url} after {attempts} attempts")


def digests(path: Path, block: int = 16 << 20) -> tuple[str, str]:
    md5, sha = hashlib.md5(), hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(block):
            md5.update(chunk)
            sha.update(chunk)
    return md5.hexdigest(), sha.hexdigest()


def verify(manifest: dict, manifest_path: Path, log=print) -> bool:
    """Size against the server, local MD5/SHA-256, and Nasdaq's .md5sum where the server actually serves it.

    The listing shows a .md5sum next to every file, but the web server answers 404 for that extension, so in
    practice the end-to-end check is the gzip CRC-32 verified when extract() reads the whole stream.
    """
    def http(method, url):
        for k in range(8):
            try:
                return requests.request(method, url, headers=UA, timeout=120, allow_redirects=True)
            except requests.exceptions.RequestException as e:
                log(f"  {method} {url.rsplit('/', 1)[-1]}: {type(e).__name__}, retry {k + 1}")
                time.sleep(15 * (k + 1))
        raise SystemExit(f"server not reachable for {url}")

    ok = True
    for day, venue, folder, name in FILES:
        key = f"{day}-{venue}"
        dst = RAW / key / name
        if not dst.exists():
            log(f"  {key}: not downloaded")
            ok = False
            continue
        prev = manifest.get(key, {})
        if prev.get("size_match") and prev.get("sha256_local") and prev.get("bytes_server") == dst.stat().st_size \
                and "--force" not in sys.argv:
            log(f"  {key}: checked before (size OK, sha256 {prev['sha256_local'][:16]})")
            continue
        url = f"{BASE}/{folder}/{name}"
        total = int(http("HEAD", url).headers["Content-Length"])
        size_ok = dst.stat().st_size == total
        md5, sha = digests(dst)
        r = http("GET", url + ".md5sum")
        m = re.search(r"\b([0-9a-fA-F]{32})\b", r.text) if r.status_code == 200 else None
        published = m.group(1).lower() if m else None
        md5_ok = None if published is None else published == md5
        ok &= size_ok and md5_ok is not False
        manifest.setdefault(key, {"file": name})
        manifest[key].update({"bytes_server": total, "size_match": size_ok, "md5_local": md5, "sha256_local": sha,
                              "md5sum_http_status": r.status_code, "md5_published": published, "md5_match": md5_ok,
                              "checked_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
        manifest_path.write_text(json.dumps(manifest, indent=1), encoding="utf-8")
        md5_txt = "not served" if published is None else ("match" if md5_ok else "MISMATCH")
        log(f"  {key}: size {'OK' if size_ok else 'MISMATCH'}, published md5 {md5_txt} (HTTP {r.status_code}), "
            f"sha256 {sha[:16]}")
    return ok


def main():
    log = lambda s: print(s, flush=True)  # noqa: E731
    manifest_path = RAW / "downloads.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    if "--verify" in sys.argv:
        good = verify(manifest, manifest_path, log)
        log("ALL FILES CHECK OUT" if good else "PROBLEMS - see above")
        raise SystemExit(0 if good else 1)
    for day, venue, folder, name in FILES:
        if len(sys.argv) > 1 and day not in sys.argv[1:]:
            continue
        d = RAW / f"{day}-{venue}"
        d.mkdir(parents=True, exist_ok=True)
        url = f"{BASE}/{folder}/{name}"
        size = download_with_retries(url, d / name, log)
        manifest[f"{day}-{venue}"] = {"file": name, "url": url, "bytes": size, "downloaded_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        manifest_path.write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    log("ALL DOWNLOADS DONE")


if __name__ == "__main__":
    main()
