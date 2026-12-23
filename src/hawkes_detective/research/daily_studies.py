"""Daily studies: large moves of 12 semiconductor stocks, a survivorship-free sector index (SEMI) and the market
(MKT). CRSP 1990-2024 (train 2000-2012, test 2013-2024) and Yahoo 2025-01-02 to 2026-11-27 (fresh window).
All models are discrete-time Hawkes / Poisson models (same-day events never excite each other).

Without WRDS access, ``HMD_DAILY_SOURCE=yahoo`` runs every study on Yahoo adjusted closes alone (2000 onwards) and
writes records with a ``-YF`` suffix, so the pre-registered CRSP records are never overwritten. That mode is not
survivorship-free: Yahoo lists only today's tickers, so the sector index is the 12 named stocks and MKT is SPY."""
from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import optimize, stats

from .. import diagnostics as Dg
from .. import export, inference, metrics
from ..data import events as E
from ..data.sources import SECTOR_EXTRA, SEMI_TICKERS
from ..discrete import cooccurrence, fit_discrete, per_day_loglik

ROOT = Path(__file__).resolve().parents[3]
PROC = ROOT / "data" / "processed"
NODES = SEMI_TICKERS + ["SEMI", "MKT"]
K_PRIMARY = 2.5
DATASETS = ["crsp_daily_returns", "yahoo_daily_returns"]
YAHOO_NOTE = ("Yahoo-only mode (HMD_DAILY_SOURCE=yahoo): the functional alternative for users without WRDS/CRSP "
              "access. Adjusted closes of today's listed tickers from 2000, so the sector index SEMI is the 12 named "
              "stocks (no delisted firms: survivorship bias) and MKT is the SPY ETF. The records without the -YF "
              "suffix, on CRSP, are the pre-registered results.")


def source() -> str:
    """'crsp' (default: the statarb CRSP panel, which needs WRDS) or 'yahoo' (HMD_DAILY_SOURCE=yahoo)."""
    s = os.environ.get("HMD_DAILY_SOURCE", "crsp").strip().lower()
    if s not in ("crsp", "yahoo"):
        raise ValueError(f"HMD_DAILY_SOURCE must be 'crsp' or 'yahoo', not {s!r}")
    return s


def _write(experiment_id: str, title: str, question: str, result_kind: str, oos: bool, datasets: list[str],
           parameters: dict, metrics_: dict, verdict: str, **kw):
    """export.write_experiment, with the Yahoo-only mode's own experiment id, data list and disclosure."""
    if source() == "yahoo":
        experiment_id, title = experiment_id + "-YF", title.replace("1990", "2000") + " (Yahoo-only mode)"
        datasets = ["yahoo_daily_returns"]
        parameters = {"data_source": "yahoo (HMD_DAILY_SOURCE=yahoo)", **parameters}
        kw["notes"] = (kw.get("notes", "") + " " + YAHOO_NOTE).strip()
        kw["period"] = kw.get("period", "").replace("1990", "2000")
    return export.write_experiment(experiment_id, title, question, result_kind, oos, datasets, parameters, metrics_,
                                   verdict, **kw)


def load_returns() -> pd.DataFrame:
    if source() == "yahoo":
        y = pd.read_parquet(PROC / "yahoo_daily_returns.parquet")
        R = y[SEMI_TICKERS].copy()
        R["SEMI"] = y[SEMI_TICKERS].mean(axis=1, skipna=True)
        R["MKT"] = y["SPY"]
        return R.sort_index()
    r = pd.read_parquet(PROC / "crsp_daily_returns.parquet")
    R = r[SEMI_TICKERS].copy()
    R["SEMI"] = r[SEMI_TICKERS + SECTOR_EXTRA].mean(axis=1, skipna=True)
    R["MKT"] = r["MKT"]
    y = pd.read_parquet(PROC / "yahoo_daily_returns.parquet").loc["2025-01-01":]
    Ry = y[SEMI_TICKERS].copy()
    Ry["SEMI"] = y[SEMI_TICKERS].mean(axis=1, skipna=True)
    Ry["MKT"] = y["SPY"]
    return pd.concat([R, Ry]).sort_index()


def panel(k: float = K_PRIMARY):
    return panel_from(load_returns(), k)


