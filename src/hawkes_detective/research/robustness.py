"""Robustness studies added after the readiness review of 2026-12-22. None of them is pre-registered: each record
says so, states its rule before its result, and is reported whatever it shows.

R1  Fully frozen intraday baselines. The pre-registered intraday tests re-estimate every model's baseline on the
    test afternoon (excitation frozen), so the afternoon's activity level enters both models. R1 freezes
    everything at 13:00 and forecasts the afternoon from the morning alone, three ways.
R2  Point-in-time daily universe: every S&P 500 member on 2012-12-31, including the firms that later left.
R3  Unusual volume measured in shares (intraday ITCH share volume and CRSP daily share volume).
R4  NVIDIA and its main supplier, TSMC: intraday pairs on seven days and a daily pair.

    python scripts/run_research.py robustness        # R1-R4
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats
from scipy.signal import lfilter

from .. import diagnostics as Dg
from .. import export, inference
from .. import multivariate as M
from .. import univariate as U
from ..baseline import ConstantBaseline
from ..causality import asymmetry_test, pairwise_lr_tests
from ..data.sources import SEMI_TICKERS
from ..discrete import fit_discrete, per_day_loglik
from ..forecast import expected_count_sumexp
from ..metrics import auc, spearman
from ..univariate import HawkesModel
from . import daily_studies as D
from . import itch_multiday as MD
from . import itch_studies as S

NOT_PREREGISTERED = ("Robustness study added on 2026-12-22 after a readiness review; not pre-registered. The rule "
                     "below was fixed before the result was computed and the result is reported whatever it shows.")
BIN_S = 1800.0
NB_TRAIN = int(S.SPLIT // BIN_S)            # 7 half-hour bins in the morning (09:30-13:00)
LAST_HOUR = slice(NB_TRAIN - 2, NB_TRAIN)   # 12:00-13:00
R1_PROTOCOLS = {
    "refit": "pre-registered: excitation frozen, each model's baseline re-estimated on the test afternoon",
    "carry": "everything frozen; each model's 12:00-13:00 baseline level carried through the afternoon",
    "profile": "everything frozen; each model's morning baseline level times the half-hour shape of earlier "
               "sample days (same symbol, days before the test day only)",
    "constant": "everything frozen; constant-baseline models (H0 vs P0) fitted on the morning",
}


# ----------------------------------------------------------------------------------------------------------- R1
def bin_rates(t: np.ndarray) -> np.ndarray:
    c, _ = np.histogram(t, bins=S.BIN_EDGES)
    return c / np.diff(S.BIN_EDGES)


def prior_profile(day: str, symbol: str) -> tuple[np.ndarray | None, int]:
    """Half-hour activity of each bin relative to the morning mean, averaged over the sample days before `day`."""
    ratios = []
    for d in MD.DAYS:
        if d >= day:
            break
        t = MD.times(d).get(symbol)
        if t is None or (t < S.SPLIT).sum() < MD.MIN_EVENTS:
            continue
        r = bin_rates(t)
        ratios.append(r / r[:NB_TRAIN].mean())
    return (np.mean(ratios, axis=0) if ratios else None), len(ratios)


def frozen_model(model: HawkesModel, afternoon_mu) -> HawkesModel:
    """The training model with its afternoon baseline bins set from morning information only."""
    mu = model.mu.copy()
    mu[NB_TRAIN:] = afternoon_mu
    return HawkesModel(model.baseline, mu, model.basis, model.theta)


def _pair(h_blocks, p_blocks, n_test):
    if not (np.all(np.isfinite(h_blocks)) and np.all(np.isfinite(p_blocks))):
        return {"gain_per_event": np.nan, "t": np.nan, "p": np.nan, "H_ll_per_event": np.nan, "P_ll_per_event": np.nan}
    d = h_blocks - p_blocks
    t = Dg.newey_west_tstat(d)["t"]
    return {"gain_per_event": float(d.sum()) / n_test, "t": t, "p": MD._onesided(t),
            "H_ll_per_event": float(h_blocks.sum()) / n_test, "P_ll_per_event": float(p_blocks.sum()) / n_test}


def _r1_task(day, symbol, profile, n_prior):
    t = MD.times(day).get(symbol, np.empty(0))
    train = t[t < S.SPLIT]
    if train.size < MD.MIN_EVENTS:
        return {"day": day, "symbol": symbol, "dropped": True}
    n_test = int(((t >= S.SPLIT) & (t < S.DAY)).sum())
    fits = {"P0": U.fit_poisson(train, S.SPLIT, baseline=ConstantBaseline()),
            "P1": U.fit_poisson(train, S.SPLIT, baseline=S.base_pw()),
            "H0": U.fit_hawkes(train, S.SPLIT, baseline=ConstantBaseline()),
            "H1": U.fit_hawkes(train, S.SPLIT, baseline=S.base_pw())}
    row = {"day": day, "symbol": symbol, "dropped": False, "n_train": int(train.size), "n_test": n_test,
           "H1_branching": fits["H1"].branching_ratio, "n_prior_days": n_prior}
    refit = S._oos_models(t, {"P1": fits["P1"], "H1": fits["H1"]})
    blocks = {"refit": (refit["H1"]["blocks"], refit["P1"]["blocks"])}
    carried = {}
    for k in ("H1", "P1"):
        m = fits[k].model
        carried[k] = frozen_model(m, float(np.mean(m.mu[LAST_HOUR])))
    blocks["carry"] = tuple(carried[k].loglik_blocks(t, S.BLOCKS_TEST) for k in ("H1", "P1"))
    if profile is not None:
        prof = {k: frozen_model(fits[k].model, float(np.mean(fits[k].model.mu[:NB_TRAIN])) * profile[NB_TRAIN:])
                for k in ("H1", "P1")}
        blocks["profile"] = tuple(prof[k].loglik_blocks(t, S.BLOCKS_TEST) for k in ("H1", "P1"))
    blocks["constant"] = tuple(fits[k].model.loglik_blocks(t, S.BLOCKS_TEST) for k in ("H0", "P0"))
    for proto in R1_PROTOCOLS:
        res = _pair(*blocks[proto], n_test) if proto in blocks else _pair(np.array([np.nan]), np.array([np.nan]), 1)
        row.update({f"{proto}_{k}": v for k, v in res.items()})
    row["carry_level_ratio_P1"] = float(carried["P1"].mu[NB_TRAIN] / max(np.mean(refit["P1"]["model"].mu[NB_TRAIN:]), 1e-300))
    return row


def run_r1():
    tasks = []
    for d in MD.DAYS:
        for s in S.SYMBOLS:
            prof, n = prior_profile(d, s)
            tasks.append((d, s, prof, n))
    df = pd.DataFrame(MD.pmap(_r1_task, tasks))
    dropped = df[df.dropped][["day", "symbol"]]
    df = df[~df.dropped].drop(columns=["dropped"]).reset_index(drop=True)
    summary, met = [], {}
    for proto, desc in R1_PROTOCOLS.items():
        ok = df[f"{proto}_p"].notna()
        df[f"{proto}_p_holm"] = np.nan
        for _, g in df[ok].groupby("day"):
            df.loc[g.index, f"{proto}_p_holm"] = inference.holm(g[f"{proto}_p"].to_numpy())
        sub = df[ok]
        sup = sub[f"{proto}_p_holm"] < 0.05
        new = sub.day.isin(MD.DAYS_NEW)
        share_by_day = sup.groupby(sub.day).mean()
        summary.append({"protocol": proto, "description": desc, "n_symbol_days": int(len(sub)),
                        "n_supported_holm": int(sup.sum()), "n_positive_gain": int((sub[f"{proto}_gain_per_event"] > 0).sum()),
                        "median_gain_per_event": float(sub[f"{proto}_gain_per_event"].median()),
                        "median_H_ll_per_event": float(sub[f"{proto}_H_ll_per_event"].median()),
                        "median_P_ll_per_event": float(sub[f"{proto}_P_ll_per_event"].median()),
                        "min_share_supported_by_day": float(share_by_day.min()),
                        "n_new_days_80pct": int((share_by_day.reindex(MD.DAYS_NEW).dropna() >= 0.8).sum()),
                        "n_new_days_evaluated": int(share_by_day.reindex(MD.DAYS_NEW).notna().sum()),
                        "n_symbol_days_supported_new": int(sup[new].sum()), "n_symbol_days_new": int(new.sum())})
        met[proto] = summary[-1]
    sm = pd.DataFrame(summary)
    by_day = pd.DataFrame({"n_series": df.groupby("day").size()})
    for p in R1_PROTOCOLS:
        ok = df[f"{p}_p_holm"].notna()
        by_day[f"n_evaluated_{p}"] = ok.groupby(df.day).sum()
        by_day[f"n_supported_{p}"] = (ok & (df[f"{p}_p_holm"] < 0.05)).groupby(df.day).sum()
    by_day = by_day.reset_index()
    metrics = {"n_symbol_days": int(len(df)), "n_dropped_symbol_days": int(len(dropped))}
    for p, s in met.items():
        metrics |= {f"{p}_n_supported_holm": s["n_supported_holm"], f"{p}_n_symbol_days": s["n_symbol_days"],
                    f"{p}_n_positive_gain": s["n_positive_gain"], f"{p}_median_gain_per_event": s["median_gain_per_event"],
                    f"{p}_n_new_days_80pct": s["n_new_days_80pct"]}
    metrics["median_carry_level_ratio_P1"] = float(df.carry_level_ratio_P1.median())
    c, pr, k, r = met["carry"], met["profile"], met["constant"], met["refit"]
    robust = all(met[p]["n_new_days_80pct"] == met[p]["n_new_days_evaluated"] for p in ("carry", "profile", "constant"))
    verdict = (f"Forecasting the afternoon from the morning alone (no afternoon information in either model), Hawkes "
               f"beats Poisson (Holm 5% per day) for {c['n_supported_holm']}/{c['n_symbol_days']} symbol-days with the "
               f"12:00-13:00 level carried forward, {pr['n_supported_holm']}/{pr['n_symbol_days']} with earlier days' "
               f"intraday shape and {k['n_supported_holm']}/{k['n_symbol_days']} with constant baselines; the "
               f"pre-registered refit protocol gives {r['n_supported_holm']}/{r['n_symbol_days']}. "
               + ("Clustering does not depend on re-estimating the afternoon baseline." if robust else
                  "Under at least one frozen protocol the M1 rule (80% of series on every new day) fails."))
    table = df.copy()
    export.write_experiment(
        "HMD-R1-FROZEN-BASELINE", "Fully frozen intraday baselines: no afternoon information", "R1",
        "out_of_sample", True, MD.datasets(MD.DAYS),
        {"preregistered": False, "train": "09:30-13:00", "test": "13:00-16:00", "blocks": "5 minutes (36)",
         "baseline_bins": "30 minutes", "protocols": R1_PROTOCOLS, "comparisons": "H1 vs P1 (refit, carry, profile); "
         "H0 vs P0 (constant)", "rule": "Holm 5% within each day, one-sided Newey-West t on block log-likelihood "
         "differences (as M1)", "profile_days": "only sample days before the test day; 2019-01-30 has none",
         "min_training_events": MD.MIN_EVENTS},
        metrics, verdict, notes=NOT_PREREGISTERED,
        tables={"by_day_symbol": table, "by_protocol": sm, "by_day": by_day, "dropped": dropped}, period=MD.PERIOD)
    return df, sm


# ----------------------------------------------------------------------------------------------------------- R2
R2_MIN_TRAIN_DAYS = 500
R2_CHUNK = 25


def _need_crsp():
    if D.source() != "crsp":
        raise SystemExit("R2 and R3-daily use CRSP files (build_data.py crsp-extra); unset HMD_DAILY_SOURCE")


def _r2_series(permno, N1, V1, years, rows, dates):
    tr, te = rows["train"], rows["test"]
    rec = {"permno": permno, "n_train_days": int(V1[tr[0]:tr[1]].sum()), "n_test_days": int(V1[te[0]:te[1]].sum())}
    if rec["n_train_days"] < R2_MIN_TRAIN_DAYS:
        return rec | {"fitted": False}, None
    fits = D._four_models(N1, V1, years, tr)
    o = D._oos(fits, N1, V1, years, te, dates)
    listed = D._monthly(V1[te[0]:te[1], 0].astype(float), dates[te[0]:te[1]]) > 0
    rec |= {"fitted": True, "n_train_events": int(N1[tr[0]:tr[1]].sum()), "n_test_events": int(N1[te[0]:te[1]].sum()),
            "n_test_months": int(listed.sum()), "H0_alpha": float(fits["H0"].alpha[0, 0]),
            "H0_se_alpha": float(fits["H0"].se_alpha[0, 0]), "H1_alpha": float(fits["H1"].alpha[0, 0])}
    monthly = {}
    for a, b in (("H1", "P1"), ("H0", "P0")):
        dlt = o[a] - o[b]
        monthly[f"{a}_vs_{b}"] = dlt
        d = dlt[listed]
        t = Dg.newey_west_tstat(d)["t"] if d.size >= 12 else float("nan")
        rec[f"{a}_vs_{b}_gain"] = float(d.sum())
        rec[f"{a}_vs_{b}_t"] = t
        rec[f"{a}_vs_{b}_p"] = MD._onesided(t)
    return rec, monthly


def _r2_chunk(permnos, Nc, Vc, years, rows, dates):
    return [_r2_series(p, Nc[:, [i]], Vc[:, [i]], years, rows, dates) for i, p in enumerate(permnos)]


def run_r2():
    """Q1-DAILY's test on every S&P 500 member of 2012-12-31 (the train/test boundary), delisted firms included."""
    _need_crsp()
    R = pd.read_parquet(S.PROC / "crsp_pit_sp500_2012.parquet")
    info = pd.read_parquet(S.PROC / "crsp_pit_sp500_2012_members.parquet").set_index("permno")
    R, N, valid, years, rows = D.panel_from(R)
    dates = R.index
    Nn, Vn, cols = N.to_numpy(), valid.to_numpy(), list(R.columns)
    tasks = [(cols[i:i + R2_CHUNK], Nn[:, i:i + R2_CHUNK], Vn[:, i:i + R2_CHUNK], years, rows, dates)
             for i in range(0, len(cols), R2_CHUNK)]
    out = [x for chunk in MD.pmap(_r2_chunk, tasks) for x in chunk]
    df = pd.DataFrame([rec for rec, _ in out])
    last = R.apply(lambda s: s.last_valid_index())
    df["last_return"] = [str(last[p].date()) if last[p] is not None else "" for p in df.permno]
    df["survivor"] = [last[p] == dates[-1] for p in df.permno]
    df["tickers"] = [info.loc[p, "member_tickers"] for p in df.permno]
    df["name"] = [info.loc[p, "name"] for p in df.permno]
    df["ff48_name"] = [info.loc[p, "ff48_name"] for p in df.permno]
    df["chips"] = [info.loc[p, "ff48"] == 36 for p in df.permno]
    df["named"] = [bool(set(str(info.loc[p, "member_tickers"]).split()) & set(SEMI_TICKERS)) for p in df.permno]
    # Diagnostic added after the first run: a stock with no large move in the last training year (2012) gets a
    # per-year Poisson rate of zero for every test year, so each later event costs that model about 690 nats
    # (log 1e-300) and the "gain" of any model with excitation is an artefact of the baseline, not clustering.
    last_year = (years == years[rows["train"][1] - 1])
    ev_last = (Nn[last_year] * Vn[last_year]).sum(axis=0)
    df["events_last_train_year"] = [int(ev_last[cols.index(p)]) for p in df.permno]
    df["degenerate_baseline"] = df.fitted & (df.events_last_train_year == 0)
    fit = df[df.fitted].copy()
    nd = fit[~fit.degenerate_baseline].copy()
    for c in ("H1_vs_P1", "H0_vs_P0"):
        fit[f"{c}_p_holm"] = inference.holm(fit[f"{c}_p"].fillna(1.0).to_numpy())
        nd[f"{c}_p_holm"] = inference.holm(nd[f"{c}_p"].fillna(1.0).to_numpy())
    pooled = {}
    ok_nd = ~df.degenerate_baseline.to_numpy()
    for c in ("H1_vs_P1", "H0_vs_P0"):
        for grp, mask in (("all", np.ones(len(out), bool)), ("nondegenerate", ok_nd),
                          ("exits_nondegenerate", ok_nd & ~df.survivor.to_numpy()),
                          ("survivors_nondegenerate", ok_nd & df.survivor.to_numpy())):
            ms = [mo[c] for (_, mo), k in zip(out, mask) if mo is not None and k]
            tot = np.sum(ms, axis=0)
            pooled[f"{c}_{grp}"] = {"gain": float(tot.sum()), "t": Dg.newey_west_tstat(tot)["t"], "n": len(ms)}
    ex, sv = nd[~nd.survivor], nd[nd.survivor]
    ch, nm = fit[fit.chips], fit[fit.named]
    sup = fit.H1_vs_P1_p_holm < 0.05
    degen = fit[fit.degenerate_baseline]
    m = {"as_of": str(info.as_of.iloc[0]), "n_universe": int(len(df)), "n_fitted": int(len(fit)),
         "n_too_short": int((~df.fitted).sum()), "n_exits_fitted": int((~fit.survivor).sum()),
         "n_supported_holm_H1_vs_P1": int(sup.sum()), "n_p05_unadjusted_H1_vs_P1": int((fit.H1_vs_P1_p < 0.05).sum()),
         "n_positive_gain_H1_vs_P1": int((fit.H1_vs_P1_gain > 0).sum()),
         "pooled_gain_H1_vs_P1": pooled["H1_vs_P1_all"]["gain"], "pooled_t_H1_vs_P1": pooled["H1_vs_P1_all"]["t"],
         "n_supported_holm_H0_vs_P0": int((fit.H0_vs_P0_p_holm < 0.05).sum()),
         "n_positive_gain_H0_vs_P0": int((fit.H0_vs_P0_gain > 0).sum()),
         "pooled_t_H0_vs_P0": pooled["H0_vs_P0_all"]["t"],
         "n_degenerate_baseline": int(len(degen)), "degenerate_tickers": " ".join(degen.tickers.astype(str)),
         "n_supported_holm_degenerate": int((sup & fit.degenerate_baseline).sum()),
         "nondegenerate_n": int(len(nd)),
         "nondegenerate_n_supported_holm_H1_vs_P1": int((nd.H1_vs_P1_p_holm < 0.05).sum()),
         "nondegenerate_n_positive_gain_H1_vs_P1": int((nd.H1_vs_P1_gain > 0).sum()),
         "nondegenerate_pooled_gain_H1_vs_P1": pooled["H1_vs_P1_nondegenerate"]["gain"],
         "nondegenerate_pooled_t_H1_vs_P1": pooled["H1_vs_P1_nondegenerate"]["t"],
         "exits_n_positive_gain_H1_vs_P1": int((ex.H1_vs_P1_gain > 0).sum()), "exits_n": int(len(ex)),
         "exits_pooled_t_H1_vs_P1": pooled["H1_vs_P1_exits_nondegenerate"]["t"],
         "survivors_n_positive_gain_H1_vs_P1": int((sv.H1_vs_P1_gain > 0).sum()), "survivors_n": int(len(sv)),
         "survivors_pooled_t_H1_vs_P1": pooled["H1_vs_P1_survivors_nondegenerate"]["t"],
         "chips_n": int(len(ch)), "chips_n_supported_holm_H1_vs_P1": int((ch.H1_vs_P1_p_holm < 0.05).sum()),
         "chips_n_positive_gain_H1_vs_P1": int((ch.H1_vs_P1_gain > 0).sum()),
         "named_n": int(len(nm)), "named_n_supported_holm_H1_vs_P1": int((nm.H1_vs_P1_p_holm < 0.05).sum()),
         "median_alpha_H0": float(fit.H0_alpha.median()), "median_alpha_H1": float(fit.H1_alpha.median()),
         "n_alpha_H1_on_zero_bound": int((fit.H1_alpha <= D.ALPHA_ZERO).sum())}
    verdict = (f"All {m['n_universe']} S&P 500 members on {m['as_of']} ({m['n_exits_fitted']} of the {m['n_fitted']} "
               f"fitted stocks later delisted or merged): the self-exciting model beats the same-baseline Poisson model "
               f"out of sample (2013-2024) for {m['n_supported_holm_H1_vs_P1']}/{m['n_fitted']} after Holm "
               f"({m['n_positive_gain_H1_vs_P1']} with a positive gain; pooled t = {m['pooled_t_H1_vs_P1']:.2f}).")
    if len(degen):
        verdict += (f" Of these, {m['n_supported_holm_degenerate']} significant stock(s) and almost all of the pooled gain "
                    f"come from {len(degen)} stock(s) with no large move in 2012 ({m['degenerate_tickers']}), whose "
                    f"carried-forward Poisson rate is zero (diagnostic added after the first run). Without them: "
                    f"{m['nondegenerate_n_supported_holm_H1_vs_P1']}/{m['nondegenerate_n']} after Holm, "
                    f"{m['nondegenerate_n_positive_gain_H1_vs_P1']} positive, pooled t = "
                    f"{m['nondegenerate_pooled_t_H1_vs_P1']:.2f}.")
    verdict += (f" Later exits: {m['exits_n_positive_gain_H1_vs_P1']}/{len(ex)} positive (pooled t = "
                f"{m['exits_pooled_t_H1_vs_P1']:.2f}); survivors: {m['survivors_n_positive_gain_H1_vs_P1']}/{len(sv)} "
                f"(t = {m['survivors_pooled_t_H1_vs_P1']:.2f}). Chip stocks (Fama-French 'Chips'): "
                f"{m['chips_n_supported_holm_H1_vs_P1']}/{m['chips_n']} after Holm. Constant baselines (H0 vs P0): "
                f"{m['n_supported_holm_H0_vs_P0']}/{m['n_fitted']}, pooled t = {m['pooled_t_H0_vs_P0']:.2f}.")
    table = fit.drop(columns=["fitted"]).copy()
    table.insert(0, "permno", table.pop("permno"))
    table.insert(1, "tickers", table.pop("tickers"))
    export.write_experiment(
        "HMD-R2-PIT-UNIVERSE", "Point-in-time daily universe: every S&P 500 member of 2012-12-31", "R2", "out_of_sample",
        True, ["crsp_pit_sp500_2012"],
        {"preregistered": False, "universe": f"S&P 500 members on {m['as_of']} (CRSP constituent history), whatever "
         "happened to them later", "event": "|r_t| > 2.5 sigma_{t-1} (EWMA 0.94, past data only), as Q1-DAILY",
         "train": "2000-2012", "test": "2013-2024 (until delisting; CRSP delisting returns included)",
         "models": "P0, P1, H0, H1 exactly as Q1-DAILY (per-year baselines, 2012 level carried forward)",
         "blocks": "calendar months in which the stock was listed", "min_training_days": R2_MIN_TRAIN_DAYS,
         "multiple_testing": "Holm over all fitted stocks", "pooled": "Newey-West t on the cross-sectional sum of "
         "monthly gains", "industry": "Fama-French 48 from the CRSP SIC code in the statarb build (one code per "
         "security, not point in time)", "diagnostic_added_after_first_run": "stocks with no event in the last "
         "training year (degenerate per-year baseline) reported separately; exits/survivors pooled without them"},
        m, verdict, notes=NOT_PREREGISTERED,
        tables={"by_stock": table, "too_short": df[~df.fitted][["permno", "tickers", "name", "n_train_days"]],
                "pooled": pd.DataFrame([{"comparison": k, **v} for k, v in pooled.items()])},
        period="2013-2024")
    return fit


