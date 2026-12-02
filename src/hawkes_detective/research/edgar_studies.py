"""News, earnings and credit events from SEC EDGAR (open data).

* Earnings releases (8-K Item 2.02) of ~50 semiconductor issuers and all their 8-K filings, pooled into daily
  counts on business days; train 2009-2018, test 2019-2026-11.
* Bankruptcy / receivership 8-Ks (Item 1.03) of all SEC registrants, daily counts 2004-08-23 to 2026-11-27;
  train to 2014, test 2015 on; and a 6-sector multivariate model for cross-sector excitation.
* Earnings releases as exogenous news for daily large moves of the 12 semiconductor stocks.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from .. import diagnostics as Dg
from .. import export, inference
from ..discrete import fit_discrete, per_day_loglik
from ..inference import lr_test_boundary

ROOT = Path(__file__).resolve().parents[3]
PROC = ROOT / "data" / "processed"
SECTORS6 = ["Manufacturing", "Services", "Finance & real estate", "Mining & energy", "Transport & utilities", "Other"]


def _daily_counts(dates: pd.Series, start: str, end: str) -> pd.Series:
    idx = pd.bdate_range(start, end)
    d = pd.to_datetime(dates).dt.normalize()
    # weekend filings move to the next business day
    d = d.where(d.dt.dayofweek < 5, d + pd.offsets.BDay(1))
    c = d.value_counts().reindex(idx, fill_value=0).sort_index()
    return c


def _quarterly(ll, idx):
    return pd.Series(ll, index=idx).groupby([idx.year, idx.quarter]).sum().to_numpy()


def _compare(series: pd.Series, train_end: str, label: str, seasonal=None) -> dict:
    N = series.to_numpy()[:, None].astype(float)
    idx = series.index
    years = idx.year.to_numpy()
    s0 = 0
    s1 = int(idx.searchsorted(pd.Timestamp(train_end)))
    out = {"series": label, "n_train": int(N[:s1].sum()), "n_test": int(N[s1:].sum())}
    specs = {"P1": dict(periods=years, excitation=False), "H1": dict(periods=years)}
    if seasonal is not None:
        specs.update({"P1s": dict(periods=seasonal, excitation=False), "H1s": dict(periods=seasonal)})
    fits = {k: fit_discrete(N, s0, s1, **v) for k, v in specs.items()}
    q = {}
    for k, f in fits.items():
        per = seasonal if k.endswith("s") else years
        q[k] = _quarterly(per_day_loglik(f, N, s1, len(N), periods=per)[:, 0], idx[s1:])
    pairs = [("H1", "P1")] + ([("H1s", "P1s"), ("P1s", "P1")] if seasonal is not None else [])
    for a, b in pairs:
        nw = Dg.newey_west_tstat(q[a] - q[b])
        out[f"{a}_vs_{b}_gain"] = float((q[a] - q[b]).sum())
        out[f"{a}_vs_{b}_t"] = nw["t"]
        out[f"{a}_vs_{b}_p"] = float(stats.norm.sf(nw["t"])) if np.isfinite(nw["t"]) else float("nan")
    out["H1_alpha"] = float(fits["H1"].alpha[0, 0])
    out["H1_mean_lag_days"] = float(1 / (1 - np.exp(-fits["H1"].beta[0])))
    if seasonal is not None:
        out["H1s_alpha"] = float(fits["H1s"].alpha[0, 0])
    return out


def week_of_quarter(idx: pd.DatetimeIndex) -> np.ndarray:
    qstart = idx.to_period("Q").start_time
    return np.minimum(((idx - qstart).days // 7).to_numpy(), 13)


def run_news_and_earnings():
    er = pd.read_parquet(PROC / "edgar_earnings_releases.parquet")
    k8 = pd.read_parquet(PROC / "edgar_8k_filings.parquet")
    er_et = er.release_utc.dt.tz_convert("America/New_York").dt.tz_localize(None)
    k8_et = k8.acceptance_utc.dt.tz_convert("America/New_York").dt.tz_localize(None)
    s_er = _daily_counts(er_et[er_et >= "2009-01-01"], "2009-01-01", "2026-11-27")
    s_8k = _daily_counts(k8_et[k8_et >= "2009-01-01"], "2009-01-01", "2026-11-27")
    rows = [_compare(s_er, "2019-01-01", "earnings releases", week_of_quarter(s_er.index)),
            _compare(s_8k, "2019-01-01", "all 8-K filings", week_of_quarter(s_8k.index))]
    return pd.DataFrame(rows), s_er, s_8k


def run_bankruptcy():
    bk = pd.read_parquet(PROC / "edgar_bankruptcy_8k.parquet")
    bk = bk[bk.file_date >= "2004-08-23"].copy()
    s_all = _daily_counts(bk.file_date, "2004-08-23", "2026-11-27")
    # robustness (disclosed deviation): first Item 1.03 filing of each issuer within 365 days
    bk = bk.sort_values("file_date")
    first = []
    last_seen = {}
    for _, r in bk.iterrows():
        prev = last_seen.get(r.cik)
        if prev is None or (r.file_date - prev).days > 365:
            first.append(True)
            last_seen[r.cik] = r.file_date
        else:
            first.append(False)
    bk["first_in_episode"] = first
    s_first = _daily_counts(bk[bk.first_in_episode].file_date, "2004-08-23", "2026-11-27")
    rows = [_compare(s_all, "2015-01-01", "bankruptcy 8-Ks (all, pre-registered)"),
            _compare(s_first, "2015-01-01", "bankruptcy 8-Ks (first per issuer-episode, robustness)")]
    # 6-sector network (full window, descriptive)
    div = bk.division.where(bk.division.isin(SECTORS6[:-1]), "Other")
    sub = bk[bk.first_in_episode]
    divs = div[bk.first_in_episode]
    cols = []
    for sname in SECTORS6:
        cols.append(_daily_counts(sub.file_date[divs == sname], "2004-08-23", "2026-11-27").to_numpy())
    N = np.column_stack(cols).astype(float)
    years = s_all.index.year.to_numpy()
    full = fit_discrete(N, 0, len(N), names=SECTORS6, periods=years)
    lrs = []
    for d in range(6):
        for e in range(6):
            if d == e:
                continue
            fz = np.zeros((6, 6), bool)
            fz[d, e] = True
            r_ = fit_discrete(N, 0, len(N), names=SECTORS6, periods=years, beta=full.beta, fixed_zero=fz, targets=[d])
            t = lr_test_boundary(full.loglik_by_target[d], r_.loglik_by_target[d])
            lrs.append({"target": SECTORS6[d], "source": SECTORS6[e], "alpha": float(full.alpha[d, e]),
                        "lr": t["lr"], "p_value": t["p_value"]})
    lr_df = pd.DataFrame(lrs)
    lr_df["p_holm"] = inference.holm(lr_df.p_value.to_numpy())
    mat = pd.DataFrame(full.alpha, index=SECTORS6, columns=SECTORS6).reset_index().rename(columns={"index": "target"})
    yearly = bk.groupby(bk.file_date.dt.year).agg(all_filings=("adsh", "size"), first_in_episode=("first_in_episode", "sum")).reset_index()
    return pd.DataFrame(rows), lr_df, mat, full, yearly


def run_earnings_and_moves():
    from ..data.sources import SEMI_TICKERS
    from .daily_studies import panel
    R, N, valid, years, rows = panel()
    er = pd.read_parquet(PROC / "edgar_earnings_releases.parquet")
    et = er.release_utc.dt.tz_convert("America/New_York").dt.tz_localize(None)
    idx = R.index
    lo, hi = int(idx.searchsorted(pd.Timestamp("2009-01-01"))), int(idx.searchsorted(pd.Timestamp("2025-01-01")))
    recs = []
    exog = np.zeros((len(idx), len(SEMI_TICKERS) + 2, 1))
    for j, tk in enumerate(SEMI_TICKERS):
        times = et[er.ticker == tk]
        react = np.zeros(len(idx), bool)
        for ts in times:
            day = ts.normalize()
            pos = idx.searchsorted(day)
            if pos >= len(idx):
                continue
            if idx[pos] != day or ts.hour * 60 + ts.minute >= 16 * 60:
                pos = pos if idx[pos] != day else pos + 1        # after the close or a non-trading day -> next session
            if pos < len(idx):
                react[pos] = True
        window = react | np.concatenate([[False], react[:-1]])   # reaction day and the following session
        ev = N[tk].to_numpy().astype(bool)
        v = valid[tk].to_numpy()
        m = np.zeros(len(idx), bool)
        m[lo:hi] = True
        m &= v
        share_ev = float(window[m & ev].mean()) if (m & ev).any() else float("nan")
        share_all = float(window[m].mean())
        n_ev = int((m & ev).sum())
        k = int((window & m & ev).sum())
        exog[:, j, 0] = react.astype(float)
        f0 = fit_discrete(N[[tk]].to_numpy(), lo, hi, valid=v[:, None])
        f1 = fit_discrete(N[[tk]].to_numpy(), lo, hi, valid=v[:, None], exog=react.astype(float)[:, None])
        recs.append({"stock": tk, "releases": int(react[lo:hi].sum()), "large_move_days": n_ev,
                     "share_moves_in_window": share_ev, "share_days_in_window": share_all,
                     "enrichment": share_ev / share_all if share_all else float("nan"),
                     "binom_p": float(stats.binomtest(k, n_ev, share_all, alternative="greater").pvalue) if n_ev else float("nan"),
                     "alpha_without_news": float(f0.alpha[0, 0]), "alpha_with_news": float(f1.alpha[0, 0]),
                     "gamma_news": float(f1.gamma[0, 0]) if f1.gamma is not None else float("nan"),
                     "ll_gain_news": float(f1.loglik - f0.loglik)})
    return pd.DataFrame(recs)


def run_all():
    ne, s_er, s_8k = run_news_and_earnings()
    m = {}
    for _, r in ne.iterrows():
        key = "earnings" if r.series.startswith("earnings") else "8k"
        m[f"{key}_t_H1_vs_P1"] = r["H1_vs_P1_t"]
        m[f"{key}_t_H1s_vs_P1s"] = r["H1s_vs_P1s_t"]
        m[f"{key}_t_seasonal_vs_yearly_poisson"] = r["P1s_vs_P1_t"]
        m[f"{key}_alpha_yearly_baseline"] = r["H1_alpha"]
        m[f"{key}_alpha_seasonal_baseline"] = r["H1s_alpha"]
    verdict = (f"Earnings releases: in-sample, a week-of-quarter calendar baseline removes the apparent self-excitation "
               f"(alpha {m['earnings_alpha_yearly_baseline']:.2f} -> {m['earnings_alpha_seasonal_baseline']:.2f}); out of sample the "
               f"self-exciting model still forecasts far better than a yearly-baseline Poisson model (t = {m['earnings_t_H1_vs_P1']:.1f}) "
               f"because a fixed calendar week does not predict when this mixed-fiscal-year universe reports "
               f"(calendar Poisson vs yearly Poisson t = {m['earnings_t_seasonal_vs_yearly_poisson']:.1f}): predictive clustering, "
               f"not contagion. 8-K filings cluster beyond the calendar (alpha {m['8k_alpha_yearly_baseline']:.2f} -> "
               f"{m['8k_alpha_seasonal_baseline']:.2f}; excitation over calendar Poisson t = {m['8k_t_H1s_vs_P1s']:.1f}).")
    export.write_experiment("HMD-X4-NEWS", "News and earnings-release arrivals: calendar or contagion?", "X4", "out_of_sample", True,
                            ["edgar_earnings_releases", "edgar_8k_filings"],
                            {"train": "2009-2018", "test": "2019-2026-11", "baseline_preregistered": "calendar year",
                             "baseline_exploratory": "week of the calendar quarter (not pre-registered)", "blocks": "quarters"},
                            m, verdict, tables={"comparison": ne}, period="2009-2026")
    bk_cmp, lr_df, mat, full, yearly = run_bankruptcy()
    sig = lr_df[lr_df.p_holm < 0.05]
    mb = {"t_H1_vs_P1_all": float(bk_cmp.iloc[0]["H1_vs_P1_t"]), "t_H1_vs_P1_first": float(bk_cmp.iloc[1]["H1_vs_P1_t"]),
          "alpha_all": float(bk_cmp.iloc[0]["H1_alpha"]), "alpha_first": float(bk_cmp.iloc[1]["H1_alpha"]),
          "n_cross_sector_links_holm": len(sig), "sector_spectral_radius": full.spectral_radius}
    verdict = (f"Bankruptcy filings, out of sample 2015-2026: self-excitation adds t = {mb['t_H1_vs_P1_all']:.2f} over a yearly-baseline "
               f"Poisson model when follow-up filings are included (alpha {mb['alpha_all']:.2f}) and t = {mb['t_H1_vs_P1_first']:.2f} "
               f"for first filings only (alpha {mb['alpha_first']:.2f}); {len(sig)}/30 cross-sector links significant (Holm).")
    export.write_experiment("HMD-X4-CREDIT", "Credit events: bankruptcy filings, contagion or the cycle?", "X4", "out_of_sample", True,
                            ["edgar_bankruptcy_8k"],
                            {"train": "2004-08-23 to 2014", "test": "2015 to 2026-11-27", "baseline": "calendar year",
                             "robustness": "first Item 1.03 filing per issuer within 365 days (disclosed deviation)",
                             "network": "6 SIC sectors, first filings, full window, yearly baselines"},
                            mb, verdict, tables={"comparison": bk_cmp, "sector_lr_tests": lr_df, "sector_matrix": mat,
                                                 "filings_by_year": yearly},
                            period="2004-2026")
    em = run_earnings_and_moves()
    me = {"median_enrichment": float(em.enrichment.median()), "n_enrichment_p_below_0p01": int((em.binom_p < 0.01).sum()),
          "median_alpha_without_news": float(em.alpha_without_news.median()),
          "median_alpha_with_news": float(em.alpha_with_news.median())}
    verdict = (f"Large-move days fall in the two sessions after an earnings release {me['median_enrichment']:.1f}x more often than chance "
               f"(median stock); controlling for releases moves the self-excitation estimate from {me['median_alpha_without_news']:.2f} "
               f"to {me['median_alpha_with_news']:.2f}.")
    export.write_experiment("HMD-X4-EARNINGS-MOVES", "Earnings releases as exogenous news for large moves", "X4", "historical", False,
                            ["edgar_earnings_releases", "crsp_daily_returns"],
                            {"window": "2009-2024", "reaction_day": "release day if before 16:00 ET, else next session",
                             "statistic": "share of large-move days in [reaction day, +1 session] vs share of all days"},
                            me, verdict, tables={"by_stock": em}, period="2009-2024")
    return ne, bk_cmp, em