def panel_from(R: pd.DataFrame, k: float = K_PRIMARY):
    """Events, validity mask, calendar years and the train / test / fresh row ranges for any daily return panel."""
    N = E.large_move_events(R, k).astype(int)
    sig_prev = pd.DataFrame({c: E.ewma_sigma(R[c]).shift(1) for c in R.columns})
    valid = R.notna() & sig_prev.notna()
    years = R.index.year.to_numpy()
    idx = R.index
    rows = {"train": (int(idx.searchsorted(pd.Timestamp("2000-01-01"))), int(idx.searchsorted(pd.Timestamp("2013-01-01")))),
            "test": (int(idx.searchsorted(pd.Timestamp("2013-01-01"))), int(idx.searchsorted(pd.Timestamp("2025-01-01")))),
            "fresh": (int(idx.searchsorted(pd.Timestamp("2025-01-01"))), len(idx))}
    return R, N, valid, years, rows


def _monthly(ll: np.ndarray, dates: pd.DatetimeIndex) -> np.ndarray:
    s = pd.Series(ll, index=dates)
    return s.groupby([dates.year, dates.month]).sum().to_numpy()


def _four_models(N1, V1, years, tr):
    return {"P0": fit_discrete(N1, *tr, excitation=False, valid=V1),
            "P1": fit_discrete(N1, *tr, periods=years, excitation=False, valid=V1),
            "H0": fit_discrete(N1, *tr, valid=V1),
            "H1": fit_discrete(N1, *tr, periods=years, valid=V1)}


ALPHA_ZERO = 1e-12     # a fitted branching ratio at or below this sits on its zero bound


def _oos(fits, N1, V1, years, win, dates):
    out = {}
    for k, f in fits.items():
        ll = per_day_loglik(f, N1, *win, periods=years, valid=V1)[:, 0]
        out[k] = _monthly(ll, dates[win[0]:win[1]])
    # A self-exciting fit whose excitation sits on the zero bound IS its Poisson counterpart: same likelihood, same
    # baseline MLE. The optimiser's last digits (gains of 1e-8 nats) are not a difference between the models, but a
    # t-statistic on them can be anything, so the two are scored identically (gain 0, t = 0).
    for h, p in (("H0", "P0"), ("H1", "P1")):
        if float(np.max(fits[h].alpha)) <= ALPHA_ZERO:
            out[h] = out[p].copy()
    return out


def run_q1():
    R, N, valid, years, rows = panel()
    dates = R.index
    recs = []
    for d, name in enumerate(NODES):
        N1, V1 = N.iloc[:, [d]].to_numpy(), valid.iloc[:, [d]].to_numpy()
        fits = _four_models(N1, V1, years, rows["train"])
        rec = {"series": name, "n_train": int(fits["H0"].n_events[0]),
               "n_test": int(N1[rows["test"][0]:rows["test"][1]].sum()),
               "H0_alpha": float(fits["H0"].alpha[0, 0]), "H0_se_alpha": float(fits["H0"].se_alpha[0, 0]),
               "H0_mean_lag_days": float(1 / (1 - np.exp(-fits["H0"].beta[0]))),
               "H1_alpha": float(fits["H1"].alpha[0, 0])}
        for win in ("test", "fresh"):
            o = _oos(fits, N1, V1, years, rows[win], dates)
            for a, b in (("H1", "P1"), ("H0", "P0")):
                dlt = o[a] - o[b]
                nw = Dg.newey_west_tstat(dlt)
                rec[f"{win}_{a}_vs_{b}_gain"] = float(dlt.sum())
                rec[f"{win}_{a}_vs_{b}_t"] = nw["t"]
                rec[f"{win}_{a}_vs_{b}_p"] = float(stats.norm.sf(nw["t"])) if np.isfinite(nw["t"]) else float("nan")
        recs.append(rec)
    df = pd.DataFrame(recs)
    df["test_H1_vs_P1_p_holm"] = inference.holm(df["test_H1_vs_P1_p"].fillna(1).to_numpy())
    df["test_H0_vs_P0_p_holm"] = inference.holm(df["test_H0_vs_P0_p"].fillna(1).to_numpy())
    sup = int((df.test_H1_vs_P1_p_holm < 0.05).sum())
    m = {"n_series": len(df), "n_supported_H1_vs_P1": sup,
         "n_supported_H0_vs_P0": int((df.test_H0_vs_P0_p_holm < 0.05).sum()),
         "median_alpha_H0": float(df.H0_alpha.median()), "median_alpha_H1": float(df.H1_alpha.median()),
         "n_positive_test_gain_H1_vs_P1": int((df.test_H1_vs_P1_gain > 0).sum())}
    verdict = (f"Daily large moves (|r| > 2.5 sigma): self-exciting model beats the same-baseline Poisson model out of sample "
               f"(2013-2024) for {sup}/{len(df)} series after Holm; against a constant-rate Poisson model for "
               f"{m['n_supported_H0_vs_P0']}/{len(df)}.")
    _write("HMD-Q1-DAILY", "Hawkes vs Poisson out of sample: daily large moves", "Q1", "out_of_sample", True,
           DATASETS, {"event": "|r_t| > 2.5 sigma_{t-1} (EWMA 0.94, past data only)",
                      "train": "2000-2012", "test": "2013-2024", "fresh": "2025-01-02 to 2026-11-27",
                      "blocks": "calendar months", "P1/H1 baseline": "per calendar year, last training year carried forward"},
           m, verdict, tables={"by_series": df}, period="2000-2026")
    return df


