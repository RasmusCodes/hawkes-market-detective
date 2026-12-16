"""Multi-day intraday studies: pre-registration addendum 1 (docs/PREREGISTRATION_ADDENDUM_1.md).

Seven Nasdaq TotalView-ITCH sample days: six new ones and 2019-12-30. Every decision rule is judged on the six new
days; 2019-12-30 is re-run with the same code and reported alongside. Each experiment fans its per-(day, symbol)
work out to worker processes, and every worker calls the same single-day functions as the original study
(itch_studies.py), so a day is analysed exactly as 2019-12-30 was.

    python scripts/run_research.py m-validate    # must pass before the fast placebo is used (addendum s.5)
    python scripts/run_research.py itch-days     # extraction and build_data itch-days first
"""
from __future__ import annotations

import json
import os
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache

import numpy as np
import pandas as pd
from scipy import stats

from .. import diagnostics as Dg
from .. import export, inference
from .. import univariate as U
from ..causality import asymmetry_test, placebo_shift_test, placebo_shift_test_fast
from ..pooled import fit_common_exponential
from . import itch_studies as S

PROC = S.PROC
DAY = S.DAY
DAYS_NEW = ["20190130", "20190327", "20190730", "20190830", "20191030", "20200130"]
DAY_ORIG = "20191230"
DAYS = sorted(DAYS_NEW + [DAY_ORIG])
MIN_EVENTS = 100
N_SHIFTS = 1000
N_SHIFTS_FALLBACK = 200
PLACEBO_SEED = 20261213
ORIGINAL_SEED = 20261128
LINKS = [(a, b) for pair in S.KEY_PAIRS for (a, b) in (pair, pair[::-1])]     # (target, source), fixed order
VALIDATION = PROC / "itch_days" / "placebo_validation.json"
PERIOD = "2019-01-30 to 2020-01-30 (7 Nasdaq ITCH sample days; rules judged on the 6 new days)"
ADDENDUM = "docs/PREREGISTRATION_ADDENDUM_1.md"


def iso(day: str) -> str:
    return f"{day[:4]}-{day[4:6]}-{day[6:]}"


@lru_cache(maxsize=32)
def frame(day: str, venue: str = "nasdaq", kind: str = "trades") -> pd.DataFrame:
    return pd.read_parquet(PROC / "itch_days" / f"{day}_{venue}_{'trades' if kind == 'trades' else 'mid'}.parquet")


@lru_cache(maxsize=32)
def times(day: str, venue: str = "nasdaq", kind: str = "trades") -> dict:
    return {s: np.sort(g.t.to_numpy()) for s, g in frame(day, venue, kind).groupby("symbol")}


def datasets(days, venue="nasdaq", kind="trades") -> list[str]:
    return [f"itch_{d}_{venue}_{'trades' if kind == 'trades' else 'mid'}" for d in days]


def jobs() -> int:
    return int(os.environ.get("HMD_JOBS", max(1, (os.cpu_count() or 2) - 2)))


def pmap(fn, tasks: list[tuple]) -> list:
    """Run fn(*task) for every task in worker processes; results in task order."""
    if jobs() == 1 or len(tasks) <= 1:
        return [fn(*t) for t in tasks]
    for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ[var] = "1"                     # read by each fresh worker process: one BLAS thread per worker
    with ProcessPoolExecutor(max_workers=min(jobs(), len(tasks))) as ex:
        futs = [ex.submit(fn, *t) for t in tasks]
        return [f.result() for f in futs]


def _is_new(day: str) -> bool:
    return day in DAYS_NEW


def _holm_by_day(df: pd.DataFrame, col: str) -> pd.Series:
    out = pd.Series(np.nan, index=df.index)
    for _, g in df.groupby("day"):
        out.loc[g.index] = inference.holm(g[col].to_numpy())
    return out


def _onesided(t):
    return float(stats.norm.sf(t)) if np.isfinite(t) else float("nan")


# ----------------------------------------------------------------------------------------------------------- M1
def _m1_task(day, symbol, kind):
    t = times(day, "nasdaq", kind).get(symbol, np.empty(0))
    if (t < S.SPLIT).sum() < MIN_EVENTS:
        return {"day": day, "symbol": symbol, "dropped": True}
    row = S.q1_series(t, with_powerlaw=(kind == "trades" and symbol in S.POWER_LAW_NAMES))
    row.update({"day": day, "symbol": symbol, "dropped": False})
    return row