# ----------------------------------------------------------------------------------------------------------- R3
R3_HORIZON, R3_STEP, R3_HALF_LIFE = 60.0, 10.0, 60.0
R3_PREDICTORS = {"hawkes": "multi-scale Hawkes expected trade count (morning fit, frozen)",
                 "hawkes_x_size": "multi-scale Hawkes expected trade count x EWMA shares per trade",
                 "ewma_shares": "EWMA of share volume (half-life 60 s)",
                 "ewma_count": "EWMA of trade counts (half-life 60 s)"}


def ewma_rate(x, step: float = R3_STEP, half_life: float = R3_HALF_LIFE) -> np.ndarray:
    """Exponentially weighted per-second rate from per-bin totals: e_k = d e_{k-1} + (1 - d) x_k, d = 2^(-step/h)."""
    d = 0.5 ** (step / half_life)
    return lfilter([1.0 - d], [1.0, -d], np.asarray(x, dtype=float)) / step


def _r3_itch_task(day, symbol):
    g = pd.read_parquet(S.PROC / "itch_days" / f"{day}_nasdaq_trades.parquet", columns=["symbol", "t", "shares"],
                        filters=[("symbol", "==", symbol)]).sort_values("t", kind="stable")
    t, sh = g.t.to_numpy(), g.shares.to_numpy(dtype=float)
    train = t[t < S.SPLIT]
    if train.size < MD.MIN_EVENTS:
        return {"day": day, "symbol": symbol, "dropped": True}
    csh = np.concatenate([[0.0], np.cumsum(sh)])
    edges = np.arange(0.0, S.DAY + R3_STEP / 2, R3_STEP)
    pos = np.searchsorted(t, edges, side="left")                 # events in [edges[j], edges[j+1])
    r_cnt, r_sh = ewma_rate(np.diff(pos)), ewma_rate(np.diff(csh[pos]))
    grid = edges[1:]                                              # a rate is known at the end of its bin
    ok = (grid >= S.SPLIT) & (grid <= S.DAY - R3_HORIZON + 1e-9)
    gq = grid[ok]
    realized = csh[np.searchsorted(t, gq + R3_HORIZON, "left")] - csh[np.searchsorted(t, gq, "left")]
    gtr = np.arange(0.0, S.SPLIT - R3_HORIZON + 1e-9, R3_STEP)
    vtr = csh[np.searchsorted(t, gtr + R3_HORIZON, "left")] - csh[np.searchsorted(t, gtr, "left")]
    thr = float(np.quantile(vtr, 0.9))
    y = realized > thr
    hm = U.fit_hawkes(train, S.SPLIT, family="sum_exponential", shape={"betas": S.MULTI_BETAS},
                      baseline=ConstantBaseline())
    th = hm.model.theta
    if th.sum() < 1:
        pred_h = expected_count_sumexp(float(hm.model.mu[0]), th, S.MULTI_BETAS,
                                       hm.model.basis.sums(t, gq) * th[None, :], R3_HORIZON)
    else:
        pred_h = hm.model.intensity(t, gq) * R3_HORIZON
    mean_size = float(sh[t < S.SPLIT].mean())
    size = np.where(r_cnt[ok] > 0, r_sh[ok] / np.where(r_cnt[ok] > 0, r_cnt[ok], 1.0), mean_size)
    preds = {"hawkes": pred_h, "hawkes_x_size": pred_h * size, "ewma_shares": r_sh[ok] * R3_HORIZON,
             "ewma_count": r_cnt[ok] * R3_HORIZON}
    row = {"day": day, "symbol": symbol, "dropped": False, "n_grid": int(gq.size), "burst_rate": float(y.mean()),
           "threshold_shares": thr, "mean_shares_per_trade_train": mean_size, "hawkes_branching": float(th.sum())}
    for k, p in preds.items():
        row[f"spearman_{k}"] = spearman(p, realized)
        row[f"auc_{k}"] = auc(y, p)
    return row