def run_q2():
    R, N, valid, years, rows = panel()
    idx = R.index
    edges = [pd.Timestamp(f"{y}-01-01") for y in range(1990, 2030, 5)]
    win_rows = [(int(idx.searchsorted(edges[i])), int(idx.searchsorted(edges[i + 1]))) for i in range(7)]
    recs, wins = [], []
    for d, name in enumerate(NODES):
        N1, V1 = N.iloc[:, [d]].to_numpy(), valid.iloc[:, [d]].to_numpy()
        used = [(a, b) for a, b in win_rows if V1[a:b].sum() > 250]
        if len(used) < 2:
            continue
        lo, hi = used[0][0], used[-1][1]
        pooled = fit_discrete(N1, lo, hi, periods=years, valid=V1)
        ll_sum, al = 0.0, []
        for (a, b) in used:
            f = fit_discrete(N1, a, b, periods=years, valid=V1)
            ll_sum += f.loglik
            al.append(float(f.alpha[0, 0]))
            wins.append({"series": name, "start": str(idx[a].date()), "end": str(idx[b - 1].date()), "n": int(f.n_events[0]),
                         "alpha": float(f.alpha[0, 0]), "se_alpha": float(f.se_alpha[0, 0]),
                         "mean_lag_days": float(1 / (1 - np.exp(-f.beta[0])))})
        lr = 2 * (ll_sum - pooled.loglik)
        dfree = 2 * (len(used) - 1)
        al = np.array(al)
        recs.append({"series": name, "n_windows": len(used), "pooled_alpha": float(pooled.alpha[0, 0]), "lr": lr, "df": dfree,
                     "p_value": float(stats.chi2.sf(max(lr, 0), dfree)), "alpha_min": al.min(), "alpha_max": al.max(),
                     "alpha_cv": float(al.std(ddof=1) / al.mean()) if al.mean() > 0 else float("nan")})
    df, wdf = pd.DataFrame(recs), pd.DataFrame(wins)
    m = {"n_series": len(df), "n_equality_rejected_1pct": int((df.p_value < 0.01).sum()),
         "n_min_alpha_above_0p1": int((df.alpha_min > 0.1).sum()), "median_alpha_cv": float(df.alpha_cv.median())}
    verdict = (f"Equal self-excitation across 5-year windows rejected at 1% for {m['n_equality_rejected_1pct']}/{len(df)} "
               f"series; the branching ratio exceeds 0.1 in every window for {m['n_min_alpha_above_0p1']}/{len(df)}.")
    _write("HMD-Q2-DAILY", "Stability of self-excitation across 5-year windows (1990-2024)", "Q2",
           "historical", False, DATASETS[:1],
           {"windows": "1990-94 ... 2020-24 (windows with >250 valid days)", "baseline": "per calendar year",
            "test": "LR of common (alpha, beta), chi2(2 x (windows - 1))"},
           m, verdict, tables={"by_series": df, "by_window": wdf}, period="1990-2024")
    return df


def _t_dof(z):
    z = z[np.isfinite(z)]

    def nll(lnu):
        nu = 2.0 + np.exp(lnu)
        s = np.sqrt(nu / (nu - 2.0))
        return -np.sum(stats.t.logpdf(z * s, nu) + np.log(s))

    res = optimize.minimize_scalar(nll, bounds=(np.log(0.05), np.log(200)), method="bounded")
    return 2.0 + float(np.exp(res.x))


