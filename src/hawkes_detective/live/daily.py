"""End-of-day burst alerts from fresh daily prices, with the model frozen by the research (HMD-X3-ALERTS-DAILY).

The research estimated, on 2000-2012 only and for each of 12 semiconductor stocks:
  * the burst threshold q (the training 97.5% quantile of |r_t|);
  * a discrete-time Hawkes model of burst days: lambda_t = mu + alpha F_t with the geometric filter
    F_t = a F_{t-1} + (1 - a) B_{t-1}, a = e^{-beta}; P(burst on day t) = 1 - e^{-lambda_t};
  * the alert threshold, the training 90th percentile of that probability;
  * the comparator: EWMA(0.94) volatility with Student-t tails, alerting at the same training alert rate.
Those numbers live in results/live/daily_alert_model.json (no market data in it; written by
``scripts/run_research.py daily-model``). This job downloads fresh daily prices from Yahoo's public chart API,
rebuilds the burst indicators with the frozen q, runs the frozen filter forward and writes the probabilities and
alerts for the next trading day. Every run is merged into a track record (one row per stock and as-of date,
idempotent); the outcome is filled in once the next day's return exists, so an out-of-sample live record builds up
from the first run onward. What the research found for this rule: precision barely different from the EWMA-t
comparator (HMD-X3-ALERTS-DAILY); the live record is there to keep checking, not because an edge was shown.
"""
from __future__ import annotations

import json
import math
import shutil
import traceback
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from .. import MODEL_VERSION
from ..data.events import ewma_sigma
from ..data.provenance import utc_now
from ..discrete import geometric_features

ROOT = Path(__file__).resolve().parents[3]
MODEL_PATH = ROOT / "results" / "live" / "daily_alert_model.json"
OUT_DIR = ROOT / "results" / "live"
CACHE_ROOT = ROOT / "data" / "live" / "yahoo"
CACHE_KEEP = 5                     # price caches kept (about 5.5 MB each); older ones are deleted after a run
TRACK_COLUMNS = ["as_of", "next_session", "stock", "p_hawkes", "alert_hawkes", "p_ewma_t", "alert_ewma_t",
                 "burst_next", "abs_return_next_over_q", "run_utc"]


def stock_forecast(r: pd.Series, m: dict, lam_ewma: float = 0.94, burn: int = 60) -> dict:
    """Tomorrow's burst probability (Hawkes and EWMA-t) for one return series, with the frozen numbers ``m``."""
    r = r.dropna()
    if r.size < burn + 2:
        raise ValueError("not enough returns")
    sig = ewma_sigma(r, lam_ewma, burn)
    sig_prev = sig.shift(1)
    v = sig_prev.notna().to_numpy()
    a = r.abs().to_numpy()
    burst = (a > m["q_abs_return"]) & v
    B = np.append(burst.astype(float), 0.0)[:, None]          # one more row: the day being forecast
    F = geometric_features(B, m["beta"])[:, 0]
    lam = m["mu"] + m["alpha"] * F
    p_h = -np.expm1(-lam)
    nu = m["t_dof"]
    sc = math.sqrt(nu / (nu - 2.0))
    sig_all = np.append(sig.to_numpy(), np.nan)
    sig_for = np.concatenate([[np.nan], sig_all[:-1]])          # sigma known before each row
    with np.errstate(invalid="ignore", divide="ignore"):
        p_e = 2 * stats.t.sf(m["q_abs_return"] / sig_for * sc, nu)
    idx = list(r.index) + [None]
    hist = pd.DataFrame({"date": idx, "p_hawkes": p_h, "p_ewma_t": p_e, "burst": np.append(burst, np.nan),
                         "abs_over_q": np.append(a / m["q_abs_return"], np.nan)})
    return {"as_of": r.index[-1], "p_hawkes": float(p_h[-1]), "p_ewma_t": float(p_e[-1]),
            "alert_hawkes": bool(p_h[-1] > m["threshold_hawkes"]),
            "alert_ewma_t": bool(p_e[-1] > m["threshold_ewma_t"]), "history": hist}