def run_m1(kind="trades"):
    rows = pmap(_m1_task, [(d, s, kind) for d in DAYS for s in S.SYMBOLS])
    df = pd.DataFrame(rows)
    dropped = df[df.dropped][["day", "symbol"]]
    df = df[~df.dropped].drop(columns=["dropped"]).reset_index(drop=True)
    df["H1_vs_P1_p_holm"] = _holm_by_day(df, "H1_vs_P1_p")
    df["H0_vs_P0_p_holm"] = _holm_by_day(df, "H0_vs_P0_p")
    df["supported"] = df.H1_vs_P1_p_holm < 0.05
    by_day = df.groupby("day").agg(n_series=("symbol", "size"), n_supported=("supported", "sum"),
                                   median_gain_per_event=("H1_vs_P1_gain_per_event", "median"),
                                   median_branching_H1=("H1_branching", "median"),
                                   median_mean_lag_ms=("H1_mean_lag_s", lambda x: 1000 * float(np.median(x))),
                                   n_HM_beats_H1=("HM_vs_H1_gain_per_event", lambda x: int((x > 0).sum())))
    by_day["share_supported"] = by_day.n_supported / by_day.n_series
    by_day.insert(0, "new_day", [_is_new(d) for d in by_day.index])
    new = by_day.loc[DAYS_NEW]
    met = int((new.share_supported >= 0.8).sum())
    supported = met == len(DAYS_NEW)
    dn = df[df.day.isin(DAYS_NEW)]
    o = by_day.loc[DAY_ORIG]
    metrics = {"n_new_days": len(DAYS_NEW), "n_new_days_rule_met": met, "supported": bool(supported),
               "min_share_supported_new_days": float(new.share_supported.min()),
               "n_symbol_days_new": int(len(dn)), "n_symbol_days_supported_new": int(dn.supported.sum()),
               "n_symbol_days_positive_gain_new": int((dn.H1_vs_P1_gain_per_event > 0).sum()),
               "median_branching_H1_new": float(dn.H1_branching.median()),
               "median_mean_lag_ms_H1_new": float(1000 * dn.H1_mean_lag_s.median()),
               "n_HM_beats_H1_new": int((dn.HM_vs_H1_gain_per_event > 0).sum()),
               "orig_day_n_supported": int(o.n_supported), "orig_day_n_series": int(o.n_series),
               "n_dropped_symbol_days": int(len(dropped))}
    noun = "trade" if kind == "trades" else "mid-price"
    verdict = (f"Hawkes beats the same-baseline Poisson model out of sample (Holm 5%) for at least 80% of {noun} series "
               f"on {met}/{len(DAYS_NEW)} new days ({int(dn.supported.sum())}/{len(dn)} symbol-days; lowest daily share "
               f"{new.share_supported.min():.0%}): {'supported' if supported else 'not supported'} under addendum rule M1.")
    table = df.drop(columns=["HM_weights"])
    table.insert(0, "day", table.pop("day"))
    table.insert(1, "symbol", table.pop("symbol"))
    export.write_experiment(
        f"HMD-M1-ITCH-{'TRADES' if kind == 'trades' else 'MID'}",
        f"Hawkes vs Poisson on seven trading days: ITCH {'trade arrivals' if kind == 'trades' else 'mid-price changes'}",
        "M1", "out_of_sample", True, datasets(DAYS, "nasdaq", kind),
        {"addendum": ADDENDUM, "days": [iso(d) for d in DAYS], "new_days": [iso(d) for d in DAYS_NEW],
         "train": "09:30-13:00", "test": "13:00-16:00", "blocks": "5 minutes (36)", "baseline_bins": "30 minutes",
         "oos_protocol": "excitation frozen at training estimates; every model's baseline re-estimated on the test window",
         "rule": "on each new day >= 80% of series Holm-significant (H1 vs P1, one-sided 5%)",
         "power_law_names": list(S.POWER_LAW_NAMES), "min_training_events": MIN_EVENTS},
        metrics, verdict, tables={"by_day_symbol": table, "by_day": by_day.reset_index(), "dropped": dropped},
        period=PERIOD)
    return df, by_day


# ----------------------------------------------------------------------------------------------------------- M2
def _m2_across_task(symbol):
    base = S.base_pw()
    td = {d: times(d)[symbol] for d in DAYS}
    rows = []
    for d in DAYS:
        f = U.fit_hawkes(td[d], DAY, baseline=base)
        rows.append({"day": d, "symbol": symbol, "n": f.n_events, "branching": f.branching_ratio,
                     "se_branching": f.se["theta"][0], "beta": f.kernel.beta, "mean_lag_ms": 1000.0 / f.kernel.beta,
                     "loglik": f.loglik})
    ll = {r["day"]: r["loglik"] for r in rows}
    pn = fit_common_exponential([td[d] for d in DAYS_NEW], DAY, base)
    pa = fit_common_exponential([td[d] for d in DAYS], DAY, base)
    lr_new = 2 * (sum(ll[d] for d in DAYS_NEW) - pn["loglik"])
    lr_all = 2 * (sum(ll.values()) - pa["loglik"])
    df_new, df_all = 2 * (len(DAYS_NEW) - 1), 2 * (len(DAYS) - 1)
    br = np.array([r["branching"] for r in rows if r["day"] in DAYS_NEW])
    summary = {"symbol": symbol, "common_branching_new": pn["alpha"], "common_mean_lag_ms_new": 1000.0 / pn["beta"],
               "lr_new": lr_new, "df_new": df_new, "p_new": float(stats.chi2.sf(max(lr_new, 0.0), df_new)),
               "lr_all7": lr_all, "df_all7": df_all, "p_all7": float(stats.chi2.sf(max(lr_all, 0.0), df_all)),
               "branching_min_new": float(br.min()), "branching_max_new": float(br.max()),
               "branching_cv_new": float(br.std(ddof=1) / br.mean()),
               "n_new_days_branching_above_0p1": int((br > 0.1).sum()),
               "pooled_converged": bool(pn["converged"] and pa["converged"])}
    return summary, rows