def _burst_setup():
    R, N, valid, years, rows = panel()
    tr = rows["train"]
    out = {}
    for name in SEMI_TICKERS:
        r = R[name]
        sig_prev = E.ewma_sigma(r).shift(1)
        v = (r.notna() & sig_prev.notna()).to_numpy()
        a = r.abs().to_numpy()
        q = np.nanquantile(a[tr[0]:tr[1]][v[tr[0]:tr[1]]], 0.975)
        burst = (a > q) & v
        B = burst.astype(int)[:, None]
        fit = fit_discrete(B, *tr, valid=v[:, None])
        lam = fit.intensity(B)[:, 0]
        p_h = -np.expm1(-lam)
        z = (r / sig_prev).to_numpy()
        nu = _t_dof(z[tr[0]:tr[1]][v[tr[0]:tr[1]]])
        sc = np.sqrt(nu / (nu - 2.0))
        p_e = 2 * stats.t.sf(q / sig_prev.to_numpy() * sc, nu)
        base = float(burst[tr[0]:tr[1]][v[tr[0]:tr[1]]].mean())
        out[name] = {"burst": burst, "valid": v, "p_h": p_h, "p_e": p_e, "base": base, "q": q, "nu": nu,
                     "alpha": float(fit.alpha[0, 0]), "mu": float(fit.mu[0, 0]), "beta": float(fit.beta[0])}
    return R.index, rows, out


def daily_alert_model() -> dict:
    """The burst-alert model of HMD-X3-ALERTS-DAILY, frozen for live use (live/daily.py).

    Everything is estimated on 2000-2012 only, exactly as in run_alerts. A self-check recomputes the Hawkes
    probabilities on the whole panel from the exported numbers alone and reports the largest difference."""
    from ..discrete import geometric_features
    if source() != "crsp":
        raise SystemExit("results/live/daily_alert_model.json is trained on CRSP 2000-2012 and committed with the "
                         "repository; rebuilding it needs the CRSP panel (unset HMD_DAILY_SOURCE)")
    dates, rows, S = _burst_setup()
    tr = rows["train"]
    stocks, max_diff = {}, 0.0
    for name, s in S.items():
        v = s["valid"]
        mtr = np.zeros(len(v), bool)
        mtr[tr[0]:tr[1]] = True
        mtr &= v
        ph, pe = s["p_h"], s["p_e"]
        thr_h = float(np.quantile(ph[mtr], 0.9))
        rate = float((ph[mtr] > thr_h).mean())
        thr_e = float(np.quantile(pe[mtr], 1 - rate))
        F = geometric_features(s["burst"].astype(float)[:, None], s["beta"])[:, 0]
        re = -np.expm1(-(s["mu"] + s["alpha"] * F))
        max_diff = max(max_diff, float(np.max(np.abs(re - ph))))
        stocks[name] = {"q_abs_return": float(s["q"]), "mu": s["mu"], "alpha": s["alpha"], "beta": s["beta"],
                        "t_dof": float(s["nu"]), "threshold_hawkes": thr_h, "threshold_ewma_t": thr_e,
                        "train_alert_rate": rate, "train_burst_rate": float(s["base"])}
    return {"schema": "hmd-daily-alert-model-1.0", "source_experiment": "HMD-X3-ALERTS-DAILY",
            "train_window": [str(dates[tr[0]].date()), str(dates[tr[1] - 1].date())],
            "event": "burst day: |r_t| above the stock's training 97.5% quantile of |r|",
            "hawkes": "discrete-time Hawkes, constant baseline: lambda_t = mu + alpha * F_t, "
                      "F_t = sum_{k>=1} (1 - a) a^(k-1) B_{t-k}, a = exp(-beta); P(burst) = 1 - exp(-lambda_t)",
            "alert": "P(burst tomorrow) above the training 90th percentile",
            "comparator": "EWMA(0.94) volatility with Student-t tails, alert at the same training alert rate",
            "ewma": {"lambda": 0.94, "burn": 60}, "self_check_max_abs_diff": max_diff,
            "datasets": export.data_provenance(DATASETS), "stocks": stocks}