def completed_sessions(df: pd.DataFrame, now_utc: pd.Timestamp | None = None) -> pd.DataFrame:
    """Drop today's bar while the New York session may still be open (before 16:30 ET).

    During trading hours the chart API already returns a bar for today whose 'close' is the latest trade; the frozen
    model was estimated on completed days only, so a run during the day forecasts from yesterday's close instead.
    """
    now = (now_utc if now_utc is not None else pd.Timestamp.now(tz="UTC")).tz_convert("America/New_York")
    if now.hour * 60 + now.minute >= 16 * 60 + 30:
        return df
    today = now.date()
    return df[[pd.Timestamp(d).date() < today for d in df.index]]


def cache_key(now_utc: pd.Timestamp | None = None) -> str:
    """Name of the price-cache folder: the New York date and whether its session had closed (16:30 ET) at fetch time.

    A run after the close must never reuse prices fetched before it, including those of a run that a sleeping
    machine delayed into the previous evening, so the key changes at the same 16:30 cut-off that
    completed_sessions() applies. Names sort chronologically ("-before-close" < "-close").
    """
    now = (now_utc if now_utc is not None else pd.Timestamp.now(tz="UTC")).tz_convert("America/New_York")
    phase = "close" if now.hour * 60 + now.minute >= 16 * 60 + 30 else "before-close"
    return f"{now.strftime('%Y%m%d')}-{phase}"


def prune_cache(root: Path, keep: int = CACHE_KEEP) -> list[str]:
    """Delete all but the ``keep`` newest cache folders under ``root``; returns the names removed."""
    if not root.is_dir():
        return []
    dirs = sorted((p for p in root.iterdir() if p.is_dir()), key=lambda p: p.name)
    gone = dirs[:-keep] if keep > 0 else dirs
    for p in gone:
        shutil.rmtree(p)
    return [p.name for p in gone]


def fetch_returns(tickers: list[str], start: str, cache_dir: Path, log=print) -> pd.DataFrame:
    from ..data.sources import fetch_yahoo_daily
    end = (pd.Timestamp.now(tz="UTC") + pd.Timedelta(days=2)).strftime("%Y-%m-%d")
    closes = {}
    for t in tickers:
        df = completed_sessions(fetch_yahoo_daily(t, cache_dir, start=start, end=end))
        closes[t] = df["adjclose"].astype(float)
        log(f"[daily] {t}: {df.index[0].date()} .. {df.index[-1].date()}")
    # the same construction as scripts/build_data.py (build_yahoo): align prices, then simple returns
    return pd.DataFrame(closes).sort_index().pct_change(fill_method=None)


