"""Turn a recorded live session into a standard experiment record (aggregates only) and a terminal snapshot.

    python scripts/live_report.py                       # latest finished session in data/live/live.sqlite
    python scripts/live_report.py --session ID --db data/live/live.sqlite --snapshot data/live/snapshot_live.json

Writes results/experiments/HMD-L1-LIVE-CRYPTO/ (result.json + CSV tables) and copies the session snapshot to
results/live/session_snapshot.json after checking that it carries no trade prices or sizes (scripts/export_web.py
turns it into the terminal's web/data/live.json).

Exploratory and not pre-registered: one session, chosen by when it was run, not by its outcome. Measured per
stream: the prequential comparison of the continuously refitted Hawkes model with the Poisson model (five-minute
blocks, Newey-West t), the stability of the refitted parameters, and the alert rule. For alerts, the lift is the
event rate in the 300 s after each alert onset divided by the session's mean rate; its reference distribution
shifts all onsets together by a common random offset (circularly within the scored period, 2,000 shifts), which
keeps their clustering in time, the same idea as the placebo shifts of the research.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hawkes_detective import diagnostics as Dg  # noqa: E402
from hawkes_detective import export  # noqa: E402
from hawkes_detective.data import provenance as P  # noqa: E402
from hawkes_detective.live.events import iso_utc  # noqa: E402

EXP_ID = "HMD-L1-LIVE-CRYPTO"
H = 300.0
N_SHIFTS = 2000
SEED = 20261215


def session_digest(con, session: str) -> str:
    """sha256 of one session's event rows in (stream, seq) order: unlike a hash of the store file, it does not
    change when later sessions are added to the same store."""
    h = hashlib.sha256()
    for row in con.execute("SELECT stream, seq, t, price, size, side, n_fills, label, received FROM events "
                           "WHERE session = ? ORDER BY stream, seq", (session,)):
        h.update(repr(row).encode("utf-8"))
    return h.hexdigest()


def register_session(con, db: str, session: str, sources: list, started: str, ended: str, rows: int) -> str:
    """Manifest entry for the session; rewritten only when its content changes, so re-runs are byte-identical."""
    name = f"crypto_session_{session}"
    man = ROOT / "data" / "manifest.json"
    digest = session_digest(con, session)
    old = json.loads(man.read_text(encoding="utf-8")).get("datasets", {}).get(name) if man.exists() else None
    if old and old.get("sha256") == digest and old.get("rows") == rows:
        return name
    entry = P.record(name, db, "; ".join(s["description"] for s in sources), "exchange_feed", rows,
                     notes=f"session {session}, {started} to {ended}; sha256 of the session's event rows in "
                           f"(stream, seq) order, not of the store file; raw trades stay in the local store")
    entry["sha256"] = digest
    P.update_manifest(man, entry)
    return name


def lift_test(t: np.ndarray, onsets: np.ndarray, a: float, b: float, rng) -> dict:
    """Rate in (o, o + H] after alert onsets / mean rate on [a, b); circular-shift reference distribution."""
    span = b - H - a
    onsets = onsets[(onsets >= a) & (onsets <= b - H)]
    if onsets.size == 0 or span <= 0:
        return {"n_onsets": 0, "lift": np.nan, "p_shift": np.nan, "null_q95": np.nan}
    mean_rate = float(np.sum((t >= a) & (t < b)) / (b - a))

    def lift(x):
        c = np.searchsorted(t, x + H, side="right") - np.searchsorted(t, x, side="right")
        return float(np.mean(c) / H / mean_rate)

    obs = lift(onsets)
    shifts = rng.uniform(0, span, N_SHIFTS)
    null = np.array([lift(a + np.mod(onsets - a + s, span)) for s in shifts])
    return {"n_onsets": int(onsets.size), "lift": obs, "p_shift": float((1 + np.sum(null >= obs)) / (1 + N_SHIFTS)),
            "null_q95": float(np.quantile(null, 0.95)), "null_median": float(np.median(null))}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=str(ROOT / "data" / "live" / "live.sqlite"))
    ap.add_argument("--session", default=None)
    ap.add_argument("--snapshot", default=str(ROOT / "data" / "live" / "snapshot_live.json"))
    a = ap.parse_args()
    con = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
    if a.session is None:
        row = con.execute("SELECT session FROM sessions WHERE mode = 'live' AND ended_utc IS NOT NULL "
                          "ORDER BY started_utc DESC LIMIT 1").fetchone()
        if row is None:
            sys.exit("no finished live session in the store")
        a.session = row[0]
    sess = con.execute("SELECT session, mode, sources, config, started_utc, ended_utc, model_version FROM sessions "
                       "WHERE session = ?", (a.session,)).fetchone()
    sources = json.loads(sess[2])
    config = json.loads(sess[3])
    streams = [r[0] for r in con.execute("SELECT DISTINCT stream FROM events WHERE session = ? ORDER BY stream",
                                         (a.session,))]
    rng = np.random.default_rng(SEED)
    by_stream, par_rows, block_rows, alert_rows = [], [], [], []
    for s in streams:
        ev = np.array(con.execute("SELECT t, n_fills FROM events WHERE session = ? AND stream = ? ORDER BY t",
                                  (a.session, s)).fetchall(), dtype=float)
        t, fills = ev[:, 0], ev[:, 1]
        pars = [json.loads(r[0]) for r in con.execute(
            "SELECT payload FROM params WHERE session = ? AND stream = ? ORDER BY version", (a.session, s))]
        blocks = pd.DataFrame(con.execute(
            "SELECT block_start, block_end, params_version, n_events, ll_hawkes, ll_poisson, gap FROM scores "
            "WHERE session = ? AND stream = ? ORDER BY block_start", (a.session, s)).fetchall(),
            columns=["block_start", "block_end", "params_version", "n_events", "ll_hawkes", "ll_poisson", "gap"])
        al = pd.DataFrame(con.execute(
            "SELECT start, end_t, peak_ratio, n_events, params_version, truncated FROM alerts WHERE session = ? AND "
            "stream = ? ORDER BY start", (a.session, s)).fetchall(),
            columns=["start", "end", "peak_ratio", "n_events", "params_version", "truncated"])
        ok = blocks[blocks.gap == 0]
        d = (ok.ll_hawkes - ok.ll_poisson).to_numpy()
        nw = Dg.newey_west_tstat(d)
        a0, b0 = float(blocks.block_start.min()), float(blocks.block_end.max())
        lt = lift_test(t, al.start.to_numpy(dtype=float), a0, b0, rng)
        alphas = np.array([p["alpha"] for p in pars])
        lags = np.array([p["mean_lag_s"] for p in pars]) * 1000
        by_stream.append({"stream": s, "events": int(t.size), "fills": int(fills.sum()),
                          "mean_fills_per_trade": float(fills.mean()), "hours": float((t[-1] - t[0]) / 3600),
                          "mean_rate_per_s": float(t.size / (t[-1] - t[0])), "fits": len(pars),
                          "alpha_min": float(alphas.min()), "alpha_median": float(np.median(alphas)),
                          "alpha_max": float(alphas.max()), "mean_lag_ms_median": float(np.median(lags)),
                          "ks_p_hawkes_median": float(np.median([p["ks_p_hawkes"] for p in pars])),
                          "blocks": int(len(ok)), "blocks_hawkes_better": int((d > 0).sum()),
                          "gain_total": float(d.sum()), "nw_t": nw["t"],
                          "p_one_sided": float(stats.norm.sf(nw["t"])) if np.isfinite(nw["t"]) else np.nan,
                          "alerts": int(len(al)), "alert_median_duration_s": float((al.end - al.start).median()),
                          "alert_max_duration_s": float((al.end - al.start).max()),
                          "alert_onset_lift_300s": lt["lift"], "alert_lift_p_shift": lt["p_shift"],
                          "alert_lift_null_q95": lt["null_q95"], "alert_onsets_scored": lt["n_onsets"]})
        for p in pars:
            par_rows.append({"stream": s, "version": p["version"], "window_start_utc": iso_utc(p["t0"]),
                             "window_end_utc": iso_utc(p["t1"]), "n_events": p["n_events"], "mu": p["mu"],
                             "alpha": p["alpha"], "se_alpha": p["se_alpha"], "mean_lag_ms": p["mean_lag_s"] * 1000,
                             "mean_rate": p["mean_rate"], "lr_vs_poisson": p["lr_vs_poisson"],
                             "ks_p_hawkes": p["ks_p_hawkes"], "ks_p_poisson": p["ks_p_poisson"],
                             "at_shape_bound": p["at_shape_bound"], "fit_seconds": p["seconds"]})
        b2 = blocks.copy()
        b2.insert(0, "stream", s)
        b2["block_start_utc"] = [iso_utc(x) for x in b2.block_start]
        block_rows.append(b2.drop(columns=["block_start", "block_end"]))
        al2 = al.copy()
        al2.insert(0, "stream", s)
        al2["start_utc"] = [iso_utc(x) for x in al2.start]
        al2["duration_s"] = al2.end - al2.start
        alert_rows.append(al2.drop(columns=["start", "end"]))
    df = pd.DataFrame(by_stream)
    n_ev = int(df.events.sum())
    gaps = con.execute("SELECT COUNT(*) FROM gaps WHERE session = ?", (a.session,)).fetchone()[0]
    ds_name = register_session(con, a.db, a.session, sources, sess[4], sess[5], n_ev)
    con.close()
    metrics = {"n_streams": len(df), "events": n_ev, "session_hours": float(df.hours.max()), "gap_records": int(gaps),
               "nw_t_min": float(df.nw_t.min()), "alert_lift_max": float(df.alert_onset_lift_300s.max()),
               "alert_lift_p_min": float(df.alert_lift_p_shift.min())}
    for r in by_stream:
        k = r["stream"].replace(":", "_").replace("-", "_")
        for f in ("events", "alpha_median", "mean_lag_ms_median", "blocks", "blocks_hawkes_better", "gain_total",
                  "nw_t", "alerts", "alert_median_duration_s", "alert_onset_lift_300s", "alert_lift_p_shift"):
            metrics[f"{k}_{f}"] = r[f]
    better = ", ".join(f"{r['blocks_hawkes_better']}/{r['blocks']}" for r in by_stream)
    lifts = ", ".join(f"{r['stream']} {r['alert_onset_lift_300s']:.2f} (p {r['alert_lift_p_shift']:.3f})"
                      for r in by_stream)
    verdict = (f"Live session {sess[4][:16]} to {sess[5][11:16]} UTC, {n_ev:,} merged trades on {len(df)} public crypto "
               f"streams: the continuously refitted Hawkes model beat the Poisson model out of sample in {better} "
               f"five-minute blocks (Newey-West t {df.nw_t.min():.1f} to {df.nw_t.max():.1f}). Fitted kernels forget "
               f"within ~{df.mean_lag_ms_median.median():.0f} ms, so alerts (lambda / mean rate >= 3) last a median "
               f"{df.alert_median_duration_s.median():.0f} s; activity in the 5 minutes after an alert onset relative "
               f"to the session mean: {lifts}. One exploratory session; no trading claim.")
    notes = ("Exploratory, not pre-registered. Parameters were refitted every 15 minutes on the trailing hour and "
             "adopted only at the next 5-minute block, so every block is scored out of sample. Coinbase delivered the "
             "matches of the ~19 s before the subscription took effect with a delay at connect; their exchange "
             "timestamps are used and trade ids are contiguous from the first trade received.")
    export.write_experiment(EXP_ID, "Live session: Hawkes vs Poisson and intensity alerts on public crypto trade feeds",
                            "L1", "live", True, [ds_name], config, metrics, verdict, notes,
                            tables={"by_stream": df, "params": pd.DataFrame(par_rows),
                                    "blocks": pd.concat(block_rows, ignore_index=True),
                                    "alerts": pd.concat(alert_rows, ignore_index=True)},
                            period=f"{sess[4]} to {sess[5]}",
                            extra={"session": a.session, "sources": [{k: s[k] for k in ("name", "label", "description")}
                                                                     for s in sources]})
    print(verdict)
    snap_path = Path(a.snapshot)
    if snap_path.exists():
        snap = json.loads(snap_path.read_text(encoding="utf-8"))
        if snap.get("session") == a.session:
            text = json.dumps(snap, separators=(",", ":"))
            assert '"price"' not in text and '"size"' not in text, "snapshot must not carry trade prices or sizes"
            out = ROOT / "results" / "live" / "session_snapshot.json"   # scripts/export_web.py builds web/data/live.json
            if not out.exists() or out.read_text(encoding="utf-8") != text:
                out.write_text(text, encoding="utf-8", newline="\n")
            print(f"session snapshot -> {out.relative_to(ROOT)} ({out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