def run_q3():
    dates, rows, S = _burst_setup()
    recs = []
    pooled = {}
    for win in ("test", "fresh"):
        a, b = rows[win]
        diffs_he, diffs_hb = [], []
        for name, s in S.items():
            v = s["valid"][a:b]
            y = s["burst"][a:b][v]
            ph, pe = np.clip(s["p_h"][a:b][v], 1e-6, 1 - 1e-6), np.clip(s["p_e"][a:b][v], 1e-6, 1 - 1e-6)
            pb = np.full(y.size, s["base"])
            lsh = y * np.log(ph) + (1 - y) * np.log(1 - ph)
            lse = y * np.log(pe) + (1 - y) * np.log(1 - pe)
            lsb = y * np.log(pb) + (1 - y) * np.log(1 - pb)
            recs.append({"stock": name, "window": win, "n_days": int(y.size), "bursts": int(y.sum()), "q": s["q"],
                         "nu": s["nu"], "alpha": s["alpha"], "logscore_hawkes": float(lsh.mean()),
                         "logscore_ewma_t": float(lse.mean()), "logscore_base": float(lsb.mean()),
                         "auc_hawkes": metrics.auc(y, ph), "auc_ewma_t": metrics.auc(y, pe)})
            sh = pd.Series(lsh - lse, index=dates[a:b][v])
            sb = pd.Series(lsh - lsb, index=dates[a:b][v])
            diffs_he.append(sh)
            diffs_hb.append(sb)
        dhe = pd.concat(diffs_he, axis=1).mean(axis=1)
        dhb = pd.concat(diffs_hb, axis=1).mean(axis=1)
        pooled[win] = {"hawkes_vs_ewma": Dg.newey_west_tstat(dhe.to_numpy()), "hawkes_vs_base": Dg.newey_west_tstat(dhb.to_numpy())}
    df = pd.DataFrame(recs)
    t_he = pooled["test"]["hawkes_vs_ewma"]["t"]
    sup = bool(t_he > 1.645)
    m = {"test_t_hawkes_vs_ewma": t_he, "test_p_hawkes_vs_ewma": float(stats.norm.sf(t_he)),
         "test_t_hawkes_vs_base": pooled["test"]["hawkes_vs_base"]["t"],
         "fresh_t_hawkes_vs_ewma": pooled["fresh"]["hawkes_vs_ewma"]["t"],
         "fresh_t_hawkes_vs_base": pooled["fresh"]["hawkes_vs_base"]["t"],
         "median_auc_hawkes_test": float(df[df.window == "test"].auc_hawkes.median()),
         "median_auc_ewma_test": float(df[df.window == "test"].auc_ewma_t.median()), "supported": sup}
    verdict = (f"Burst-day forecasts 2013-2024: Hawkes vs EWMA-t log score t = {t_he:.2f} "
               f"({'Hawkes better' if t_he > 0 else 'EWMA better'}); vs the base rate t = {m['test_t_hawkes_vs_base']:.2f}. "
               f"Pre-registered rule (beat EWMA, p < 0.05): {'supported' if sup else 'not supported'}.")
    _write("HMD-Q3-DAILY", "Predicting volatility bursts: Hawkes vs EWMA volatility", "Q3", "out_of_sample",
           True, DATASETS, {"burst": "|r_t| above the training 97.5% quantile", "hawkes": "univariate discrete Hawkes, constant baseline",
                            "ewma": "EWMA 0.94 volatility + Student-t (dof fitted on training)",
                            "test": "Diebold-Mariano on daily mean log-score differences, Newey-West"},
           m, verdict, tables={"by_stock": df}, period="2013-2026")
    return df


