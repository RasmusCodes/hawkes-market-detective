"""Streaming extractor for Nasdaq TotalView-ITCH 5.0 files: trades and top-of-book for selected symbols.

Nasdaq publishes full-day ITCH sample files (https://emi.nasdaq.com/ITCH/). Each message is preceded by a
2-byte big-endian length; every message starts with type (1 byte), stock locate (2), tracking number (2) and a
6-byte timestamp in nanoseconds since midnight (US Eastern). Because every message carries the stock locate,
messages of other symbols are skipped after reading three bytes, which keeps a pure-Python pass over a
270-million-message day practical (a few minutes) with constant memory.

For the selected symbols the extractor rebuilds the Nasdaq order book (A/F add, E/C execute, X cancel, D delete,
U replace) to obtain:
  * trades: every execution (E at the resting order's price, C at its execution price when printable,
    P = executions against non-displayed orders), with the aggressor side inferred from the resting side
    (P messages carry no usable side since 2014: aggressor = 0);
  * quotes: Nasdaq best bid / best ask after every change (Nasdaq's own book, not the NBBO);
  * crosses: opening/closing auction prints (Q), kept apart from continuous trading.

Message layouts follow the TotalView-ITCH 5.0 specification; the hft-sim project validated the same file
(0 inconsistencies in a full book rebuild), and ``extract`` re-checks the length of every parsed message.

Input can be the decompressed file (read through a memory map) or the published ``.gz`` file, which is
decompressed in fixed-size chunks; a message cut by a chunk boundary is carried into the next chunk, so the
two paths produce byte-identical output (tests/test_itch.py checks this with chunks as small as one byte).
"""
from __future__ import annotations

import gzip
import heapq
import json
import mmap
import struct
import time
from pathlib import Path

import numpy as np

__all__ = ["extract", "EXPECTED_LEN"]

EXPECTED_LEN = {ord("S"): 12, ord("R"): 39, ord("A"): 36, ord("F"): 40, ord("E"): 31, ord("C"): 36, ord("X"): 23,
                ord("D"): 19, ord("U"): 35, ord("P"): 44, ord("Q"): 40}

_TS = struct.Struct(">HI")
_A = struct.Struct(">QcI8sI")
_E = struct.Struct(">QIQ")
_C = struct.Struct(">QIQcI")
_X = struct.Struct(">QI")
_D = struct.Struct(">Q")
_U = struct.Struct(">QQII")
_P = struct.Struct(">QcI8sIQ")
_Q = struct.Struct(">Q8sIQc")
_R = struct.Struct(">8s")