def _m2_within_task(day, symbol):
    row, windows = S.q2_symbol(times(day)[symbol], symbol)
    row["day"] = day
    for w in windows:
        w["day"] = day
    return row, windows


def run_m2():
    across = pmap(_m2_across_task, [(s,) for s in S.SYMBOLS])
    summ = pd.DataFrame([a[0] for a in across])
    per_day = pd.DataFrame([r for a in across for r in a[1]])
    within = pmap(_m2_within_task, [(d, s) for d in DAYS for s in S.SYMBOLS])
    wsum = pd.DataFrame([w[0] for w in within])
    wwin = pd.DataFrame([x for w in within for x in w[1]])
    n = len(summ)
    rej = int((summ.p_new < 0.01).sum())
    all_pos = int((summ.n_new_days_branching_above_0p1 == len(DAYS_NEW)).sum())
    part2 = all_pos >= 0.8 * n
    wby = wsum.groupby("day").agg(n_rejected_1pct=("p_value", lambda p: int((p < 0.01).sum())),
                                  n_min_branching_above_0p1=("branching_min", lambda b: int((b > 0.1).sum())),
                                  median_branching_cv=("branching_cv", "median"))
    wby.insert(0, "new_day", [_is_new(d) for d in wby.index])
    metrics = {"n_symbols": n, "n_equality_rejected_1pct_new": rej,
               "n_equality_rejected_1pct_all7": int((summ.p_all7 < 0.01).sum()),
               "n_symbols_branching_above_0p1_every_new_day": all_pos, "part2_supported": bool(part2),
               "median_branching_cv_new": float(summ.branching_cv_new.median()),
               "median_common_branching_new": float(summ.common_branching_new.median()),
               "median_daily_branching_new": float(per_day[per_day.day.isin(DAYS_NEW)].branching.median()),
               "within_day_min_n_rejected_new": int(wby.loc[DAYS_NEW].n_rejected_1pct.min()),
               "within_day_min_n_branching_above_0p1_new": int(wby.loc[DAYS_NEW].n_min_branching_above_0p1.min())}
    verdict = (f"Equal excitation across the six new days is rejected at 1% for {rej}/{n} symbols (expected), and the "
               f"branching ratio is above 0.1 on every new day for {all_pos}/{n} "
               f"({'meets' if part2 else 'misses'} the 80% bar); median across-day coefficient of variation "
               f"{metrics['median_branching_cv_new']:.2f}.")
    export.write_experiment(
        "HMD-M2-ITCH-DAYS", "Stability of excitation across seven trading days", "M2", "historical", False,
        datasets(DAYS),
        {"addendum": ADDENDUM, "model": "H1 (exponential, 30-minute baseline) on each full session",
         "test": "LR of common (alpha, beta) across days, day-specific baselines; chi2(10) on the six new days, "
                 "chi2(12) with 2019-12-30", "within_day": "Q2 test (13 half-hour windows, chi2(24)) on every day"},
        metrics, verdict, tables={"by_symbol": summ, "by_day_symbol": per_day, "within_by_day": wby.reset_index(),
                                  "within_by_day_symbol": wsum, "within_windows": wwin},
        period=PERIOD)
    return summ, per_day, wsum


# ----------------------------------------------------------------------------------------------------------- M3
def _day_symbol(fn, day, symbol, *args):
    t = times(day)[symbol]
    row = fn(t, symbol, *args)
    row["day"] = day
    return row


def run_m3():
    df = pd.DataFrame(pmap(_day_symbol, [(S.q3_symbol, d, s) for d in DAYS for s in S.SYMBOLS]))
    df.insert(0, "day", df.pop("day"))
    dn = df[df.day.isin(DAYS_NEW)]
    share = float((dn.spearman_hawkes > dn.spearman_ewma).mean())
    by_day = df.groupby("day").agg(median_spearman_hawkes=("spearman_hawkes", "median"),
                                   median_spearman_ewma=("spearman_ewma", "median"),
                                   median_spearman_multiscale=("spearman_multiscale", "median"),
                                   median_auc_hawkes=("auc_hawkes", "median"), median_auc_ewma=("auc_ewma", "median"))
    metrics = {"share_symbol_days_hawkes_beats_ewma_new": share, "hawkes_beats_ewma": bool(share >= 0.8),
               "median_spearman_hawkes_new": float(dn.spearman_hawkes.median()),
               "median_spearman_ewma_new": float(dn.spearman_ewma.median()),
               "median_spearman_multiscale_new": float(dn.spearman_multiscale.median()),
               "share_multiscale_beats_ewma_new": float((dn.spearman_multiscale > dn.spearman_ewma).mean()),
               "median_auc_hawkes_new": float(dn.auc_hawkes.median()), "median_auc_ewma_new": float(dn.auc_ewma.median())}
    verdict = (f"Next-minute trade counts: the single-exponential Hawkes forecast ranks better than the EWMA of recent "
               f"counts on {share:.0%} of new symbol-days (rule: 80%), median rank correlation "
               f"{metrics['median_spearman_hawkes_new']:.2f} vs {metrics['median_spearman_ewma_new']:.2f}.")
    export.write_experiment(
        "HMD-M3-ITCH-DAYS", "Predicting the next minute's trading activity on seven days", "M3", "out_of_sample", True,
        datasets(DAYS), {"addendum": ADDENDUM, "model": "H0 fitted 09:30-13:00 on each day, frozen", "grid": "10 s",
                         "horizon": "60 s", "comparator": "EWMA of past counts, half-life 60 s"},
        metrics, verdict, tables={"by_day_symbol": df, "by_day": by_day.reset_index()}, period=PERIOD)
    return df