def run_r3_itch():
    df = pd.DataFrame(MD.pmap(_r3_itch_task, [(d, s) for d in MD.DAYS for s in S.SYMBOLS]))
    dropped = df[df.dropped][["day", "symbol"]]
    df = df[~df.dropped].drop(columns=["dropped"]).reset_index(drop=True)
    summary = pd.DataFrame([{"predictor": k, "description": v, "median_spearman": float(df[f"spearman_{k}"].median()),
                             "median_auc": float(df[f"auc_{k}"].median())} for k, v in R3_PREDICTORS.items()])
    hx_s = df.spearman_hawkes_x_size - df.spearman_ewma_shares
    hx_a = df.auc_hawkes_x_size - df.auc_ewma_shares
    by_day = df.groupby("day").agg(n=("symbol", "size"),
                                   n_hawkes_x_size_beats_ewma_shares_spearman=(
                                       "spearman_hawkes_x_size", lambda s: int((s > df.loc[s.index, "spearman_ewma_shares"]).sum())),
                                   median_spearman_hawkes_x_size=("spearman_hawkes_x_size", "median"),
                                   median_spearman_ewma_shares=("spearman_ewma_shares", "median")).reset_index()
    sign_p = float(stats.binomtest(int((hx_s > 0).sum()), int((hx_s != 0).sum()), 0.5, alternative="greater").pvalue)
    m = {"n_symbol_days": int(len(df)), "n_dropped": int(len(dropped))}
    for k in R3_PREDICTORS:
        m[f"median_spearman_{k}"] = float(df[f"spearman_{k}"].median())
        m[f"median_auc_{k}"] = float(df[f"auc_{k}"].median())
    m |= {"n_hawkes_x_size_beats_ewma_shares_spearman": int((hx_s > 0).sum()),
          "n_hawkes_x_size_beats_ewma_shares_auc": int((hx_a > 0).sum()),
          "n_hawkes_beats_ewma_count_spearman": int((df.spearman_hawkes > df.spearman_ewma_count).sum()),
          "sign_test_p_hawkes_x_size_vs_ewma_shares": sign_p,
          "n_days_majority_hawkes_x_size_better": int((by_day.n_hawkes_x_size_beats_ewma_shares_spearman > by_day.n / 2).sum())}
    verdict = (f"Next-minute share volume, 13:00-16:00 on seven days ({len(df)} symbol-days): rank correlation "
               f"{m['median_spearman_hawkes_x_size']:.2f} for the Hawkes trade-count forecast times recent trade size, "
               f"{m['median_spearman_ewma_shares']:.2f} for an EWMA of share volume (median); Hawkes better on "
               f"{m['n_hawkes_x_size_beats_ewma_shares_spearman']}/{len(df)} symbol-days (sign test p = {sign_p:.3g}, "
               f"symbol-days on one day are not independent). Unusual-volume minutes (above the morning's 90th "
               f"percentile): AUC {m['median_auc_hawkes_x_size']:.2f} vs {m['median_auc_ewma_shares']:.2f}.")
    export.write_experiment(
        "HMD-R3-VOLUME-ITCH", "Unusual share volume in the next minute: event intensity vs volume EWMA", "R3",
        "out_of_sample", True, MD.datasets(MD.DAYS),
        {"preregistered": False, "outcome": "shares traded in [g, g + 60 s), g on a 10-s grid over 13:00-16:00",
         "unusual": "above the 90th percentile of the same quantity over 09:30-13:00 that day",
         "predictors": R3_PREDICTORS, "hawkes": "decays 1 ms, 30 ms, 1 s, 30 s; constant baseline; fitted 09:30-13:00 "
         "and frozen", "information": "every predictor uses trades before g only", "days": [MD.iso(d) for d in MD.DAYS]},
        m, verdict, notes=NOT_PREREGISTERED,
        tables={"by_day_symbol": df, "by_predictor": summary, "by_day": by_day, "dropped": dropped}, period=MD.PERIOD)
    return df