def run_alerts():
    dates, rows, S = _burst_setup()
    tr = rows["train"]
    recs = []
    for name, s in S.items():
        v = s["valid"]
        ph, pe, y = s["p_h"], s["p_e"], s["burst"]
        mtr = np.zeros(len(y), bool)
        mtr[tr[0]:tr[1]] = True
        mtr &= v
        thr_h = np.quantile(ph[mtr], 0.9)
        rate = float((ph[mtr] > thr_h).mean())
        thr_e = np.quantile(pe[mtr], 1 - rate)
        for win in ("test", "fresh"):
            a, b = rows[win]
            vv = v[a:b]
            yy = y[a:b][vv]
            for label, p, thr in (("hawkes", ph, thr_h), ("ewma_t", pe, thr_e)):
                pr = metrics.precision_recall_at(yy, p[a:b][vv] > thr)
                recs.append({"stock": name, "window": win, "rule": label, **pr})
    df = pd.DataFrame(recs)
    agg = df.groupby(["window", "rule"])[["tp", "fp", "fn"]].sum()
    agg["precision"] = agg.tp / (agg.tp + agg.fp)
    agg["recall"] = agg.tp / (agg.tp + agg.fn)
    m = {}
    for win in ("test", "fresh"):
        for rule in ("hawkes", "ewma_t"):
            m[f"{win}_{rule}_precision"] = float(agg.loc[(win, rule), "precision"])
            m[f"{win}_{rule}_recall"] = float(agg.loc[(win, rule), "recall"])
        h, e = agg.loc[(win, "hawkes")], agg.loc[(win, "ewma_t")]
        n1, n2 = h.tp + h.fp, e.tp + e.fp
        p1, p2 = h.tp / n1, e.tp / n2
        pp = (h.tp + e.tp) / (n1 + n2)
        z = (p1 - p2) / np.sqrt(pp * (1 - pp) * (1 / n1 + 1 / n2))
        m[f"{win}_precision_diff_z"] = float(z)
    verdict = (f"Alerts at the training 90th percentile, 2013-2024: Hawkes precision {m['test_hawkes_precision']:.1%} "
               f"vs EWMA-t {m['test_ewma_t_precision']:.1%} at the same training alert rate (z = {m['test_precision_diff_z']:.2f}); "
               f"fresh 2025-26: {m['fresh_hawkes_precision']:.1%} vs {m['fresh_ewma_t_precision']:.1%}.")
    _write("HMD-X3-ALERTS-DAILY", "Event-intensity alert system: daily burst alerts", "X3", "out_of_sample", True,
           DATASETS, {"rule": "Hawkes P(burst tomorrow) > training 90th percentile",
                      "comparator": "EWMA-t alert with the same training alert rate"},
           m, verdict, tables={"by_stock": df, "pooled": agg.reset_index()}, period="2013-2026")
    return df