# ----------------------------------------------------------------------------------------------------------- M4
def _network_task(day):
    per = [times(day)[s] for s in S.NETWORK]
    full, lr_df = S.network_fit_and_lr(per)
    asym = {}
    for tgt, src in LINKS:
        i, j = S.NETWORK.index(tgt), S.NETWORK.index(src)
        w = asymmetry_test(full, i, j)
        asym[(tgt, src)] = w
    return {"day": day, "G": full.model.branching_matrix, "spectral_radius": full.model.spectral_radius,
            "mean_lag_ms": [1000.0 / b.beta for b in full.model.bases], "lr": lr_df, "asym": asym}


def _placebo_task(day, tgt, src, shifts, method):
    per = times(day)
    kw = dict(baselines=S.base_pw(), decay="per_target", n_grid=12)
    pair = [per[tgt], per[src]]
    if method == "fast":
        r = placebo_shift_test_fast(pair, DAY, 0, 1, shifts=shifts, **kw)
    else:
        r = placebo_shift_test(pair, DAY, 0, 1, shifts=shifts, **kw)
    return {"day": day, "target": tgt, "source": src, "observed": r["observed"], "null_mean": r["null_mean"],
            "null_q95": r["null_q95"], "null_max": float(np.max(r["null"])), "placebo_p": r["p_value"],
            "n_shifts": len(r["null"]), "method": r["method"]}


def placebo_plan() -> tuple[str, int]:
    """Fast method with 1,000 shifts if the pre-registered validation passed, else the original with 200."""
    if not VALIDATION.exists():
        raise SystemExit("run `python scripts/run_research.py m-validate` first (addendum section 5)")
    v = json.loads(VALIDATION.read_text(encoding="utf-8"))
    return ("fast", N_SHIFTS) if v["adopt_fast_method"] else ("slow", N_SHIFTS_FALLBACK)


def day_shifts(day: str, n: int) -> np.ndarray:
    """Shift offsets for one day: default_rng([20261213, YYYYMMDD]), one row of n draws per link in LINKS order."""
    lo, hi = 0.05 * DAY, 0.95 * DAY
    return np.random.default_rng([PLACEBO_SEED, int(day)]).uniform(lo, hi, size=(len(LINKS), n))


