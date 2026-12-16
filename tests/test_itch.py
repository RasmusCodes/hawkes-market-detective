"""Unit tests for the Nasdaq TotalView-ITCH 5.0 extractor (src/hawkes_detective/data/itch.py).

Every test builds a small binary ITCH file from scratch with ``struct`` (layouts from the ITCH 5.0
specification), runs the extractor on it, and compares the output with values worked out by hand or with an
independent, deliberately naive order-book reference. The same bytes are also written gzip-compressed and read
with decompression chunks down to one byte, so messages cut by a chunk boundary are exercised.
"""
from __future__ import annotations

import gzip
import json
import random
import struct
from pathlib import Path

import numpy as np
import pytest

from hawkes_detective.data.events import CLOSE_NS, OPEN_NS, load_itch_mid_changes, load_itch_trades
from hawkes_detective.data.itch import EXPECTED_LEN, extract


# ---------------------------------------------------------------------------------------------------------------
# message builders (ITCH 5.0: 2-byte big-endian length, then type, locate, tracking, 6-byte ns timestamp, body)
# ---------------------------------------------------------------------------------------------------------------
def _hdr(typ: bytes, loc: int, ts: int) -> bytes:
    return struct.pack(">cHHHI", typ, loc, 0, ts >> 32, ts & 0xFFFFFFFF)


def _msg(body: bytes) -> bytes:
    return struct.pack(">H", len(body)) + body


def S(ts, code):
    return _msg(_hdr(b"S", 0, ts) + code)


def R(loc, ts, sym):
    rest = b"Q" + b"N" + struct.pack(">I", 100) + b"N" + b"C" + b"Z " + b"P" + b" " + b"N" + b"1" + b"N" \
        + struct.pack(">I", 0) + b"N"
    return _msg(_hdr(b"R", loc, ts) + sym.encode().ljust(8) + rest)


def A(loc, ts, ref, side, shares, sym, price):
    return _msg(_hdr(b"A", loc, ts) + struct.pack(">QcI8sI", ref, side, shares, sym.encode().ljust(8), price))


def F(loc, ts, ref, side, shares, sym, price, mpid=b"MPID"):
    return _msg(_hdr(b"F", loc, ts) + struct.pack(">QcI8sI", ref, side, shares, sym.encode().ljust(8), price) + mpid)


def E(loc, ts, ref, shares, match):
    return _msg(_hdr(b"E", loc, ts) + struct.pack(">QIQ", ref, shares, match))


def C(loc, ts, ref, shares, match, printable, price):
    return _msg(_hdr(b"C", loc, ts) + struct.pack(">QIQcI", ref, shares, match, printable, price))


def X(loc, ts, ref, shares):
    return _msg(_hdr(b"X", loc, ts) + struct.pack(">QI", ref, shares))


def D(loc, ts, ref):
    return _msg(_hdr(b"D", loc, ts) + struct.pack(">Q", ref))


def U(loc, ts, old, new, shares, price):
    return _msg(_hdr(b"U", loc, ts) + struct.pack(">QQII", old, new, shares, price))


def P(loc, ts, ref, side, shares, sym, price, match):
    return _msg(_hdr(b"P", loc, ts) + struct.pack(">QcI8sIQ", ref, side, shares, sym.encode().ljust(8), price, match))


def Q(loc, ts, shares, sym, price, match, ctype):
    return _msg(_hdr(b"Q", loc, ts) + struct.pack(">Q8sIQc", shares, sym.encode().ljust(8), price, match, ctype))


def H(loc, ts, sym):  # trading action: a target-symbol message type the extractor does not use
    return _msg(_hdr(b"H", loc, ts) + sym.encode().ljust(8) + b"T" + b" " + b"    ")


NV, AP, AM = 5, 7, 9          # stock locates: NVDA and AMD are requested, AAPL is not
S0 = 3 * 3600 * 10 ** 9       # 03:00
SEC = 10 ** 9