def logistic_fit(X: np.ndarray, y: np.ndarray, ridge: float = 1e-6, n_iter: int = 100) -> np.ndarray:
    """Logistic regression by Newton-Raphson: w <- w + (X'WX + rI)^-1 (X'(y - p) - r w), W = diag(p(1 - p))."""
    X1 = np.column_stack([np.ones(len(X)), X])
    w = np.zeros(X1.shape[1])
    for _ in range(n_iter):
        p = 1.0 / (1.0 + np.exp(-(X1 @ w)))
        H = (X1 * (p * (1 - p))[:, None]).T @ X1 + ridge * np.eye(w.size)
        step = np.linalg.solve(H, X1.T @ (y - p) - ridge * w)
        w += step
        if np.max(np.abs(step)) < 1e-10:
            break
    return w


def logistic_predict(w: np.ndarray, X: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-(np.column_stack([np.ones(len(X)), X]) @ w)))


def run_r3_daily():
    """Does the daily burst intensity (HMD-X3-ALERTS-DAILY's frozen model) add to volume persistence?"""
    _need_crsp()
    dates, rows, B = D._burst_setup()
    vol = pd.read_parquet(S.PROC / "crsp_daily_volume.parquet").reindex(dates)
    tr, te = rows["train"], rows["test"]
    idx = np.arange(len(dates))
    in_tr, in_te = (idx >= tr[0]) & (idx < tr[1]), (idx >= te[0]) & (idx < te[1])
    recs, diffs = [], []
    for name in SEMI_TICKERS:
        lv = np.log(vol[name].where(vol[name] > 0))
        av = lv - lv.rolling(60, min_periods=40).mean().shift(1)          # abnormal log volume vs the past 60 days
        av1, av5 = av.shift(1), av.rolling(5, min_periods=5).mean().shift(1)
        ph = np.clip(B[name]["p_h"], 1e-9, 1 - 1e-9)
        lph = np.log(ph / (1 - ph))
        ok = (av.notna() & av1.notna() & av5.notna()).to_numpy() & np.isfinite(lph)
        mtr, mte = ok & in_tr, ok & in_te
        thr = float(np.quantile(av.to_numpy()[mtr], 0.9))
        y = (av.to_numpy() > thr).astype(float)
        Xv = np.column_stack([av1.to_numpy(), av5.to_numpy()])
        Xvh = np.column_stack([Xv, lph])
        wv, wvh = logistic_fit(Xv[mtr], y[mtr]), logistic_fit(Xvh[mtr], y[mtr])
        pv, pvh = logistic_predict(wv, Xv[mte]), logistic_predict(wvh, Xvh[mte])
        yt = y[mte]
        ls = {k: yt * np.log(p) + (1 - yt) * np.log(1 - p) for k, p in (("v", pv), ("vh", pvh))}
        diffs.append(pd.Series(ls["vh"] - ls["v"], index=dates[mte]))
        recs.append({"stock": name, "n_test_days": int(mte.sum()), "unusual_rate_test": float(yt.mean()),
                     "threshold_abnormal_log_volume": thr, "burst_alpha": B[name]["alpha"],
                     "coef_intensity": float(wvh[-1]), "auc_intensity_only": auc(yt, ph[mte]),
                     "auc_volume_yesterday": auc(yt, av1.to_numpy()[mte]), "auc_volume_model": auc(yt, pv),
                     "auc_volume_plus_intensity": auc(yt, pvh), "logscore_volume_model": float(ls["v"].mean()),
                     "logscore_volume_plus_intensity": float(ls["vh"].mean())})
    df = pd.DataFrame(recs)
    pooled = pd.concat(diffs, axis=1).mean(axis=1)
    nw = Dg.newey_west_tstat(pooled.to_numpy())
    m = {"n_stocks": int(len(df)), "median_auc_intensity_only": float(df.auc_intensity_only.median()),
         "median_auc_volume_model": float(df.auc_volume_model.median()),
         "median_auc_volume_plus_intensity": float(df.auc_volume_plus_intensity.median()),
         "n_intensity_adds_auc": int((df.auc_volume_plus_intensity > df.auc_volume_model).sum()),
         "n_intensity_adds_logscore": int((df.logscore_volume_plus_intensity > df.logscore_volume_model).sum()),
         "pooled_t_logscore_gain": nw["t"], "pooled_p_logscore_gain": MD._onesided(nw["t"])}
    verdict = (f"Unusual-volume days 2013-2024 (abnormal log volume above the stock's 2000-2012 90th percentile): the "
               f"burst intensity alone ranks them with AUC {m['median_auc_intensity_only']:.2f} (median of 12), volume "
               f"persistence alone {m['median_auc_volume_model']:.2f}, both {m['median_auc_volume_plus_intensity']:.2f}. "
               f"Adding the intensity improves the out-of-sample log score for {m['n_intensity_adds_logscore']}/12 stocks "
               f"(pooled t = {nw['t']:.2f}).")
    export.write_experiment(
        "HMD-R3-VOLUME-DAILY", "Unusual daily share volume: does the burst intensity add to volume persistence?", "R3",
        "out_of_sample", True, ["crsp_daily_volume", "crsp_daily_returns"],
        {"preregistered": False, "outcome": "abnormal log volume log(V_t) - mean(log V over t-60..t-1) above the "
         "stock's 2000-2012 90th percentile", "intensity": "P(burst on day t) from HMD-X3-ALERTS-DAILY's model "
         "(fitted 2000-2012, frozen)", "volume_model": "logistic regression on abnormal volume of day t-1 and the "
         "mean of t-5..t-1, fitted 2000-2012", "volume_plus_intensity": "the same plus logit P(burst)",
         "test": "2013-2024; Diebold-Mariano style Newey-West t on the daily mean log-score difference across stocks",
         "fit": "Newton-Raphson logistic regression (robustness.logistic_fit)"},
        m, verdict, notes=NOT_PREREGISTERED, tables={"by_stock": df}, period="2013-2024")
    return df