def run_m4():
    method, n = placebo_plan()
    nets = {r["day"]: r for r in pmap(_network_task, [(d,) for d in DAYS])}
    tasks = []
    for d in DAYS:
        sh = day_shifts(d, n)
        tasks += [(d, tgt, src, sh[k], method) for k, (tgt, src) in enumerate(LINKS)]
    plac = pd.DataFrame(pmap(_placebo_task, tasks))
    rows = []
    for _, r in plac.iterrows():
        net = nets[r.day]
        w = net["asym"][(r.target, r.source)]
        lr = net["lr"]
        etf_stock = (r.target in S.ETFS) != (r.source in S.ETFS)
        if etf_stock:
            m = lr[(lr.target_name == r.target) & (lr.source_name == r.source)]
            p_holm = float(m.p_holm.iloc[0])
        else:
            p_holm = float("nan")
        sig = (p_holm < 0.05) if etf_stock else True
        beats = r.observed > r.null_q95
        favour = (w["z"] > 0) and (w["p_value"] < 0.05)
        rows.append({"day": r.day, "new_day": _is_new(r.day), "link": f"{r.source}->{r.target}", "target": r.target,
                     "source": r.source, "alpha_16node": w["alpha_de"], "alpha_reverse_16node": w["alpha_ed"],
                     "asym_z": w["z"], "asym_p": w["p_value"], "lr_p_holm": p_holm, "placebo_observed": r.observed,
                     "placebo_null_q95": r.null_q95, "placebo_null_max": r.null_max, "placebo_p": r.placebo_p,
                     "n_shifts": int(r.n_shifts), "placebo_method": r.method, "significant": bool(sig),
                     "beats_placebo": bool(beats), "asymmetric_in_favour": bool(favour),
                     "directional": bool(sig and beats and favour)})
    links = pd.DataFrame(rows)
    across = (links[links.new_day].groupby("link").agg(n_new_days_directional=("directional", "sum"),
                                                       n_new_days_beats_placebo=("beats_placebo", "sum"),
                                                       median_asym_z=("asym_z", "median"),
                                                       median_alpha=("alpha_16node", "median"))
              .reindex([f"{s}->{t}" for t, s in LINKS]))
    across["directional_across_days"] = across.n_new_days_directional >= 5
    orig = links[links.day == DAY_ORIG].set_index("link")
    across["directional_2019_12_30"] = orig.directional.reindex(across.index).to_numpy()
    lr_all = pd.concat([net["lr"].assign(day=d) for d, net in nets.items()], ignore_index=True)
    lr_sum = lr_all.groupby("day").agg(n_tested=("p_holm", "size"), n_significant=("p_holm", lambda p: int((p < 0.05).sum())))
    mats = pd.concat([pd.DataFrame(nets[d]["G"], index=S.NETWORK, columns=S.NETWORK).reset_index()
                      .rename(columns={"index": "target"}).assign(day=d) for d in DAYS], ignore_index=True)
    dirs = across.index[across.directional_across_days].tolist()
    metrics = {"placebo_method": method, "n_shifts": n,
               "n_links_directional_across_days": len(dirs), "links_directional_across_days": dirs,
               "n_links_directional_on_2019_12_30_1000_shifts": int(orig.directional.sum()),
               "min_lr_significant_share_new": float((lr_sum.loc[DAYS_NEW].n_significant / lr_sum.loc[DAYS_NEW].n_tested).min()),
               "n_link_days_beating_placebo_new": int(links[links.new_day].beats_placebo.sum()),
               "n_link_days_new": int(links.new_day.sum()),
               "median_spectral_radius_new": float(np.median([nets[d]["spectral_radius"] for d in DAYS_NEW]))}
    verdict = (f"{len(dirs)}/{len(LINKS)} directed links meet the directional rule on at least 5 of the 6 new days"
               + (f" ({', '.join(dirs)})" if dirs else "")
               + f"; placebo with {n} shifts ({method} method). On 2019-12-30 itself {int(orig.directional.sum())} of the "
               f"{len(LINKS)} links meet the per-day rule with {n} shifts.")
    export.write_experiment(
        "HMD-M4-ITCH-DAYS", "Intraday contagion network on seven trading days: which links are directional?", "M4",
        "historical", False, datasets(DAYS),
        {"addendum": ADDENDUM, "nodes": S.NETWORK, "model": "16-dim exponential Hawkes, per-target decay, 30-minute baselines",
         "per_day_rule": "Holm-significant LR (ETF-stock links) + observed above placebo q95 + asymmetry Wald p < 0.05 in favour",
         "across_days_rule": "per-day rule met on >= 5 of the 6 new days", "placebo_method": method,
         "placebo_shifts": n, "placebo_seed": f"default_rng([{PLACEBO_SEED}, YYYYMMDD])"},
        metrics, verdict, tables={"links_by_day": links, "links_across_days": across.reset_index(),
                                  "lr_tests_by_day": lr_all, "lr_summary_by_day": lr_sum.reset_index(),
                                  "branching_matrices": mats},
        period=PERIOD)
    return links, across


# ----------------------------------------------------------------------------------------------------------- M5
def _bx_task(day, symbol):
    tb = times(day, "bx").get(symbol, np.empty(0))
    if tb.size < MIN_EVENTS:
        return None
    row, d = S.transfer_symbol(times(day)[symbol], tb, symbol)
    row["day"] = day
    return row, d


def _pooled_blocks(results, days):
    """Sum the per-block H1 - P1 differences over symbols within a day; concatenate days in time order."""
    out = []
    for day in days:
        ds = [d for (r, d) in results if r["day"] == day]
        if ds:
            out.append(np.sum(ds, axis=0))
    return np.concatenate(out) if out else np.empty(0)


def run_m5():
    res = [r for r in pmap(_bx_task, [(d, s) for d in DAYS for s in S.SYMBOLS]) if r is not None]
    df = pd.DataFrame([r for r, _ in res]).rename(columns={"n_bx": "n_bx_trades"})
    df.insert(0, "day", df.pop("day"))
    dn = df[df.day.isin(DAYS_NEW)]
    share = float((dn.gain_per_event_H1_vs_P1 > 0).mean())
    pooled = Dg.newey_west_tstat(_pooled_blocks(res, DAYS_NEW))
    supported = share >= 0.8 and pooled["t"] > 2
    by_day = df.groupby("day").agg(n_symbols=("symbol", "size"),
                                   n_positive=("gain_per_event_H1_vs_P1", lambda x: int((x > 0).sum())),
                                   median_gain_per_event=("gain_per_event_H1_vs_P1", "median"),
                                   median_bx_branching=("bx_branching", "median"))
    by_day["pooled_nw_t"] = [Dg.newey_west_tstat(_pooled_blocks(res, [d]))["t"] for d in by_day.index]
    metrics = {"n_symbol_days_new": int(len(dn)), "share_positive_gain_new": share, "pooled_nw_t_new": pooled["t"],
               "supported": bool(supported), "median_bx_branching_new": float(dn.bx_branching.median())}
    verdict = (f"Excitation from each day's Nasdaq morning improves the fit on BX for {share:.0%} of new symbol-days, "
               f"pooled t = {pooled['t']:.1f}: {'supported' if supported else 'not supported'} under addendum rule M5.")
    export.write_experiment(
        "HMD-M5-ITCH-BX-DAYS", "Does trade clustering survive on another venue, day after day?", "M5", "out_of_sample",
        True, datasets(DAYS) + datasets(DAYS, "bx"),
        {"addendum": ADDENDUM, "train": "Nasdaq 09:30-13:00 of the same day", "test": "BX 09:30-16:00",
         "oos_protocol": "excitation frozen, baselines re-estimated on BX", "blocks": "5 minutes (78 per day)",
         "min_events": MIN_EVENTS},
        metrics, verdict, tables={"by_day_symbol": df, "by_day": by_day.reset_index()}, period=PERIOD)
    return df