def scenario() -> list[bytes]:
    """A hand-checked day: every handled message type, both sides, a sweep, a drained level, bad messages."""
    return [
        S(S0, b"O"),
        R(NV, S0 + 1, "NVDA"), R(AP, S0 + 2, "AAPL"), R(AM, S0 + 3, "AMD"),
        A(NV, OPEN_NS - SEC, 1, b"B", 100, "NVDA", 1_000_000),           # bid 100.0000
        A(NV, OPEN_NS - SEC // 2, 2, b"S", 50, "NVDA", 1_000_500),       # ask 100.0500
        F(NV, OPEN_NS + SEC, 3, b"B", 30, "NVDA", 1_000_100),            # better bid (attributed add)
        A(AP, OPEN_NS + SEC + 1, 50, b"B", 10, "AAPL", 2_000_000),        # not requested: ignored
        A(AM, OPEN_NS + SEC, 100, b"B", 200, "AMD", 500_000),
        A(AM, OPEN_NS + SEC, 101, b"S", 200, "AMD", 500_100),
        E(NV, OPEN_NS + 2 * SEC, 2, 20, 11),                             # buyer lifts the ask ...
        E(NV, OPEN_NS + 2 * SEC, 2, 10, 12),                             # ... twice in the same nanosecond
        E(AM, OPEN_NS + 2 * SEC, 101, 50, 21),
        C(NV, OPEN_NS + 3 * SEC, 3, 30, 13, b"Y", 1_000_050),            # seller hits the bid, price improved
        C(NV, OPEN_NS + 4 * SEC, 1, 10, 14, b"N", 1_000_000),            # non-printable: book only
        X(NV, OPEN_NS + 5 * SEC, 2, 5),                                  # partial cancel
        U(NV, OPEN_NS + 6 * SEC, 2, 4, 25, 1_000_400),                   # replace: ask moves to 100.0400
        A(NV, OPEN_NS + 7 * SEC, 5, b"S", 10, "NVDA", 1_000_400),        # joins the same level
        D(NV, OPEN_NS + 8 * SEC, 4),
        D(NV, OPEN_NS + 9 * SEC, 5),                                     # ask side empty
        A(NV, OPEN_NS + 10 * SEC, 6, b"S", 40, "NVDA", 1_000_400),       # level comes back
        P(NV, OPEN_NS + 11 * SEC, 0, b"B", 15, "NVDA", 1_000_200, 15),   # hidden-order execution
        E(NV, OPEN_NS + 12 * SEC, 99, 5, 16),                            # unknown order reference
        _msg(_hdr(b"A", NV, OPEN_NS + 13 * SEC) + b"\x00" * 24),         # wrong length (35, not 36)
        _msg(b"Zabcd"),                                                  # shorter than any ITCH message
        H(NV, OPEN_NS + 14 * SEC, "NVDA"),
        Q(NV, CLOSE_NS, 500, "NVDA", 1_000_300, 17, b"C"),               # closing cross
        E(NV, CLOSE_NS + SEC, 6, 5, 18),                                 # after the close
        S(CLOSE_NS + 2 * SEC, b"C"),
    ]


NVDA_TRADES = [  # ts, price, shares, kind (0=E, 1=C, 2=P), aggressor, match
    (OPEN_NS + 2 * SEC, 1_000_500, 20, 0, 1, 11),
    (OPEN_NS + 2 * SEC, 1_000_500, 10, 0, 1, 12),
    (OPEN_NS + 3 * SEC, 1_000_050, 30, 1, -1, 13),
    (OPEN_NS + 11 * SEC, 1_000_200, 15, 2, 0, 15),
    (CLOSE_NS + SEC, 1_000_400, 5, 0, 1, 18),
]
NVDA_QUOTES = [  # ts, best bid, best ask (0 = empty side)
    (OPEN_NS - SEC, 1_000_000, 0),
    (OPEN_NS - SEC // 2, 1_000_000, 1_000_500),
    (OPEN_NS + SEC, 1_000_100, 1_000_500),
    (OPEN_NS + 3 * SEC, 1_000_000, 1_000_500),
    (OPEN_NS + 6 * SEC, 1_000_000, 1_000_400),
    (OPEN_NS + 9 * SEC, 1_000_000, 0),
    (OPEN_NS + 10 * SEC, 1_000_000, 1_000_400),
]


def _write(tmp: Path, msgs: list[bytes], name: str = "day.NASDAQ_ITCH50") -> tuple[Path, Path]:
    blob = b"".join(msgs)
    raw = tmp / name
    raw.write_bytes(blob)
    gz = tmp / (name + ".gz")
    gz.write_bytes(gzip.compress(blob))
    return raw, gz


def _load(folder: Path, sym: str) -> dict[str, np.ndarray]:
    out = {}
    for part in ("trades", "quotes", "crosses"):
        with np.load(folder / f"{sym}_{part}.npz") as z:
            for k in z.files:
                out[f"{part}.{k}"] = z[k]
    return out


def _quiet(_msg):
    pass


# ---------------------------------------------------------------------------------------------------------------
def test_builders_match_spec_lengths():
    samples = {b"S": S(0, b"O"), b"R": R(1, 0, "X"), b"A": A(1, 0, 1, b"B", 1, "X", 1),
               b"F": F(1, 0, 1, b"B", 1, "X", 1), b"E": E(1, 0, 1, 1, 1), b"C": C(1, 0, 1, 1, 1, b"Y", 1),
               b"X": X(1, 0, 1, 1), b"D": D(1, 0, 1), b"U": U(1, 0, 1, 2, 1, 1),
               b"P": P(1, 0, 1, b"B", 1, "X", 1, 1), b"Q": Q(1, 0, 1, "X", 1, 1, b"O")}
    for typ, m in samples.items():
        ln = struct.unpack(">H", m[:2])[0]
        assert ln == len(m) - 2 == EXPECTED_LEN[typ[0]], typ


def test_hand_checked_day(tmp_path):
    raw, _ = _write(tmp_path, scenario())
    man = extract(raw, ["NVDA", "AMD"], tmp_path / "out", log=_quiet)
    out = tmp_path / "out"
    nv = _load(out, "NVDA")
    tr = np.column_stack([nv["trades.ts"], nv["trades.price"], nv["trades.shares"], nv["trades.kind"],
                          nv["trades.aggressor"], nv["trades.match"]])
    assert tr.tolist() == [list(r) for r in NVDA_TRADES]
    qu = np.column_stack([nv["quotes.ts"], nv["quotes.bid"], nv["quotes.ask"]])
    assert qu.tolist() == [list(r) for r in NVDA_QUOTES]
    assert np.column_stack([nv["crosses.ts"], nv["crosses.price"], nv["crosses.shares"],
                            nv["crosses.type"]]).tolist() == [[CLOSE_NS, 1_000_300, 500, ord("C")]]
    am = _load(out, "AMD")
    assert np.column_stack([am["trades.ts"], am["trades.price"], am["trades.shares"], am["trades.kind"],
                            am["trades.aggressor"], am["trades.match"]]).tolist() == \
        [[OPEN_NS + 2 * SEC, 500_100, 50, 0, 1, 21]]
    assert not (out / "AAPL_trades.npz").exists()            # symbols that were not requested are skipped
    assert man["counts"] == {"messages": len(scenario()), "target_messages": 22, "length_mismatch": 2,
                             "unknown_ref": 1, "trailing_bytes": 0}
    assert man["system_events"] == [[S0, "O"], [CLOSE_NS + 2 * SEC, "C"]] or \
        man["system_events"] == [(S0, "O"), (CLOSE_NS + 2 * SEC, "C")]
    assert man["symbols"]["NVDA"] == {"locate": NV, "executions": 5, "quote_changes": 7, "crosses": 1}
    assert man["compressed"] is False
    saved = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert saved["counts"] == man["counts"]


@pytest.mark.parametrize("chunk", [1, 2, 3, 7, 13, 36, 64, 1 << 20])
def test_gzip_stream_identical_to_raw(tmp_path, chunk):
    raw, gz = _write(tmp_path, scenario())
    m_raw = extract(raw, ["NVDA", "AMD"], tmp_path / "raw", log=_quiet)
    m_gz = extract(gz, ["NVDA", "AMD"], tmp_path / "gz", log=_quiet, chunk_bytes=chunk)
    assert m_gz["counts"] == m_raw["counts"]
    assert m_gz["compressed"] is True and m_gz["decompressed_bytes"] == raw.stat().st_size
    for sym in ("NVDA", "AMD"):
        a, b = _load(tmp_path / "raw", sym), _load(tmp_path / "gz", sym)
        assert a.keys() == b.keys()
        for k in a:
            assert a[k].dtype == b[k].dtype and np.array_equal(a[k], b[k]), (sym, k)


@pytest.mark.parametrize("compressed", [False, True])
def test_truncated_final_message_is_reported_not_parsed(tmp_path, compressed):
    msgs = scenario()
    blob = b"".join(msgs)[:-5]                                # cut inside the final 'S' message
    p = tmp_path / ("cut.gz" if compressed else "cut")
    p.write_bytes(gzip.compress(blob) if compressed else blob)
    man = extract(p, ["NVDA"], tmp_path / "o", log=_quiet, chunk_bytes=11)
    assert man["counts"]["messages"] == len(msgs) - 1
    assert man["counts"]["trailing_bytes"] == len(msgs[-1]) - 5
    assert man["system_events"][-1][1] == "O"                 # the cut end-of-messages event is not invented


def test_empty_file(tmp_path):
    p = tmp_path / "empty"
    p.write_bytes(b"")
    man = extract(p, ["NVDA"], tmp_path / "o", log=_quiet)
    assert man["counts"]["messages"] == 0 and man["symbols"] == {}
    with pytest.raises(ValueError):
        extract(p, ["NVDA"], tmp_path / "o", log=_quiet, chunk_bytes=0)


def test_loaders_merge_sweeps_and_keep_only_mid_changes(tmp_path):
    raw, _ = _write(tmp_path, scenario())
    extract(raw, ["NVDA", "AMD"], tmp_path / "out", log=_quiet)
    tr = load_itch_trades(tmp_path / "out", "NVDA")
    # the two same-nanosecond fills are one aggressive order; the post-close fill is outside the session
    assert tr.t.tolist() == [2.0, 3.0, 11.0]
    assert tr.shares.tolist() == [30, 30, 15] and tr.n_fills.tolist() == [2, 1, 1]
    assert tr.aggressor.tolist() == [1, -1, 0]
    mid = load_itch_mid_changes(tmp_path / "out", "NVDA")
    # the opening mid is the last valid pre-open quote; the empty-ask quote is dropped, and the return of the
    # 100.0400 ask restores the previous mid, which is no change
    assert mid.t.tolist() == [1.0, 3.0, 6.0]
    assert mid.direction.tolist() == [1, -1, -1]
    assert mid.mid2.tolist() == [2_000_600, 2_000_500, 2_000_400]
    assert len(load_itch_mid_changes(tmp_path / "out", "AMD")) == 0


# ---------------------------------------------------------------------------------------------------------------
# randomized order flow against a naive reference book (no heaps, full scan after every message)
# ---------------------------------------------------------------------------------------------------------------
def _random_flow(seed: int, n: int = 1500):
    rng = random.Random(seed)
    live: dict[int, list] = {}            # ref -> [side, price, shares]
    msgs, ref_next, match = [R(NV, S0, "NVDA")], 1, 1
    trades, quotes, best = [], [], None
    ts = OPEN_NS
    for _ in range(n):
        ts += rng.randint(1, 3_000_000)
        r = rng.random()
        kind = "add" if (r < 0.40 or not live) else "exec" if r < 0.62 else "cancel" if r < 0.77 else \
            "delete" if r < 0.90 else "replace"
        if kind == "add":
            side = rng.choice((b"B", b"S"))
            price = 1_000_000 + 100 * (rng.randint(-8, 0) if side == b"B" else rng.randint(1, 9))
            shares = rng.randint(1, 500)
            maker = F if rng.random() < 0.2 else A
            msgs.append(maker(NV, ts, ref_next, side, shares, "NVDA", price))
            live[ref_next] = [side, price, shares]
            ref_next += 1
        else:
            ref = rng.choice(sorted(live))
            side, price, shares = live[ref]
            if kind == "exec":
                q = rng.randint(1, shares)
                aggr = 1 if side == b"S" else -1
                if rng.random() < 0.5:
                    msgs.append(E(NV, ts, ref, q, match))
                    trades.append((ts, price, q, 0, aggr, match))
                else:
                    printable = rng.choice((b"Y", b"N"))
                    px = price + rng.choice((-100, 0, 100))
                    msgs.append(C(NV, ts, ref, q, match, printable, px))
                    if printable == b"Y":
                        trades.append((ts, px, q, 1, aggr, match))
                match += 1
                live[ref][2] -= q
            elif kind == "cancel":
                q = rng.randint(1, shares)
                msgs.append(X(NV, ts, ref, q))
                live[ref][2] -= q
            elif kind == "delete":
                msgs.append(D(NV, ts, ref))
                live[ref][2] = 0
            else:
                new_price = 1_000_000 + 100 * (rng.randint(-8, 0) if side == b"B" else rng.randint(1, 9))
                new_shares = rng.randint(1, 500)
                msgs.append(U(NV, ts, ref, ref_next, new_shares, new_price))
                live[ref][2] = 0
                live[ref_next] = [side, new_price, new_shares]
                ref_next += 1
            for k in [k for k, v in live.items() if v[2] <= 0]:
                del live[k]
        bids = [v[1] for v in live.values() if v[0] == b"B"]
        asks = [v[1] for v in live.values() if v[0] == b"S"]
        state = (max(bids) if bids else 0, min(asks) if asks else 0)
        if state != best:
            best = state
            quotes.append((ts, *state))
    return msgs, trades, quotes


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_random_order_flow_matches_naive_book(tmp_path, seed):
    msgs, trades, quotes = _random_flow(seed)
    raw, gz = _write(tmp_path, msgs)
    for path, chunk in ((raw, 1 << 26), (gz, 97)):
        out = tmp_path / f"o_{path.suffix}"
        man = extract(path, ["NVDA"], out, log=_quiet, chunk_bytes=chunk)
        assert man["counts"]["unknown_ref"] == 0 and man["counts"]["length_mismatch"] == 0
        nv = _load(out, "NVDA")
        got_tr = np.column_stack([nv["trades.ts"], nv["trades.price"], nv["trades.shares"], nv["trades.kind"],
                                  nv["trades.aggressor"], nv["trades.match"]]).tolist()
        got_q = np.column_stack([nv["quotes.ts"], nv["quotes.bid"], nv["quotes.ask"]]).tolist()
        assert got_tr == [list(t) for t in trades]
        assert got_q == [list(q) for q in quotes]