# ----------------------------------------------------------------------------------------------------------- R4
R4_NODES = ["NVDA", "AMD", "TSM", "SMH"]
R4_NODES_CTRL = R4_NODES + ["QQQ", "SPY"]
R4_LINKS = [("TSM", "NVDA"), ("NVDA", "TSM"), ("TSM", "AMD"), ("AMD", "TSM"), ("TSM", "SMH"), ("SMH", "TSM")]
R4_SEED = 20261222
R4_SHIFTS = 1000


def _r4_network_task(day, nodes):
    per = [MD.times(day)[s] for s in nodes]
    full = M.fit_multivariate(per, S.DAY, baselines=S.base_pw(), decay="per_target", names=list(nodes), n_grid=16)
    pairs = [(nodes.index(t), nodes.index(s)) for t, s in R4_LINKS]
    lr = pd.DataFrame(pairwise_lr_tests(per, S.DAY, full_fit=full, pairs=pairs, baselines=S.base_pw()))
    lr["p_holm"] = inference.holm(lr.p_value.to_numpy())
    asym = {(t, s): asymmetry_test(full, nodes.index(t), nodes.index(s)) for t, s in R4_LINKS}
    return {"day": day, "nodes": list(nodes), "G": full.model.branching_matrix, "lr": lr, "asym": asym,
            "spectral_radius": full.model.spectral_radius}