# ----------------------------------------------------------------------------------------------------------- M7
def _transfer_task(train_day, eval_day, symbol):
    row, d = S.transfer_symbol(times(train_day)[symbol], times(eval_day)[symbol], symbol)
    row = {"train_day": train_day, "day": eval_day, "symbol": symbol, "n_eval": row["n_bx"],
           "gain_per_event_H1_vs_P1": row["gain_per_event_H1_vs_P1"], "t_H1_vs_P1": row["t_H1_vs_P1"],
           "gain_per_event_H0_vs_P0": row["gain_per_event_H0_vs_P0"], "train_branching": row["nq_branching"],
           "eval_own_branching": row["bx_branching"]}
    return row, d


def run_m7():
    pairs = list(zip(DAYS[:-1], DAYS[1:]))
    res = pmap(_transfer_task, [(a, b, s) for a, b in pairs for s in S.SYMBOLS])
    df = pd.DataFrame([r for r, _ in res])
    df.insert(2, "eval_day_new", df.day.isin(DAYS_NEW))
    dn = df[df.eval_day_new]
    share = float((dn.gain_per_event_H1_vs_P1 > 0).mean())
    eval_new = [b for _, b in pairs if b in DAYS_NEW]
    pooled = Dg.newey_west_tstat(_pooled_blocks(res, eval_new))
    supported = share >= 0.8 and pooled["t"] > 2
    by_pair = df.groupby(["train_day", "day"]).agg(
        n_positive=("gain_per_event_H1_vs_P1", lambda x: int((x > 0).sum())), n=("symbol", "size"),
        median_gain_per_event=("gain_per_event_H1_vs_P1", "median"),
        median_train_branching=("train_branching", "median"), median_eval_branching=("eval_own_branching", "median"))
    metrics = {"n_transfers_judged": len(eval_new), "n_symbol_transfers": int(len(dn)),
               "share_positive_gain": share, "pooled_nw_t": pooled["t"], "supported": bool(supported)}
    verdict = (f"Excitation estimated on the previous sample day's morning (weeks to months earlier) improves the fit "
               f"of the next sample day for {share:.0%} of symbol-transfers, pooled t = {pooled['t']:.1f}: "
               f"{'supported' if supported else 'not supported'} under addendum rule M7.")
    export.write_experiment(
        "HMD-M7-ITCH-TRANSFER", "Out-of-time transfer: does one day's excitation help on the next sample day?", "M7",
        "out_of_sample", True, datasets(DAYS),
        {"addendum": ADDENDUM, "pairs": [f"{iso(a)} -> {iso(b)}" for a, b in pairs],
         "train": "previous sample day 09:30-13:00", "test": "next sample day 09:30-16:00",
         "oos_protocol": "excitation frozen, baselines re-estimated on the evaluation day",
         "judged": "the five transfers into new days"},
        metrics, verdict, tables={"by_transfer_symbol": df, "by_transfer": by_pair.reset_index()}, period=PERIOD)
    return df


# ----------------------------------------------------------------------------------------------------------- X1-X3
def _misspec_task(day, symbol):
    rows = S.misspec_symbol(times(day)[symbol], symbol)
    for r in rows:
        r["day"] = day
    return rows


def run_x1():
    df = pd.DataFrame([r for rows in pmap(_misspec_task, [(d, s) for d in DAYS for s in S.SYMBOLS]) for r in rows])
    df.insert(0, "day", df.pop("day"))
    out = {}
    for w in ("full_day", "train"):
        d = df[(df.window == w) & df.day.isin(DAYS_NEW)]
        k = int((d["diff"] > 0).sum())
        out[f"{w}_n_const_higher_new"] = k
        out[f"{w}_n_new"] = int(len(d))
        out[f"{w}_sign_test_p_new"] = float(stats.binomtest(k, len(d), 0.5, alternative="greater").pvalue)
        out[f"{w}_median_diff_new"] = float(d["diff"].median())
    verdict = (f"A constant baseline gives a higher branching ratio than the 30-minute baseline on "
               f"{out['full_day_n_const_higher_new']}/{out['full_day_n_new']} new symbol-days (full day; sign-test "
               f"p = {out['full_day_sign_test_p_new']:.2g}).")
    export.write_experiment("HMD-X1-BASELINE-DAYS", "Baseline misspecification and the branching ratio, seven days",
                            "X1", "historical", False, datasets(DAYS),
                            {"addendum": ADDENDUM, "models": "H0 (constant) vs H1 (30-minute bins)"}, out, verdict,
                            tables={"by_day_symbol": df}, period=PERIOD)
    return df


