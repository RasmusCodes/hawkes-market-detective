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
alerts for the next trading day. Every run is merged into a track record, one row per stock and as-of date: the
first forecast recorded for a row is kept (a later run never rewrites it, so each row's run time shows the forecast
was made before its outcome), and the outcome is filled in once the next day's return exists (and then kept too), so
an out-of-sample live record builds up from the first run onward. A session that a download returns without prices
is filled from an earlier download that agrees with it, or the stock is left out of that run; a stock whose prices
end before its last recorded as-of date is left out too, so a faulty download never produces stale alerts. What the
research found for this rule: precision barely different from the EWMA-t comparator (HMD-X3-ALERTS-DAILY); the live
record is there to keep checking, not because an edge was shown.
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
RECENT_SESSIONS = 10               # the last sessions of a download that must have a price for every stock
AGREE_SESSIONS, AGREE_TOL = 5, 1e-6    # an earlier download may fill a gap only if it matches on 5 sessions before it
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


def earlier_download(folder: Path, ticker: str) -> pd.Series | None:
    """Adjusted closes of ``ticker`` from an earlier price cache, or None if it has none (never downloads).

    Only completed sessions count: a folder fetched before the close ("-before-close", or the old date-only names)
    holds a bar for its own date whose close is just the latest trade, so that bar is dropped."""
    from ..data.sources import fetch_yahoo_daily
    if not (folder / f"{ticker}.json").exists():
        return None
    s = fetch_yahoo_daily(ticker, folder)["adjclose"].astype(float)
    if not folder.name.endswith("-close") or folder.name.endswith("-before-close"):
        s = s[s.index < pd.Timestamp(folder.name[:8])]
    return s


def agrees(new: pd.Series, old: pd.Series, before: pd.Timestamp) -> bool:
    """True if two downloads give the same adjusted closes on the AGREE_SESSIONS sessions before ``before``.

    A dividend or split between the two downloads rescales every earlier adjusted close, so a price from a download
    that does not agree here would not be comparable with this one."""
    both = new.dropna().index.intersection(old.dropna().index)
    both = both[both < before][-AGREE_SESSIONS:]
    if len(both) < AGREE_SESSIONS:
        return False
    return bool(((new[both] - old[both]).abs() / old[both].abs()).max() <= AGREE_TOL)


def complete_recent(px: pd.DataFrame, cache_dir: Path, log=print) -> tuple[pd.DataFrame, list[str]]:
    """Give every stock a price on each of the last RECENT_SESSIONS sessions; returns (prices, stocks left out).

    Yahoo sometimes returns a session without prices (the download of 2026-12-23 had no prices at all for
    2026-12-22), and a missing price turns that day's and the next day's returns into gaps, so the forecast would
    quietly fall back to an older as-of date. A gap is filled from the newest earlier download (sibling folders of
    ``cache_dir``) that agrees with this one before the gap and has the price; a session that a stock's newest earlier
    download has and this one lacks altogether counts as a gap too. A stock with a gap that no earlier download fills
    is left out of the run."""
    cache_dir = Path(cache_dir)
    root = cache_dir.parent
    older = sorted((p for p in root.iterdir() if p.is_dir() and p.name < cache_dir.name),
                   key=lambda p: p.name, reverse=True) if root.is_dir() else []
    px = px.sort_index()
    if older and len(px):
        first, last = px.index[-RECENT_SESSIONS:][0], px.index[-1]
        seen = set()
        for t in px.columns:
            s = next((x for x in (earlier_download(f, t) for f in older) if x is not None), None)
            if s is not None:
                seen |= {d for d in s.dropna().index if first <= d <= last}
        missing = sorted(seen - set(px.index))
        if missing:
            px = px.reindex(px.index.union(missing))
    window = px.index[-RECENT_SESSIONS:]
    left_out = []
    for t in px.columns:
        gaps = [d for d in window if pd.isna(px.at[d, t])]
        for folder in older:
            if not gaps:
                break
            s = earlier_download(folder, t)
            if s is None or not agrees(px[t], s, gaps[0]):
                continue
            filled = [d for d in gaps if d in s.index and pd.notna(s[d])]
            for d in filled:
                px.at[d, t] = s[d]
            if filled:
                log(f"[daily] {t}: no price for {', '.join(str(d.date()) for d in filled)} in this download; "
                    f"taken from the {folder.name} download")
            gaps = [d for d in gaps if d not in filled]
        if gaps:
            log(f"[daily] {t}: left out of this run: no price for {', '.join(str(d.date()) for d in gaps)} in this "
                "download or an earlier one that agrees with it")
            left_out.append(t)
    return px.drop(columns=left_out), left_out