def extract(path: str | Path, symbols: list[str], out_dir: str | Path, progress_every: int = 25_000_000,
            log=print, chunk_bytes: int = 1 << 26) -> dict:
    """Stream the file once and write <out_dir>/<SYM>_trades.npz, _quotes.npz, _crosses.npz + manifest.json.

    ``path`` may be the decompressed file or the ``.gz`` file; ``chunk_bytes`` sets the decompression chunk.
    """
    path = Path(path)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if chunk_bytes < 1:
        raise ValueError("chunk_bytes must be positive")
    wanted = {s.upper().encode().ljust(8) for s in symbols}
    is_target = bytearray(65536)
    loc_sym: dict[int, str] = {}
    orders: dict[int, list] = {}
    levels: dict[tuple, dict] = {}
    heaps: dict[tuple, list] = {}
    best: dict[int, tuple] = {}
    trades: dict[int, list] = {}
    quotes: dict[int, list] = {}
    crosses: dict[int, list] = {}
    system: list = []
    counts = {"messages": 0, "target_messages": 0, "length_mismatch": 0, "unknown_ref": 0}

    def best_of(loc, side):
        h = heaps[(loc, side)]
        lv = levels[(loc, side)]
        while h:
            p = -h[0] if side == 0 else h[0]
            if lv.get(p, 0) > 0:
                return p
            heapq.heappop(h)
        return 0

    def update_quote(loc, ts):
        b = best_of(loc, 0)
        a = best_of(loc, 1)
        if best.get(loc) != (b, a):
            best[loc] = (b, a)
            quotes[loc].append((ts, b, a))

    def add_level(loc, side, price, shares):
        lv = levels[(loc, side)]
        old = lv.get(price, 0)
        lv[price] = old + shares
        if old <= 0:
            heapq.heappush(heaps[(loc, side)], -price if side == 0 else price)

    t_start = time.time()

    def run(buf, pos: int, end: int, n: int, frac) -> tuple[int, int]:
        """Parse every complete message in buf[pos:end]; return (offset of the first incomplete message, n)."""
        while pos + 2 <= end:
            ln = (buf[pos] << 8) | buf[pos + 1]
            m = pos + 2
            if m + ln > end:              # message continues in the next chunk
                break
            pos = m + ln
            n += 1
            if n % progress_every == 0:
                log(f"  {n / 1e6:.0f}M messages, {100 * frac(m):.1f}% of file, {time.time() - t_start:.0f}s")
            if ln < 12:                   # shorter than any ITCH 5.0 message: malformed, skip it
                counts["length_mismatch"] += 1
                continue
            typ = buf[m]
            loc = (buf[m + 1] << 8) | buf[m + 2]
            if typ == 82:  # 'R' stock directory
                if ln != 39:
                    counts["length_mismatch"] += 1
                    continue
                (stock,) = _R.unpack_from(buf, m + 11)
                if stock in wanted:
                    sym = stock.decode().strip()
                    is_target[loc] = 1
                    loc_sym[loc] = sym
                    for side in (0, 1):
                        levels[(loc, side)] = {}
                        heaps[(loc, side)] = []
                    trades[loc] = []
                    quotes[loc] = []
                    crosses[loc] = []
                continue
            if typ == 83:  # 'S' system event
                if ln != 12:
                    counts["length_mismatch"] += 1
                    continue
                hi, lo = _TS.unpack_from(buf, m + 5)
                system.append(((hi << 32) | lo, chr(buf[m + 11])))
                continue
            if not is_target[loc]:
                continue
            counts["target_messages"] += 1
            if EXPECTED_LEN.get(typ, ln) != ln:
                counts["length_mismatch"] += 1
                continue
            hi, lo = _TS.unpack_from(buf, m + 5)
            ts = (hi << 32) | lo
            if typ == 65 or typ == 70:  # 'A' / 'F' add order
                ref, side_b, shares, _stock, price = _A.unpack_from(buf, m + 11)
                side = 0 if side_b == b"B" else 1
                orders[ref] = [loc, side, price, shares]
                add_level(loc, side, price, shares)
                update_quote(loc, ts)
            elif typ == 69:  # 'E' executed at the resting order's price
                ref, shares, match = _E.unpack_from(buf, m + 11)
                o = orders.get(ref)
                if o is None:
                    counts["unknown_ref"] += 1
                    continue
                aggr = 1 if o[1] == 1 else -1          # resting sell hit by a buyer -> buyer-initiated
                trades[loc].append((ts, o[2], shares, 0, aggr, match))
                o[3] -= shares
                levels[(loc, o[1])][o[2]] -= shares
                if o[3] <= 0:
                    del orders[ref]
                update_quote(loc, ts)
            elif typ == 67:  # 'C' executed with price
                ref, shares, match, printable, price = _C.unpack_from(buf, m + 11)
                o = orders.get(ref)
                if o is None:
                    counts["unknown_ref"] += 1
                    continue
                if printable == b"Y":
                    aggr = 1 if o[1] == 1 else -1
                    trades[loc].append((ts, price, shares, 1, aggr, match))
                o[3] -= shares
                levels[(loc, o[1])][o[2]] -= shares
                if o[3] <= 0:
                    del orders[ref]
                update_quote(loc, ts)
            elif typ == 88:  # 'X' partial cancel
                ref, shares = _X.unpack_from(buf, m + 11)
                o = orders.get(ref)
                if o is None:
                    counts["unknown_ref"] += 1
                    continue
                o[3] -= shares
                levels[(loc, o[1])][o[2]] -= shares
                if o[3] <= 0:
                    del orders[ref]
                update_quote(loc, ts)
            elif typ == 68:  # 'D' delete
                (ref,) = _D.unpack_from(buf, m + 11)
                o = orders.pop(ref, None)
                if o is None:
                    counts["unknown_ref"] += 1
                    continue
                levels[(loc, o[1])][o[2]] -= o[3]
                update_quote(loc, ts)
            elif typ == 85:  # 'U' replace: delete old, add new (same side)
                old, new, shares, price = _U.unpack_from(buf, m + 11)
                o = orders.pop(old, None)
                if o is None:
                    counts["unknown_ref"] += 1
                    continue
                levels[(loc, o[1])][o[2]] -= o[3]
                orders[new] = [loc, o[1], price, shares]
                add_level(loc, o[1], price, shares)
                update_quote(loc, ts)
            elif typ == 80:  # 'P' trade against a non-displayed order
                ref, _side, shares, _stock, price, match = _P.unpack_from(buf, m + 11)
                trades[loc].append((ts, price, shares, 2, 0, match))
            elif typ == 81:  # 'Q' cross (auction)
                shares, _stock, price, match, ctype = _Q.unpack_from(buf, m + 11)
                crosses[loc].append((ts, price, shares, ord(ctype)))
        return pos, n

    compressed = path.suffix.lower() == ".gz"
    n = 0
    if not compressed:
        decompressed = path.stat().st_size
        if decompressed:
            with open(path, "rb") as fh, mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ) as mm:
                pos, n = run(mm, 0, decompressed, 0, lambda m: m / decompressed)
        else:
            pos = 0
        trailing = decompressed - pos
    else:
        csize = path.stat().st_size
        decompressed = 0
        buf = b""
        with open(path, "rb") as raw, gzip.GzipFile(fileobj=raw, mode="rb") as gz:
            while True:
                data = gz.read(chunk_bytes)
                if not data:
                    break
                decompressed += len(data)
                buf = buf + data if buf else data
                pos, n = run(buf, 0, len(buf), n, lambda m: raw.tell() / max(csize, 1))
                buf = buf[pos:]
        trailing = len(buf)
    counts["messages"] = n
    counts["trailing_bytes"] = trailing      # bytes of an incomplete final message (0 for a complete file)
    manifest = {"source_file": path.name, "source_bytes": path.stat().st_size, "compressed": compressed,
                "decompressed_bytes": decompressed, "symbols": {},
                "counts": counts, "system_events": [(int(t), c) for t, c in system],
                "seconds": round(time.time() - t_start, 1), "price_scale": 10000,
                "time_unit": "nanoseconds since midnight US/Eastern"}
    for loc, sym in loc_sym.items():
        tr = np.array(trades[loc], dtype=np.int64).reshape(-1, 6)
        qu = np.array(quotes[loc], dtype=np.int64).reshape(-1, 3)
        cr = np.array(crosses[loc], dtype=np.int64).reshape(-1, 4)
        np.savez_compressed(out_dir / f"{sym}_trades.npz", ts=tr[:, 0], price=tr[:, 1], shares=tr[:, 2],
                            kind=tr[:, 3].astype(np.int8), aggressor=tr[:, 4].astype(np.int8), match=tr[:, 5])
        np.savez_compressed(out_dir / f"{sym}_quotes.npz", ts=qu[:, 0], bid=qu[:, 1], ask=qu[:, 2])
        np.savez_compressed(out_dir / f"{sym}_crosses.npz", ts=cr[:, 0], price=cr[:, 1], shares=cr[:, 2], type=cr[:, 3])
        manifest["symbols"][sym] = {"locate": loc, "executions": int(tr.shape[0]), "quote_changes": int(qu.shape[0]),
                                    "crosses": int(cr.shape[0])}
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    return manifest