def _direction_task(day, symbol):
    g = frame(day, "nasdaq", "mid")
    row = S.direction_symbol(g[g.symbol == symbol].sort_values("t"), symbol)
    row["day"] = day
    return row


def run_x2():
    df = pd.DataFrame(pmap(_direction_task, [(d, s) for d in DAYS for s in S.SYMBOLS]))
    df.insert(0, "day", df.pop("day"))
    dn = df[df.day.isin(DAYS_NEW)].dropna(subset=["net_per_trade_usd"])
    tt = stats.ttest_1samp(dn.net_per_trade_usd, 0.0, alternative="greater")
    edge = bool(dn.net_per_trade_usd.mean() > 0 and tt.pvalue < 0.05)
    metrics = {"median_hit_rate_model_new": float(dn.hit_rate_model.median()),
               "median_hit_rate_reverse_last_new": float(dn.hit_rate_reverse_last.median()),
               "share_model_beats_reverse_new": float((dn.hit_rate_model > dn.hit_rate_reverse_last).mean()),
               "mean_net_per_trade_usd_new": float(dn.net_per_trade_usd.mean()),
               "median_net_per_trade_usd_new": float(dn.net_per_trade_usd.median()),
               "median_gross_per_trade_usd_new": float(dn.gross_per_trade_usd.median()),
               "t_net_new": float(tt.statistic), "p_net_new": float(tt.pvalue), "n_symbol_days_new": int(len(dn)),
               "edge_claimed": edge}
    verdict = (f"On the new days the up/down Hawkes model calls the next mid-price move correctly "
               f"{metrics['median_hit_rate_model_new']:.0%} of the time (median; 'reverse the last move' "
               f"{metrics['median_hit_rate_reverse_last_new']:.0%}); the taker rule nets "
               f"{metrics['mean_net_per_trade_usd_new'] * 100:.2f} cents per share per trade on average (t = "
               f"{metrics['t_net_new']:.1f}): {'an edge under the rule' if edge else 'no edge'}.")
    export.write_experiment(
        "HMD-X2-DIRECTION-DAYS", "Direction of the next mid-price move on seven days (up/down Hawkes)", "X2",
        "backtest", True, datasets(DAYS, "nasdaq", "mid"),
        {"addendum": ADDENDUM, "model": "2-type exponential Hawkes, per-target decay, fitted 09:30-13:00 each day",
         "entry_threshold": 0.6, "costs": "quoted half-spread at entry and exit + $0.003/share each side",
         "edge_rule": "one-sided t-test on symbol-day mean net P&L per trade, p < 0.05"},
        metrics, verdict, tables={"by_day_symbol": df}, costs="half-spread each way + $0.003/share per side",
        period=PERIOD)
    return df


def run_x3():
    df = pd.DataFrame(pmap(_day_symbol, [(S.alerts_symbol, d, s) for d in DAYS for s in S.SYMBOLS]))
    df.insert(0, "day", df.pop("day"))
    dn = df[df.day.isin(DAYS_NEW)]
    share = float((dn.lift > 1).mean())
    metrics = {"share_lift_above_1_new": share, "informative": bool(share >= 0.8),
               "median_lift_new": float(dn.lift.median()), "median_alert_share_new": float(dn.alert_share.median())}
    verdict = (f"When the frozen Hawkes intensity is 3x its training mean, the next 5 minutes are busier than other "
               f"moments on {share:.0%} of new symbol-days (median lift {metrics['median_lift_new']:.2f}; rule 80%).")
    export.write_experiment("HMD-X3-ALERTS-DAYS", "Event-intensity alert system on seven days", "X3", "out_of_sample",
                            True, datasets(DAYS),
                            {"addendum": ADDENDUM, "rule": "lambda(t) / training mean >= 3 (H0 frozen from each morning)",
                             "grid": "1 s", "outcome": "trade rate over the next 300 s"},
                            metrics, verdict, tables={"by_day_symbol": df}, period=PERIOD)
    return df


# ----------------------------------------------------------------------------------------------------------- M6
def _validation_task(k, tgt, src, shifts):
    per = S.load_times("nasdaq", "trades")             # the published 2019-12-30 event file
    pair = [per[tgt], per[src]]
    kw = dict(baselines=S.base_pw(), decay="per_target", n_grid=12)
    slow = placebo_shift_test(pair, DAY, 0, 1, shifts=shifts, **kw)
    fast = placebo_shift_test_fast(pair, DAY, 0, 1, shifts=shifts, **kw)
    return {"k": k, "target": tgt, "source": src, "slow": slow, "fast": fast}