def run_daily(model_path: str | Path | None = None, out_dir: str | Path | None = None, start: str = "2010-01-01",
              returns: pd.DataFrame | None = None, cache_dir: str | Path | None = None, log=print) -> dict:
    """Fetch (or take) daily returns, compute next-session alerts, update the track record. Returns the summary."""
    model = json.loads(Path(model_path or MODEL_PATH).read_text(encoding="utf-8"))
    out = Path(out_dir or OUT_DIR)
    run_utc = utc_now()
    stocks = model["stocks"]
    if returns is None:
        cache = Path(cache_dir) if cache_dir else CACHE_ROOT / cache_key()
        returns = fetch_returns(list(stocks), start, cache, log)
        if cache_dir is None:
            gone = prune_cache(CACHE_ROOT)
            if gone:
                log(f"[daily] removed old price caches: {', '.join(gone)}")
        source = "Yahoo Finance public chart API, adjusted close (fetched " + run_utc + ")"
    else:
        source = "returns supplied by the caller"
    rows, latest = [], []
    for name, m in stocks.items():
        if name not in returns:
            continue
        f = stock_forecast(returns[name], m)
        h = f["history"]
        as_of = pd.Timestamp(f["as_of"]).date().isoformat()
        latest.append({"stock": name, "as_of": as_of, "p_hawkes": f["p_hawkes"], "alert_hawkes": f["alert_hawkes"],
                       "threshold_hawkes": m["threshold_hawkes"], "p_ewma_t": f["p_ewma_t"],
                       "alert_ewma_t": f["alert_ewma_t"], "threshold_ewma_t": m["threshold_ewma_t"]})
        # outcomes for earlier forecasts: the row for date d+1 holds the realised burst of day d+1
        dates = [d for d in h["date"] if d is not None]
        nxt = {dates[i].date().isoformat(): (dates[i + 1].date().isoformat(), h["burst"].iloc[i + 1],
                                              h["abs_over_q"].iloc[i + 1]) for i in range(len(dates) - 1)}
        rows.append({"as_of": as_of, "stock": name, "p_hawkes": f["p_hawkes"], "alert_hawkes": f["alert_hawkes"],
                     "p_ewma_t": f["p_ewma_t"], "alert_ewma_t": f["alert_ewma_t"], "run_utc": run_utc,
                     "_next": nxt})
    track_path = out / "daily_track.csv"
    track = pd.read_csv(track_path) if track_path.exists() else pd.DataFrame(columns=TRACK_COLUMNS)
    nxt_all = {r["stock"]: r.pop("_next") for r in rows}
    new = pd.DataFrame(rows)
    if len(new):
        new["next_session"] = None
        new["burst_next"] = np.nan
        new["abs_return_next_over_q"] = np.nan
        if track.empty:
            track = new[TRACK_COLUMNS].copy()
        else:
            keep = ~track.set_index(["as_of", "stock"]).index.isin(new.set_index(["as_of", "stock"]).index)
            track = pd.concat([track[keep], new[TRACK_COLUMNS]], ignore_index=True)
    # fill realised outcomes where the next session is now known
    for i, row in track.iterrows():
        info = nxt_all.get(row["stock"], {}).get(str(row["as_of"]))
        if info is not None and not (isinstance(info[1], float) and math.isnan(info[1])):
            track.at[i, "next_session"] = info[0]
            track.at[i, "burst_next"] = float(info[1])
            track.at[i, "abs_return_next_over_q"] = float(info[2])
    track = track.sort_values(["as_of", "stock"]).reset_index(drop=True)
    out.mkdir(parents=True, exist_ok=True)
    track.to_csv(track_path, index=False, lineterminator="\n")
    done = track.dropna(subset=["burst_next"])
    summary = {"schema": "hmd-daily-alerts-1.0", "label": "live", "generated_utc": run_utc,
               "model_version": MODEL_VERSION, "model": "results/live/daily_alert_model.json",
               "source_experiment": model["source_experiment"], "data_source": source,
               "as_of": max((r["as_of"] for r in latest), default=None),
               "n_alerts_hawkes": int(sum(r["alert_hawkes"] for r in latest)),
               "n_alerts_ewma_t": int(sum(r["alert_ewma_t"] for r in latest)), "stocks": latest,
               "track_record": {"rows": int(len(track)), "rows_with_outcome": int(len(done)),
                                "first_as_of": None if track.empty else str(track.as_of.min()),
                                "hawkes_alerts_scored": int(done.alert_hawkes.astype(bool).sum()),
                                "hawkes_alert_hits": int((done.alert_hawkes.astype(bool) & (done.burst_next > 0)).sum()),
                                "ewma_alerts_scored": int(done.alert_ewma_t.astype(bool).sum()),
                                "ewma_alert_hits": int((done.alert_ewma_t.astype(bool) & (done.burst_next > 0)).sum()),
                                "bursts": int((done.burst_next > 0).sum())}}
    (out / "daily_alerts.json").write_text(json.dumps(summary, indent=1, default=str) + "\n", encoding="utf-8",
                                           newline="\n")
    log(f"[daily] as of {summary['as_of']}: {summary['n_alerts_hawkes']} Hawkes alerts, "
        f"{summary['n_alerts_ewma_t']} EWMA-t alerts; track record {len(track)} rows ({len(done)} with outcomes)")
    return summary


def run_logged(log_path: str | Path | None = None, **kw) -> int:
    """run_daily for unattended runs: timestamped lines go to stdout and, if given, are appended to ``log_path``.

    A failure is logged with its traceback instead of raised, and the return value is the exit code (0 or 1), so a
    scheduler that starts the job without a console (pythonw) still leaves a record of what happened.
    """
    path = Path(log_path) if log_path else None

    def log(msg: str) -> None:
        line = f"{utc_now()} {msg}"
        print(line)                                        # a no-op under pythonw, where stdout is None
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8", newline="\n") as fh:
                fh.write(line + "\n")

    try:
        run_daily(log=log, **kw)
        return 0
    except Exception:                                      # noqa: BLE001 - logged, then reported by the exit code
        log("[daily] FAILED\n" + traceback.format_exc().rstrip())
        return 1