def run_q4(n_shifts=50):
    R, N, valid, years, rows = panel()
    Nn, Vn = N.to_numpy(), valid.to_numpy()
    start, stop = rows["train"][0], rows["test"][1]          # full CRSP window 2000-2024
    D = len(NODES)
    print("  Q4 daily: full network", flush=True)
    full = fit_discrete(Nn, start, stop, names=NODES, periods=years, valid=Vn)
    from ..inference import lr_test_boundary
    lrs = []
    for d in range(D):
        for e in range(D):
            if d == e:
                continue
            fz = np.zeros((D, D), bool)
            fz[d, e] = True
            r_ = fit_discrete(Nn, start, stop, names=NODES, periods=years, valid=Vn, beta=full.beta, fixed_zero=fz, targets=[d])
            t = lr_test_boundary(full.loglik_by_target[d], r_.loglik_by_target[d])
            lrs.append({"target": NODES[d], "source": NODES[e], "alpha": float(full.alpha[d, e]),
                        "se": float(full.se_alpha[d, e]), "lr": t["lr"], "p_value": t["p_value"]})
    lr_df = pd.DataFrame(lrs)
    lr_df["p_holm"] = inference.holm(lr_df.p_value.to_numpy())
    lam = full.intensity(Nn, years)
    rws = np.arange(start, stop)
    co = cooccurrence(Nn, lam, rws, Vn)
    ratio = np.array(co["ratio"], dtype=float)
    obs = np.array(co["observed"], dtype=float)
    print("  Q4 daily: placebo", flush=True)
    rng = np.random.default_rng(20261128)
    nv = NODES.index("NVDA")
    plac = []
    span = stop - start
    obs_alpha = {d: float(full.alpha[d, nv]) for d in range(D) if d != nv}
    null = {d: [] for d in obs_alpha}
    for _ in range(n_shifts):
        sft = int(rng.integers(int(0.05 * span), int(0.95 * span)))
        Ns = Nn.copy()
        Ns[start:stop, nv] = np.roll(Nn[start:stop, nv], sft)
        Vs = Vn.copy()
        Vs[start:stop, nv] = np.roll(Vn[start:stop, nv], sft)
        for d in obs_alpha:
            f = fit_discrete(Ns, start, stop, names=NODES, periods=years, valid=Vs, beta=full.beta, targets=[d])
            null[d].append(float(f.alpha[d, nv]))
    for d, a in obs_alpha.items():
        nl = np.array(null[d])
        plac.append({"target": NODES[d], "alpha_from_NVDA": a, "placebo_mean": float(nl.mean()),
                     "placebo_q95": float(np.quantile(nl, 0.95)), "p_value": float((1 + (nl >= a).sum()) / (1 + nl.size))})
    pl_df = pd.DataFrame(plac)
    off = ~np.eye(D, dtype=bool)
    # out-of-sample value of the cross links: network vs. own-excitation-only model, trained 2000-2012
    tr = rows["train"]
    net_tr = fit_discrete(Nn, *tr, names=NODES, periods=years, valid=Vn)
    own_tr = fit_discrete(Nn, *tr, names=NODES, periods=years, valid=Vn, fixed_zero=off)
    oos = {}
    for win in ("test", "fresh"):
        a, b = rows[win]
        ln = per_day_loglik(net_tr, Nn, a, b, years, Vn).sum(axis=1)
        lo = per_day_loglik(own_tr, Nn, a, b, years, Vn).sum(axis=1)
        dts = R.index[a:b]
        dm = _monthly(ln - lo, dts)
        nw = Dg.newey_west_tstat(dm)
        oos[win] = {"gain": float(dm.sum()), "t": nw["t"]}
    sig = lr_df[lr_df.p_holm < 0.05]
    m = {"n_pairs": len(lr_df), "n_significant_holm": len(sig), "median_cooccurrence_ratio": float(np.nanmedian(ratio[off])),
         "share_pairs_ratio_above_2": float(np.nanmean(ratio[off] > 2)), "spectral_radius": full.spectral_radius,
         "n_nvda_links_beating_placebo": int((pl_df.p_value < 0.05).sum()),
         "oos_test_gain_network_vs_own": oos["test"]["gain"], "oos_test_t_network_vs_own": oos["test"]["t"],
         "oos_fresh_gain_network_vs_own": oos["fresh"]["gain"], "oos_fresh_t_network_vs_own": oos["fresh"]["t"]}
    verdict = (f"Same-day co-occurrence of large moves is {m['median_cooccurrence_ratio']:.1f}x what conditional independence "
               f"implies (median pair), but only {len(sig)}/{len(lr_df)} lagged links are significant after Holm, and "
               f"{m['n_nvda_links_beating_placebo']}/13 NVDA->peer links beat the placebo: mostly correlated, little "
               f"directional excitation at daily frequency. Cross links out of sample (2013-2024): t = {oos['test']['t']:.2f}.")
    mat = pd.DataFrame(full.alpha, index=NODES, columns=NODES).reset_index().rename(columns={"index": "target"})
    cor = pd.DataFrame(ratio, index=NODES, columns=NODES).reset_index().rename(columns={"index": "series"})
    obsdf = pd.DataFrame(obs, index=NODES, columns=NODES).reset_index().rename(columns={"index": "series"})
    _write("HMD-Q4-DAILY", "Daily contagion network: directional or merely correlated?", "Q4", "historical",
           False, DATASETS[:1],
           {"nodes": NODES, "event": "|r| > 2.5 sigma", "window": "2000-2024 (history from 1990)",
            "model": "14-dim discrete-time Hawkes, per-target decay, yearly baselines",
            "placebo_shifts": n_shifts},
           m, verdict, tables={"branching_matrix": mat, "lr_tests": lr_df, "cooccurrence_ratio": cor,
                               "cooccurrence_observed": obsdf, "nvda_placebo": pl_df},
           period="2000-2024", extra={"beta": full.beta.tolist(), "oos_network_vs_own": oos})
    return lr_df, pl_df


def run_q5():
    R, N, valid, years, rows = panel()
    dates = R.index
    recs = []
    tot = None
    for d, name in enumerate(NODES):
        N1, V1 = N.iloc[:, [d]].to_numpy(), valid.iloc[:, [d]].to_numpy()
        fits = _four_models(N1, V1, years, rows["train"])
        o = _oos(fits, N1, V1, years, rows["fresh"], dates)
        dlt = o["H1"] - o["P1"]
        tot = dlt if tot is None else tot + dlt
        test_fit = fit_discrete(N1, *rows["test"], valid=V1)
        a, se = float(test_fit.alpha[0, 0]), float(test_fit.se_alpha[0, 0])
        recs.append({"series": name, "fresh_events": int(N1[rows["fresh"][0]:].sum()), "fresh_gain_H1_vs_P1": float(dlt.sum()),
                     "fresh_gain_H0_vs_P0": float((o["H0"] - o["P0"]).sum()), "test_window_alpha": a,
                     "test_window_alpha_lo": a - 1.96 * se, "test_window_alpha_hi": a + 1.96 * se})
    df = pd.DataFrame(recs)
    nw = Dg.newey_west_tstat(tot)
    share = float((df.fresh_gain_H1_vs_P1 > 0).mean())
    sup = share >= 0.8 and nw["t"] > 2
    m = {"share_positive_fresh_gain": share, "pooled_fresh_t": nw["t"],
         "share_positive_fresh_gain_H0_vs_P0": float((df.fresh_gain_H0_vs_P0 > 0).mean()),
         "n_test_alpha_ci_above_0": int((df.test_window_alpha_lo > 0).sum()), "supported": bool(sup)}
    verdict = (f"Fresh 2025-2026 data, models trained on 2000-2012: clustering model beats same-baseline Poisson for "
               f"{share:.0%} of series (pooled t = {nw['t']:.2f}): {'supported' if sup else 'not supported'}. "
               f"Branching ratio re-estimated on 2013-2024 has a 95% interval above zero for {m['n_test_alpha_ci_above_0']}/{len(df)}.")
    _write("HMD-Q5-DAILY", "Does daily clustering survive in fresh 2025-2026 data?", "Q5", "out_of_sample", True,
           DATASETS, {"train": "2000-2012", "fresh": "2025-01-02 to 2026-11-27 (Yahoo)",
                      "baseline": "per calendar year; 2012 level carried forward"},
           m, verdict, tables={"by_series": df}, period="2025-2026")
    return df