def validate_fast_placebo():
    """Addendum section 5: original vs fast placebo at the 20 offsets of the published 2019-12-30 run."""
    lo, hi = 0.05 * DAY, 0.95 * DAY
    allo = np.random.default_rng(ORIGINAL_SEED).uniform(lo, hi, size=20 * len(LINKS))
    res = pmap(_validation_task, [(k, t, s, allo[20 * k: 20 * (k + 1)]) for k, (t, s) in enumerate(LINKS)])
    pub = pd.read_csv(export.RESULTS / "experiments" / "HMD-Q4-ITCH" / "key_pairs.csv")
    rows = []
    for r in res:
        sl, fa = r["slow"], r["fast"]
        a, b = r["target"], r["source"]
        m = pub[(pub.a == a) & (pub.b == b)]
        lab = "a_from_b"
        if m.empty:
            m = pub[(pub.a == b) & (pub.b == a)]
            lab = "b_from_a"
        diff = np.abs(np.array(sl["null"]) - np.array(fa["null"]))
        obs = sl["observed"]
        rows.append({"link": f"{b}->{a}", "observed": obs, "published_observed": float(m[f"placebo_obs_{lab}"].iloc[0]),
                     "slow_q95": sl["null_q95"], "published_q95": float(m[f"placebo_q95_{lab}"].iloc[0]),
                     "fast_q95": fa["null_q95"], "fast_observed": fa["observed"],
                     "max_abs_null_diff": float(diff.max()), "max_diff_over_observed": float(diff.max() / abs(obs)),
                     "slow_verdict": bool(obs > sl["null_q95"]), "fast_verdict": bool(fa["observed"] > fa["null_q95"]),
                     "slow_null": sl["null"], "fast_null": fa["null"], "shifts": sl["shifts"]})
    df = pd.DataFrame(rows)
    df["passes"] = (df.max_diff_over_observed < 0.10) & (df.slow_verdict == df.fast_verdict)
    df["rel_diff_observed_vs_published"] = (df.observed / df.published_observed - 1).abs()
    df["rel_diff_q95_vs_published"] = (df.slow_q95 / df.published_q95 - 1).abs()
    out = {"adopt_fast_method": bool(df.passes.all()), "n_links": int(len(df)), "n_pass": int(df.passes.sum()),
           "max_diff_over_observed": float(df.max_diff_over_observed.max()),
           "max_rel_diff_observed_vs_published": float(df.rel_diff_observed_vs_published.max()),
           "max_rel_diff_q95_vs_published": float(df.rel_diff_q95_vs_published.max()),
           "links": json.loads(df.to_json(orient="records"))}
    VALIDATION.parent.mkdir(parents=True, exist_ok=True)
    VALIDATION.write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out


def run_m6():
    """Validation table + the ten 2019-12-30 links with the adopted placebo (taken from the M4 run)."""
    v = json.loads(VALIDATION.read_text(encoding="utf-8"))
    links = pd.read_csv(export.RESULTS / "experiments" / "HMD-M4-ITCH-DAYS" / "links_by_day.csv", dtype={"day": str})
    orig = links[links.day == DAY_ORIG].drop(columns=["new_day"])
    pub = pd.read_csv(export.RESULTS / "experiments" / "HMD-Q4-ITCH" / "key_pairs.csv")
    val = pd.DataFrame(v["links"]).drop(columns=["slow_null", "fast_null", "shifts"])
    method, n = placebo_plan()
    metrics = {"validation_passed": v["adopt_fast_method"], "validation_n_pass": v["n_pass"],
               "validation_max_diff_over_observed": v["max_diff_over_observed"],
               "reproduction_max_rel_diff_observed": v["max_rel_diff_observed_vs_published"],
               "reproduction_max_rel_diff_q95": v["max_rel_diff_q95_vs_published"],
               "placebo_method": method, "n_shifts": n,
               "n_links_beating_placebo": int(orig.beats_placebo.sum()), "max_placebo_p": float(orig.placebo_p.max()),
               "n_links_directional": int(orig.directional.sum())}
    verdict = (f"Fast placebo validated on {v['n_pass']}/{v['n_links']} links (largest null difference "
               f"{100 * v['max_diff_over_observed']:.2f}% of the observed value). With {n} shifts on 2019-12-30, "
               f"{metrics['n_links_beating_placebo']}/{len(orig)} links lie above the placebo 95% quantile (largest "
               f"placebo p = {metrics['max_placebo_p']:.4f}) and {metrics['n_links_directional']} meet the full "
               f"directional rule.")
    export.write_experiment(
        "HMD-M6-PLACEBO", "The intraday placebo with 1,000 shifts (2019-12-30) and its validation", "M6", "historical",
        False, datasets([DAY_ORIG]),
        {"addendum": ADDENDUM, "validation": "20 original offsets (seed 20261128), original vs fixed-decay method",
         "placebo_method": method, "n_shifts": n, "published_reference": "HMD-Q4-ITCH (20 shifts)"},
        metrics, verdict, tables={"validation": val, "links_1000_shifts": orig, "published_20_shifts": pub},
        period="2019-12-30")
    return val, orig