def r4_shifts(day: str) -> np.ndarray:
    return np.random.default_rng([R4_SEED, int(day)]).uniform(0.05 * S.DAY, 0.95 * S.DAY, size=(len(R4_LINKS), R4_SHIFTS))


def _r4_links(nets: dict, plac: pd.DataFrame, variant: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    rows = []
    for _, r in plac.iterrows():
        net = nets[(variant, r.day)]
        w = net["asym"][(r.target, r.source)]
        lr = net["lr"].iloc[R4_LINKS.index((r.target, r.source))]
        sig, beats = bool(lr.p_holm < 0.05), bool(r.observed > r.null_q95)
        favour = bool(w["z"] > 0 and w["p_value"] < 0.05)
        rows.append({"network": variant, "day": r.day, "new_day": MD._is_new(r.day), "link": f"{r.source}->{r.target}",
                     "alpha": w["alpha_de"], "alpha_reverse": w["alpha_ed"], "lr_p": float(lr.p_value),
                     "lr_p_holm": float(lr.p_holm), "asym_z": w["z"], "asym_p": w["p_value"],
                     "placebo_observed": r.observed, "placebo_null_q95": r.null_q95, "placebo_p": r.placebo_p,
                     "n_shifts": int(r.n_shifts), "significant": sig, "beats_placebo": beats,
                     "asymmetric_in_favour": favour, "directional": sig and beats and favour})
    links = pd.DataFrame(rows)
    across = (links[links.new_day].groupby("link").agg(n_new_days_directional=("directional", "sum"),
                                                       n_new_days_significant=("significant", "sum"),
                                                       n_new_days_beats_placebo=("beats_placebo", "sum"),
                                                       median_alpha=("alpha", "median"), median_asym_z=("asym_z", "median"))
              .reindex([f"{s}->{t}" for t, s in R4_LINKS]))
    across["directional_across_days"] = across.n_new_days_directional >= 5
    return links, across.reset_index().assign(network=variant)


def run_r4_itch():
    """The TSMC links in two networks fitted to each day's full session: NVDA, AMD, TSM, SMH (as first run), and the
    same with QQQ and SPY added as controls (added after the first run: without the market ETFs, which lead NVDA in
    M4, a TSM link can carry market-wide flow). The pairwise placebo does not depend on the network."""
    variants = {"4-node": R4_NODES, "6-node": R4_NODES_CTRL}
    res = MD.pmap(_r4_network_task, [(d, nodes) for nodes in variants.values() for d in MD.DAYS])
    nets = {(v, r["day"]): r for v, r in zip([v for v in variants for _ in MD.DAYS], res)}
    tasks = []
    for d in MD.DAYS:
        sh = r4_shifts(d)
        tasks += [(d, tgt, src, sh[k], "fast") for k, (tgt, src) in enumerate(R4_LINKS)]
    plac = pd.DataFrame(MD.pmap(MD._placebo_task, tasks))
    out = {v: _r4_links(nets, plac, v) for v in variants}
    links = pd.concat([out[v][0] for v in variants], ignore_index=True)
    across = pd.concat([out[v][1] for v in variants], ignore_index=True)
    mats = pd.concat([pd.DataFrame(nets[(v, d)]["G"], index=nodes, columns=nodes).reset_index()
                      .rename(columns={"index": "target"}).assign(day=d, network=v)
                      for v, nodes in variants.items() for d in MD.DAYS], ignore_index=True)
    m = {"n_links": len(R4_LINKS), "placebo_shifts": R4_SHIFTS,
         "n_link_days_beating_placebo_new": int(out["4-node"][0].query("new_day").beats_placebo.sum()),
         "n_link_days_new": int(out["4-node"][0].new_day.sum())}
    dirs = {}
    for v in variants:
        lk, ac = out[v]
        dirs[v] = ac.link[ac.directional_across_days].tolist()
        key = v.replace("-", "")
        m |= {f"{key}_n_links_directional_across_days": len(dirs[v]), f"{key}_links_directional_across_days": dirs[v],
              f"{key}_n_link_days_significant_new": int(lk[lk.new_day].significant.sum()),
              f"{key}_median_spectral_radius_new": float(np.median([nets[(v, d)]["spectral_radius"] for d in MD.DAYS_NEW]))}
        for _, r in ac.iterrows():
            m[f"{key}_n_new_days_directional_{r.link}"] = int(r.n_new_days_directional)

    def _list(v):
        return f" ({', '.join(dirs[v])})" if dirs[v] else ""

    into_tsm = sorted({lk for v in variants for lk in dirs[v] if lk.endswith("->TSM")})
    verdict = (f"TSMC links on seven days ({R4_SHIFTS}-shift placebo; {m['n_link_days_beating_placebo_new']}/"
               f"{m['n_link_days_new']} new link-days beat it). In a network of NVDA, AMD, TSM and SMH, "
               f"{len(dirs['4-node'])}/{len(R4_LINKS)} TSMC links meet M4's directional rule on at least 5 of the 6 new "
               f"days{_list('4-node')}; with QQQ and SPY added as controls, {len(dirs['6-node'])}/{len(R4_LINKS)}"
               f"{_list('6-node')}. "
               + (f"Links into TSM that are directional: {', '.join(into_tsm)}." if into_tsm else
                  "No link into TSM (from NVDA, AMD or SMH) is directional in either network."))
    export.write_experiment(
        "HMD-R4-TSM-ITCH", "Does TSMC's trading excite NVIDIA's and AMD's (and the reverse)? Seven days", "R4",
        "historical", False, MD.datasets(MD.DAYS),
        {"preregistered": False, "networks": variants, "links": [f"{s}->{t}" for t, s in R4_LINKS],
         "model": "exponential Hawkes, per-target decay, 30-minute baselines, full session; links are conditional on "
         "the nodes of each network only", "per_day_rule": "as M4: Holm-significant LR (6 links per day) + observed "
         "above placebo q95 + asymmetry Wald p < 0.05 in favour", "across_days_rule": "per-day rule met on >= 5 of the "
         "6 new days", "placebo": f"pairwise fast method validated in m-validate, {R4_SHIFTS} shifts, "
         f"default_rng([{R4_SEED}, YYYYMMDD])", "added_after_first_run": "the 6-node network with QQQ and SPY",
         "venue": "Nasdaq executions only; TSM is listed on the NYSE, so its Nasdaq trades are a sample of its flow"},
        m, verdict, notes=NOT_PREREGISTERED,
        tables={"links_by_day": links, "links_across_days": across, "branching_matrices": mats,
                "lr_tests_by_day": pd.concat([n["lr"].assign(day=d, network=v) for (v, d), n in nets.items()],
                                             ignore_index=True)},
        period=MD.PERIOD)
    return links, across


def _r4_daily_placebo(d, e, Nn, Vn, years, start, stop, beta, shifts):
    null = []
    for sft in shifts:
        Ns, Vs = Nn.copy(), Vn.copy()
        Ns[start:stop, e] = np.roll(Nn[start:stop, e], int(sft))
        Vs[start:stop, e] = np.roll(Vn[start:stop, e], int(sft))
        f = fit_discrete(Ns, start, stop, names=R4_NODES, periods=years, valid=Vs, beta=beta, targets=[d])
        null.append(float(f.alpha[d, e]))
    return null


def run_r4_daily():
    y = pd.read_parquet(S.PROC / "yahoo_daily_returns.parquet")[R4_NODES]
    R, N, valid, years, rows = D.panel_from(y)
    Nn, Vn = N.to_numpy(), valid.to_numpy()
    start, stop = rows["train"][0], rows["test"][1]                 # 2000-2024, as Q4-DAILY
    full = fit_discrete(Nn, start, stop, names=R4_NODES, periods=years, valid=Vn)
    from ..inference import lr_test_boundary
    rng = np.random.default_rng(R4_SEED)
    span = stop - start
    recs, tasks = [], []
    for tgt, src in R4_LINKS:
        d, e = R4_NODES.index(tgt), R4_NODES.index(src)
        fz = np.zeros((len(R4_NODES),) * 2, bool)
        fz[d, e] = True
        r_ = fit_discrete(Nn, start, stop, names=R4_NODES, periods=years, valid=Vn, beta=full.beta, fixed_zero=fz,
                          targets=[d])
        t = lr_test_boundary(full.loglik_by_target[d], r_.loglik_by_target[d])
        a, b = float(full.alpha[d, e]), float(full.alpha[e, d])
        sa, sb = float(full.se_alpha[d, e]), float(full.se_alpha[e, d])
        z = (a - b) / np.sqrt(sa ** 2 + sb ** 2) if np.isfinite(sa) and np.isfinite(sb) and sa + sb > 0 else float("nan")
        recs.append({"link": f"{src}->{tgt}", "alpha": a, "se": sa, "alpha_reverse": b, "lr": t["lr"], "lr_p": t["p_value"],
                     "asym_z": z, "asym_p": float(2 * stats.norm.sf(abs(z))) if np.isfinite(z) else float("nan")})
        tasks.append((d, e, Nn, Vn, years, start, stop, full.beta, rng.integers(int(0.05 * span), int(0.95 * span), R4_SHIFTS)))
    nulls = MD.pmap(_r4_daily_placebo, tasks)
    df = pd.DataFrame(recs)
    df["lr_p_holm"] = inference.holm(df.lr_p.to_numpy())
    df["placebo_q95"] = [float(np.quantile(nl, 0.95)) for nl in nulls]
    df["placebo_p"] = [float((1 + (np.array(nl) >= a).sum()) / (1 + len(nl))) for nl, a in zip(nulls, df.alpha)]
    df["directional"] = (df.lr_p_holm < 0.05) & (df.placebo_p < 0.05) & (df.asym_z > 0) & (df.asym_p < 0.05)
    off = ~np.eye(len(R4_NODES), dtype=bool)
    tr = rows["train"]
    net_tr = fit_discrete(Nn, *tr, names=R4_NODES, periods=years, valid=Vn)
    own_tr = fit_discrete(Nn, *tr, names=R4_NODES, periods=years, valid=Vn, fixed_zero=off)
    oos = {}
    for win in ("test", "fresh"):
        a, b = rows[win]
        dm = D._monthly(per_day_loglik(net_tr, Nn, a, b, years, Vn).sum(axis=1)
                        - per_day_loglik(own_tr, Nn, a, b, years, Vn).sum(axis=1), R.index[a:b])
        oos[win] = {"gain": float(dm.sum()), "t": Dg.newey_west_tstat(dm)["t"], "months": int(dm.size)}
    m = {"n_links": len(df), "n_significant_holm": int((df.lr_p_holm < 0.05).sum()),
         "n_beating_placebo": int((df.placebo_p < 0.05).sum()), "n_directional": int(df.directional.sum()),
         "oos_test_gain_network_vs_own": oos["test"]["gain"], "oos_test_t_network_vs_own": oos["test"]["t"],
         "oos_fresh_gain_network_vs_own": oos["fresh"]["gain"], "oos_fresh_t_network_vs_own": oos["fresh"]["t"],
         "spectral_radius": full.spectral_radius, "placebo_shifts": R4_SHIFTS}
    verdict = (f"Daily large moves (|r| > 2.5 sigma) of NVIDIA, AMD, TSMC and SMH, 2000-2024: {m['n_significant_holm']}/6 "
               f"TSMC links significant after Holm, {m['n_beating_placebo']}/6 beat a {R4_SHIFTS}-shift placebo, "
               f"{m['n_directional']}/6 directional. Cross links out of sample: 2013-2024 t = {oos['test']['t']:.2f}, "
               f"2025-2026 t = {oos['fresh']['t']:.2f}.")
    mat = pd.DataFrame(full.alpha, index=R4_NODES, columns=R4_NODES).reset_index().rename(columns={"index": "target"})
    export.write_experiment(
        "HMD-R4-TSM-DAILY", "TSMC in the daily network: NVIDIA, AMD, TSMC and SMH", "R4", "historical", False,
        ["yahoo_daily_returns"],
        {"preregistered": False, "nodes": R4_NODES, "event": "|r| > 2.5 sigma (EWMA 0.94, past data only)",
         "window": "2000-2024 (Yahoo adjusted closes; TSM is a NYSE-listed ADR, not in the CRSP S&P 500 panel)",
         "model": "4-dim discrete-time Hawkes, per-target decay, yearly baselines (as Q4-DAILY)",
         "rule": "Holm-significant LR (6 links) + placebo p < 0.05 + asymmetry Wald p < 0.05 in favour",
         "placebo": f"{R4_SHIFTS} circular shifts of the source, default_rng({R4_SEED})",
         "oos": "network vs own-excitation-only model, both trained 2000-2012"},
        m, verdict, notes=NOT_PREREGISTERED, tables={"links": df, "branching_matrix": mat},
        period="2000-2026", extra={"beta": full.beta.tolist(), "oos_network_vs_own": oos})
    return df