def run_direction(cost_bps=5.0):
    R, N, valid, years, rows = panel()
    up, dn = E.signed_large_moves(R, K_PRIMARY)
    recs = []
    pnl_all = []
    for name in SEMI_TICKERS:
        Nud = np.column_stack([up[name].to_numpy(int), dn[name].to_numpy(int)])
        v = valid[name].to_numpy()
        V2 = np.column_stack([v, v])
        f = fit_discrete(Nud, *rows["train"], names=["up", "down"], valid=V2)
        lam = f.intensity(Nud)
        tot_tr = lam[rows["train"][0]:rows["train"][1]].sum(axis=1)
        thr = 2 * np.mean(tot_tr[v[rows["train"][0]:rows["train"][1]]])
        r = R[name].to_numpy()
        for win in ("test", "fresh"):
            a, b = rows[win]
            sig = (lam[a:b].sum(axis=1) > thr) & v[a:b] & np.isfinite(r[a:b])
            pos = np.sign(lam[a:b, 0] - lam[a:b, 1])
            ret = pos * r[a:b] - 2 * cost_bps / 1e4
            rr = ret[sig]
            hit = float(np.mean(np.sign(r[a:b][sig]) == pos[sig])) if sig.any() else float("nan")
            nw = Dg.newey_west_tstat(rr) if rr.size > 5 else {"t": float("nan"), "mean": float("nan")}
            recs.append({"stock": name, "window": win, "signal_days": int(sig.sum()), "hit_rate": hit,
                         "mean_net_return_bps": float(rr.mean() * 1e4) if rr.size else float("nan"), "t": nw["t"],
                         "alpha_up_from_up": float(f.alpha[0, 0]), "alpha_up_from_down": float(f.alpha[0, 1]),
                         "alpha_down_from_up": float(f.alpha[1, 0]), "alpha_down_from_down": float(f.alpha[1, 1])})
            if win == "test":
                pnl_all.append(pd.Series(ret[sig], index=R.index[a:b][sig]))
    df = pd.DataFrame(recs)
    pooled = pd.concat(pnl_all).groupby(level=0).mean().sort_index()
    nw = Dg.newey_west_tstat(pooled.to_numpy())
    m = {"test_signal_days_total": int(df[df.window == "test"].signal_days.sum()),
         "test_pooled_mean_net_bps": float(pooled.mean() * 1e4), "test_pooled_t": nw["t"],
         "test_median_hit_rate": float(df[df.window == "test"].hit_rate.median()),
         "fresh_median_hit_rate": float(df[df.window == "fresh"].hit_rate.median())}
    verdict = (f"Signed large moves do not forecast the next day's direction usefully: pooled net return "
               f"{m['test_pooled_mean_net_bps']:.1f} bps per signal day (t = {nw['t']:.2f}) in 2013-2024 after 5 bps per side.")
    _write("HMD-X2-DIRECTION-DAILY", "Do up/down large moves predict tomorrow's direction?", "X2", "backtest",
           True, DATASETS, {"model": "2-type discrete Hawkes (up, down) per stock, trained 2000-2012",
                            "signal": "total intensity > 2x training mean; position = sign(lambda_up - lambda_down)",
                            "costs_bps_per_side": cost_bps},
           m, verdict, tables={"by_stock": df}, costs="5 bps per side", period="2013-2026")
    return df