def fetch_returns(tickers: list[str], start: str, cache_dir: Path, log=print) -> pd.DataFrame:
    from ..data.sources import fetch_yahoo_daily
    end = (pd.Timestamp.now(tz="UTC") + pd.Timedelta(days=2)).strftime("%Y-%m-%d")
    closes = {}
    for t in tickers:
        df = completed_sessions(fetch_yahoo_daily(t, cache_dir, start=start, end=end))
        closes[t] = df["adjclose"].astype(float)
        log(f"[daily] {t}: {df.index[0].date()} .. {df.index[-1].date()}")
    px, _ = complete_recent(pd.DataFrame(closes), Path(cache_dir), log)
    # the same construction as scripts/build_data.py (build_yahoo): align prices, then simple returns
    return px.sort_index().pct_change(fill_method=None)


def _flag(v) -> bool:
    """An alert flag read back from the track CSV (bool, or the text 'True'/'False')."""
    return bool(v) if isinstance(v, (bool, np.bool_)) else str(v).strip().lower() == "true"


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
    track_path = out / "daily_track.csv"
    track = pd.read_csv(track_path) if track_path.exists() else pd.DataFrame(columns=TRACK_COLUMNS)
    last_as_of = track.groupby("stock")["as_of"].max().astype(str).to_dict() if len(track) else {}
    rows = []
    for name, m in stocks.items():
        if name not in returns:
            continue
        f = stock_forecast(returns[name], m)
        h = f["history"]
        as_of = pd.Timestamp(f["as_of"]).date().isoformat()
        if as_of < last_as_of.get(name, ""):
            log(f"[daily] {name}: left out of this run: its prices end at {as_of}, before its last recorded as-of "
                f"date {last_as_of[name]}")
            continue
        # outcomes for earlier forecasts: the row for date d+1 holds the realised burst of day d+1
        dates = [d for d in h["date"] if d is not None]
        nxt = {dates[i].date().isoformat(): (dates[i + 1].date().isoformat(), h["burst"].iloc[i + 1],
                                              h["abs_over_q"].iloc[i + 1]) for i in range(len(dates) - 1)}
        rows.append({"as_of": as_of, "stock": name, "p_hawkes": f["p_hawkes"], "alert_hawkes": f["alert_hawkes"],
                     "p_ewma_t": f["p_ewma_t"], "alert_ewma_t": f["alert_ewma_t"], "run_utc": run_utc,
                     "_next": nxt})
    if not rows:
        raise RuntimeError("no stock has complete, current prices in this run; nothing was written")
    nxt_all = {r["stock"]: r.pop("_next") for r in rows}
    new = pd.DataFrame(rows)
    new["next_session"] = None
    new["burst_next"] = np.nan
    new["abs_return_next_over_q"] = np.nan
    if track.empty:
        track = new[TRACK_COLUMNS].copy()
    else:
        # the first forecast recorded for a stock and as-of date stays: a re-run (a weekend run repeats Friday's date)
        # adds nothing, and a later download (dividend-adjusted, say) never rewrites a forecast made earlier
        fresh = ~new.set_index(["as_of", "stock"]).index.isin(track.set_index(["as_of", "stock"]).index)
        if fresh.any():
            track = pd.concat([track, new.loc[fresh, TRACK_COLUMNS]], ignore_index=True)
    # fill realised outcomes where the next session is now known; like the forecast, an outcome is written only once
    for i, row in track.iterrows():
        if pd.notna(row["burst_next"]):
            continue
        info = nxt_all.get(row["stock"], {}).get(str(row["as_of"]))
        if info is not None and not (isinstance(info[1], float) and math.isnan(info[1])):
            track.at[i, "next_session"] = info[0]
            track.at[i, "burst_next"] = float(info[1])
            track.at[i, "abs_return_next_over_q"] = float(info[2])
    track = track.sort_values(["as_of", "stock"]).reset_index(drop=True)
    # the alerts shown are the forecasts in the track record: a re-run for the same as-of date shows the first one
    rec = track.set_index(["as_of", "stock"])
    latest = []
    for r in rows:
        k, m = rec.loc[(r["as_of"], r["stock"])], stocks[r["stock"]]
        latest.append({"stock": r["stock"], "as_of": r["as_of"], "p_hawkes": float(k["p_hawkes"]),
                       "alert_hawkes": _flag(k["alert_hawkes"]), "threshold_hawkes": m["threshold_hawkes"],
                       "p_ewma_t": float(k["p_ewma_t"]), "alert_ewma_t": _flag(k["alert_ewma_t"]),
                       "threshold_ewma_t": m["threshold_ewma_t"], "run_utc": str(k["run_utc"])})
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
