"""Intraday studies on Nasdaq ITCH, 2019-12-30 (pre-registered Q1, Q2, Q3-secondary, Q4-intraday, Q5-BX and the
baseline / direction / alert analyses). Times are seconds since 09:30 ET; train = [0, 12600) (to 13:00),
test = [12600, 23400). Every experiment record states its exact protocol."""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from .. import diagnostics as Dg
from .. import export, inference
from .. import multivariate as M
from .. import univariate as U
from ..baseline import ConstantBaseline, PiecewiseBaseline
from ..causality import asymmetry_test, placebo_shift_test

ROOT = Path(__file__).resolve().parents[3]
PROC = ROOT / "data" / "processed"
DAY = 23400.0
SPLIT = 12600.0
BIN_EDGES = np.arange(0.0, DAY + 1, 1800.0)
BLOCKS_TEST = np.arange(SPLIT, DAY + 1, 300.0)
BLOCKS_DAY = np.arange(0.0, DAY + 1, 300.0)
SYMBOLS = ["NVDA", "AMD", "INTC", "MU", "AVGO", "QCOM", "TXN", "AMAT", "LRCX", "KLAC", "ADI", "MCHP", "NXPI",
           "MRVL", "XLNX", "TSM", "ASML", "SMH", "SOXX", "QQQ", "SPY", "AAPL", "MSFT"]
NETWORK = ["NVDA", "AMD", "INTC", "MU", "AVGO", "QCOM", "TXN", "AMAT", "LRCX", "KLAC", "ADI", "MCHP",
           "SMH", "SOXX", "QQQ", "SPY"]
MULTI_BETAS = [1000.0, 1000.0 / 30.0, 1.0, 1.0 / 30.0]          # 1 ms, 30 ms, 1 s, 30 s
POWER_LAW_NAMES = ("AMD", "NVDA", "MU", "INTC", "QCOM", "AMAT")  # the six busiest semiconductor names on 2019-12-30


def base_pw():
    return PiecewiseBaseline(BIN_EDGES)


def load_times(venue="nasdaq", kind="trades") -> dict[str, np.ndarray]:
    df = pd.read_parquet(PROC / f"itch_{venue}_{'trades' if kind == 'trades' else 'mid'}.parquet")
    return {s: np.sort(g.t.to_numpy()) for s, g in df.groupby("symbol")}


def _onesided(t):
    return float(stats.norm.sf(t)) if np.isfinite(t) else float("nan")


def _oos_models(t, train_fits: dict, T0=SPLIT, T1=DAY, blocks=BLOCKS_TEST):
    """Refit baselines on [T0, T1) with excitation frozen; return per-model block log-likelihoods and KS."""
    out = {}
    for name, f in train_fits.items():
        base = f.model.baseline
        m_test, ll = U.refit_baseline(f.model, t, T1, T0, baseline=base)
        bl = m_test.loglik_blocks(t, blocks)
        sc = t[(t >= T0) & (t < T1)]
        xi = Dg.rescaled_gaps(m_test.compensator(t, sc, T0))
        out[name] = {"ll": ll, "blocks": bl, "ks": Dg.ks_exponential(xi), "model": m_test}
    return out


def q1_series(t: np.ndarray, with_powerlaw: bool = False) -> dict:
    train = t[t < SPLIT]
    fits = {
        "P0": U.fit_poisson(train, SPLIT, baseline=ConstantBaseline()),
        "P1": U.fit_poisson(train, SPLIT, baseline=base_pw()),
        "H0": U.fit_hawkes(train, SPLIT, baseline=ConstantBaseline()),
        "H1": U.fit_hawkes(train, SPLIT, baseline=base_pw()),
        "HM": U.fit_hawkes(train, SPLIT, family="sum_exponential", shape={"betas": MULTI_BETAS}, baseline=base_pw()),
    }
    if with_powerlaw:
        fits["HP"] = U.fit_hawkes(train, SPLIT, family="power_law", baseline=base_pw())
    oos = _oos_models(t, fits)
    row = {"n_train": int(train.size), "n_test": int(((t >= SPLIT) & (t < DAY)).sum())}
    for k, f in fits.items():
        row[f"{k}_ll_train"] = f.loglik
        row[f"{k}_aic_train"] = f.aic
        row[f"{k}_ll_test"] = oos[k]["ll"]
        row[f"{k}_ks_test"] = oos[k]["ks"]["D"]
        if k.startswith("H"):
            row[f"{k}_branching"] = f.branching_ratio
    for k in ("H0", "H1"):
        row[f"{k}_beta"] = fits[k].kernel.beta
        row[f"{k}_mean_lag_s"] = 1.0 / fits[k].kernel.beta
        row[f"{k}_se_alpha"] = fits[k].se["theta"][0]
    row["HM_weights"] = fits["HM"].model.theta.tolist()
    if with_powerlaw:
        k = fits["HP"].kernel
        row["HP_c"], row["HP_theta"] = k.c, k.theta
    comps = {"H1_vs_P1": ("H1", "P1"), "H0_vs_P0": ("H0", "P0"), "HM_vs_P1": ("HM", "P1"), "HM_vs_H1": ("HM", "H1")}
    if with_powerlaw:
        comps["HP_vs_H1"] = ("HP", "H1")
    for name, (a, b) in comps.items():
        d = oos[a]["blocks"] - oos[b]["blocks"]
        nw = Dg.newey_west_tstat(d)
        row[f"{name}_gain_per_event"] = (oos[a]["ll"] - oos[b]["ll"]) / max(row["n_test"], 1)
        row[f"{name}_t"] = nw["t"]
        row[f"{name}_p"] = _onesided(nw["t"])
    return row


def run_q1(kind="trades"):
    times = load_times("nasdaq", kind)
    rows = []
    pl_names = set(POWER_LAW_NAMES)
    for s in SYMBOLS:
        print(f"  Q1 {kind} {s}", flush=True)
        r = q1_series(times[s], with_powerlaw=(kind == "trades" and s in pl_names))
        r["symbol"] = s
        rows.append(r)
    df = pd.DataFrame(rows)
    df["H1_vs_P1_p_holm"] = inference.holm(df.H1_vs_P1_p.to_numpy())
    df["H0_vs_P0_p_holm"] = inference.holm(df.H0_vs_P0_p.to_numpy())
    supported = int((df.H1_vs_P1_p_holm < 0.05).sum())
    metrics = {"n_series": len(df), "n_supported_H1_vs_P1": supported,
               "median_gain_per_event_H1_vs_P1": float(df.H1_vs_P1_gain_per_event.median()),
               "median_branching_H1": float(df.H1_branching.median()),
               "median_mean_lag_s_H1": float(df.H1_mean_lag_s.median()),
               "n_HM_beats_H1": int((df.HM_vs_H1_gain_per_event > 0).sum()),
               "median_ks_test_P1": float(df.P1_ks_test.median()), "median_ks_test_H1": float(df.H1_ks_test.median()),
               "median_ks_test_HM": float(df.HM_ks_test.median())}
    verdict = (f"Hawkes beats the same-baseline Poisson model out of sample for {supported}/{len(df)} "
               f"{'trade' if kind == 'trades' else 'mid-price'} series (Holm 5%).")
    table = df.drop(columns=["HM_weights"]).copy()
    table.insert(0, "symbol", table.pop("symbol"))
    export.write_experiment(
        f"HMD-Q1-ITCH-{'TRADES' if kind == 'trades' else 'MID'}",
        f"Hawkes vs Poisson out of sample: ITCH {'trade arrivals' if kind == 'trades' else 'mid-price changes'}",
        "Q1", "out_of_sample", True, [f"itch_nasdaq_{'trades' if kind == 'trades' else 'mid'}"],
        {"train": "09:30-13:00", "test": "13:00-16:00", "blocks": "5 minutes (36)", "baseline_bins": "30 minutes",
         "oos_protocol": "excitation frozen at training estimates; every model's baseline re-estimated on the test window",
         "multi_scale_decays_per_s": MULTI_BETAS},
        metrics, verdict, tables={"by_symbol": table}, period="2019-12-30",
        extra={"multi_scale_weights": {r["symbol"]: r["HM_weights"] for r in rows}})
    return df


def q2_symbol(t: np.ndarray, s: str) -> tuple[dict, list[dict]]:
    """Within-day stability for one symbol: H1 on the whole session vs separate fits on 13 half-hour windows."""
    pooled = U.fit_hawkes(t, DAY, baseline=base_pw())
    ll_sum = 0.0
    alphas, betas, windows = [], [], []
    for w in range(13):
        a, b = BIN_EDGES[w], BIN_EDGES[w + 1]
        f = U.fit_hawkes(t, b, a, baseline=ConstantBaseline(), history=t[t < a])
        ll_sum += f.loglik
        alphas.append(f.branching_ratio)
        betas.append(f.kernel.beta)
        windows.append({"symbol": s, "window": w, "start_s": a, "n": f.n_events, "branching": f.branching_ratio,
                        "se_branching": f.se["theta"][0], "beta": f.kernel.beta, "mu": float(f.model.mu[0])})
    lr = 2 * (ll_sum - pooled.loglik)
    alphas = np.array(alphas)
    row = {"symbol": s, "pooled_branching": pooled.branching_ratio, "pooled_beta": pooled.kernel.beta,
           "lr": lr, "df": 24, "p_value": float(stats.chi2.sf(max(lr, 0), 24)),
           "branching_min": alphas.min(), "branching_max": alphas.max(),
           "branching_cv": float(alphas.std(ddof=1) / alphas.mean()), "beta_min": min(betas), "beta_max": max(betas)}
    return row, windows


def run_q2():
    times = load_times("nasdaq", "trades")
    rows, windows = [], []
    for s in SYMBOLS:
        print(f"  Q2 {s}", flush=True)
        row, w = q2_symbol(times[s], s)
        rows.append(row)
        windows.extend(w)
    df = pd.DataFrame(rows)
    wdf = pd.DataFrame(windows)
    rej = int((df.p_value < 0.01).sum())
    all_pos = int((df.branching_min > 0.1).sum())
    metrics = {"n_series": len(df), "n_equality_rejected_1pct": rej, "n_min_branching_above_0p1": all_pos,
               "median_branching_cv": float(df.branching_cv.median()),
               "median_branching_range": float((df.branching_max - df.branching_min).median())}
    verdict = (f"Equal excitation parameters across the 13 half-hour windows rejected at 1% for {rej}/{len(df)} "
               f"symbols; the branching ratio stays above 0.1 in every window for {all_pos}/{len(df)}.")
    export.write_experiment("HMD-Q2-ITCH", "Stability of excitation parameters across the trading day", "Q2",
                            "historical", False, ["itch_nasdaq_trades"],
                            {"windows": "13 x 30 minutes, each conditioned on all earlier events",
                             "test": "LR of common (alpha, beta) with window-specific baselines, chi2(24)"},
                            metrics, verdict, tables={"by_symbol": df, "by_window": wdf}, period="2019-12-30")
    return df, wdf


def misspec_symbol(t: np.ndarray, s: str) -> list[dict]:
    """Branching ratio with a constant vs a 30-minute baseline, full day and training window."""
    rows = []
    for label, T1 in (("full_day", DAY), ("train", SPLIT)):
        tt = t[t < T1]
        h0 = U.fit_hawkes(tt, T1, baseline=ConstantBaseline())
        h1 = U.fit_hawkes(tt, T1, baseline=PiecewiseBaseline(BIN_EDGES[BIN_EDGES <= T1]))
        rows.append({"symbol": s, "window": label, "branching_const": h0.branching_ratio,
                     "branching_seasonal": h1.branching_ratio, "diff": h0.branching_ratio - h1.branching_ratio,
                     "ll_const": h0.loglik, "ll_seasonal": h1.loglik})
    return rows


def run_baseline_misspec():
    times = load_times("nasdaq", "trades")
    rows = []
    for s in SYMBOLS:
        rows.extend(misspec_symbol(times[s], s))
    df = pd.DataFrame(rows)
    out = {}
    for w in ("full_day", "train"):
        d = df[df.window == w]
        k = int((d["diff"] > 0).sum())
        out[f"{w}_n_const_higher"] = k
        out[f"{w}_sign_test_p"] = float(stats.binomtest(k, len(d), 0.5, alternative="greater").pvalue)
        out[f"{w}_median_diff"] = float(d["diff"].median())
    verdict = (f"A constant baseline gives a higher branching ratio than the 30-minute seasonal baseline for "
               f"{out['full_day_n_const_higher']}/{len(SYMBOLS)} symbols (full day; sign-test p = {out['full_day_sign_test_p']:.2g}).")
    export.write_experiment("HMD-X1-BASELINE", "Baseline misspecification and the branching ratio", "X1", "historical",
                            False, ["itch_nasdaq_trades"], {"models": "H0 (constant) vs H1 (30-minute bins)"}, out, verdict,
                            tables={"by_symbol": df}, period="2019-12-30")
    return df


def q3_symbol(t: np.ndarray, s: str, horizon=60.0, step=10.0) -> dict:
    """Next-`horizon` trade count from the frozen morning Hawkes model vs an EWMA of past counts."""
    train = t[t < SPLIT]
    h0 = U.fit_hawkes(train, SPLIT, baseline=ConstantBaseline())
    k = h0.kernel
    grid = np.arange(SPLIT, DAY - horizon + 1e-9, step)
    lam = h0.model.intensity(t, grid)
    mu = float(h0.model.mu[0])
    if k.alpha < 1:
        from ..forecast import expected_count_exp
        pred_h = expected_count_exp(lam, mu, k.alpha, k.beta, horizon)
    else:
        pred_h = lam * horizon
    realized = np.searchsorted(t, grid + horizon, side="left") - np.searchsorted(t, grid, side="right")
    # EWMA of past counts (half-life = horizon), using only events before each grid point
    hl = horizon
    from ..decay import decay_sums
    b = math.log(2) / hl
    pred_e = decay_sums(t, grid, b) * b * horizon       # exponentially weighted rate x horizon
    # training-window distribution of 60-s counts defines the burst threshold
    gtr = np.arange(0, SPLIT - horizon + 1e-9, step)
    ctr = np.searchsorted(t, gtr + horizon, side="left") - np.searchsorted(t, gtr, side="right")
    thr = np.quantile(ctr, 0.9)
    y = realized > thr
    from ..metrics import auc
    # exploratory (not pre-registered): the multi-scale kernel (1 ms ... 30 s), constant baseline, frozen
    hm = U.fit_hawkes(train, SPLIT, family="sum_exponential", shape={"betas": MULTI_BETAS}, baseline=ConstantBaseline())
    th = hm.model.theta
    if th.sum() < 1:
        from ..forecast import expected_count_sumexp
        m0 = hm.model.basis.sums(t, grid) * th[None, :]
        pred_m = expected_count_sumexp(float(hm.model.mu[0]), th, MULTI_BETAS, m0, horizon)
    else:
        pred_m = hm.model.intensity(t, grid) * horizon
    return {"symbol": s, "spearman_hawkes": stats.spearmanr(pred_h, realized).statistic,
            "spearman_ewma": stats.spearmanr(pred_e, realized).statistic,
            "spearman_multiscale": stats.spearmanr(pred_m, realized).statistic,
            "auc_hawkes": auc(y, pred_h), "auc_ewma": auc(y, pred_e), "auc_multiscale": auc(y, pred_m),
            "burst_rate": float(y.mean()), "threshold": float(thr), "h0_mean_lag_ms": 1000.0 / k.beta,
            "multiscale_weights": ";".join(f"{x:.3f}" for x in th)}


def run_q3_intraday(horizon=60.0, step=10.0):
    times = load_times("nasdaq", "trades")
    rows = [q3_symbol(times[s], s, horizon, step) for s in SYMBOLS]
    df = pd.DataFrame(rows)
    d = df.spearman_hawkes - df.spearman_ewma
    metrics = {"median_spearman_hawkes": float(df.spearman_hawkes.median()),
               "median_spearman_ewma": float(df.spearman_ewma.median()),
               "n_hawkes_better_spearman": int((d > 0).sum()),
               "median_auc_hawkes": float(df.auc_hawkes.median()), "median_auc_ewma": float(df.auc_ewma.median()),
               "n_hawkes_better_auc": int((df.auc_hawkes > df.auc_ewma).sum()),
               "median_spearman_multiscale": float(df.spearman_multiscale.median()),
               "median_auc_multiscale": float(df.auc_multiscale.median()),
               "n_multiscale_better_spearman": int((df.spearman_multiscale > df.spearman_ewma).sum())}
    verdict = (f"Next-60-second trade counts (pre-registered single-exponential Hawkes): rank correlation "
               f"{metrics['median_spearman_hawkes']:.2f} vs EWMA {metrics['median_spearman_ewma']:.2f} (median); the fitted "
               f"kernel forgets within milliseconds, so it cannot see minute-scale activity. Exploratory multi-scale kernel: "
               f"{metrics['median_spearman_multiscale']:.2f}, better than EWMA for {metrics['n_multiscale_better_spearman']}/{len(df)}.")
    export.write_experiment("HMD-Q3-ITCH", "Predicting the next minute's trading activity", "Q3", "out_of_sample", True,
                            ["itch_nasdaq_trades"],
                            {"model": "H0 fitted 09:30-13:00, frozen (fully out of sample)", "grid": f"{step:g} s",
                             "horizon": f"{horizon:g} s", "comparator": "EWMA of past counts, half-life 60 s",
                             "burst": "60-s count above the training 90th percentile"},
                            metrics, verdict, tables={"by_symbol": df}, period="2019-12-30 13:00-16:00")
    return df


def alerts_symbol(t: np.ndarray, s: str, threshold=3.0, horizon=300.0) -> dict:
    """Alert when the frozen morning intensity is `threshold` x its training mean; next-`horizon` activity lift."""
    train = t[t < SPLIT]
    h0 = U.fit_hawkes(train, SPLIT, baseline=ConstantBaseline())
    lam_bar = train.size / SPLIT
    grid = np.arange(SPLIT, DAY - horizon + 1e-9, 1.0)
    lam = h0.model.intensity(t, grid)
    flag = lam / lam_bar >= threshold
    nxt = np.searchsorted(t, grid + horizon, side="left") - np.searchsorted(t, grid, side="right")
    rate = nxt / horizon
    return {"symbol": s, "alert_share": float(flag.mean()),
            "next5_rate_alert": float(rate[flag].mean()) if flag.any() else float("nan"),
            "next5_rate_no_alert": float(rate[~flag].mean()),
            "lift": float(rate[flag].mean() / rate[~flag].mean()) if flag.any() else float("nan")}


def run_alerts_intraday(threshold=3.0, horizon=300.0):
    times = load_times("nasdaq", "trades")
    rows = [alerts_symbol(times[s], s, threshold, horizon) for s in SYMBOLS]
    df = pd.DataFrame(rows)
    metrics = {"median_alert_share": float(df.alert_share.median()), "median_lift": float(df.lift.median()),
               "n_lift_above_1": int((df.lift > 1).sum())}
    verdict = (f"When the frozen Hawkes intensity is 3x its training mean, the next 5 minutes carry {metrics['median_lift']:.2f}x "
               f"the activity of other moments (median over symbols; lift > 1 for {metrics['n_lift_above_1']}/{len(df)}).")
    export.write_experiment("HMD-X3-ALERTS-ITCH", "Event-intensity alert system: intraday", "X3", "out_of_sample", True,
                            ["itch_nasdaq_trades"], {"rule": "lambda(t) / training mean >= 3 (H0 frozen from the morning)",
                                                     "grid": "1 s", "outcome": "trade rate over the next 300 s"},
                            metrics, verdict, tables={"by_symbol": df}, period="2019-12-30 13:00-16:00")
    return df


def run_direction_intraday(p_enter=0.6, fee_per_share=0.003):
    """Two-type up/down Hawkes on mid-price changes: sign of the next change, and a taker rule net of costs."""
    mids = pd.read_parquet(PROC / "itch_nasdaq_mid.parquet")
    rows = [direction_symbol(mids[mids.symbol == s].sort_values("t"), s, p_enter, fee_per_share) for s in SYMBOLS]
    return _direction_record(pd.DataFrame(rows), p_enter)


def direction_symbol(g: pd.DataFrame, s: str, p_enter=0.6, fee_per_share=0.003) -> dict:
    """One symbol's mid-price changes (sorted by t): fit on the morning, call the next move in the afternoon."""
    from .. import linear
    from ..forecast import next_mark_probability_exp
    t = g.t.to_numpy()
    dirn = g.direction.to_numpy()
    up, dn = np.sort(t[dirn > 0]), np.sort(t[dirn < 0])
    fit = M.fit_multivariate([up, dn], SPLIT, baselines=ConstantBaseline(), decay="per_target")
    # refit baselines on the test window (pre-registered intraday rule), excitation frozen
    model = fit.model
    new_mu = []
    src = [up, dn]
    for d in range(2):
        sc = src[d][(src[d] >= SPLIT) & (src[d] < DAY)]
        Xoff = sum(model.bases[d].sums(src[e], sc) @ model.theta[d, e] for e in range(2))
        oexp = sum(float(model.bases[d].integrals(src[e], SPLIT, DAY) @ model.theta[d, e]) for e in range(2))
        lf = linear.maximize(np.ones((sc.size, 1)), np.array([DAY - SPLIT]), offset=Xoff, offset_exposure=oexp)
        new_mu.append(lf.theta)
    model = M.MultiHawkesModel(model.baselines, new_mu, model.bases, model.theta, ["up", "down"])
    test_idx = np.where((t >= SPLIT) & (t < DAY))[0]
    test_idx = test_idx[test_idx < t.size - 1]
    q = t[test_idx] + 1e-9                         # just after event i (its own jump included)
    lam = model.intensity([up, dn], q)
    mu_vec = np.array([float(model.mu[0][0]), float(model.mu[1][0])])
    p_up = next_mark_probability_exp(mu_vec, lam - mu_vec[None, :],
                                     [model.bases[0].beta, model.bases[1].beta])[:, 0]
    p_up_instant = lam[:, 0] / lam.sum(axis=1)
    nxt = dirn[test_idx + 1]
    hit_model = float(np.mean(np.where(p_up > 0.5, 1, -1) == nxt))
    hit_instant = float(np.mean(np.where(p_up_instant > 0.5, 1, -1) == nxt))
    hit_reverse = float(np.mean(-dirn[test_idx] == nxt))
    brier_model = float(np.mean((p_up - (nxt > 0)) ** 2))
    # taker strategy: buy at the ask (sell at the bid) right after event i, unwind at the next change
    mid = g.mid2.to_numpy() / 2.0 / 1e4
    spr = g.spread.to_numpy() / 1e4
    pos = np.where(p_up > p_enter, 1, np.where(p_up < 1 - p_enter, -1, 0))
    gross = pos * (mid[test_idx + 1] - mid[test_idx])
    cost = np.abs(pos) * (spr[test_idx] / 2 + spr[test_idx + 1] / 2 + 2 * fee_per_share)
    net = gross - cost
    traded = pos != 0
    nw = Dg.newey_west_tstat(net[traded]) if traded.sum() > 10 else {"t": float("nan"), "mean": float("nan")}
    return {"symbol": s, "n_test_changes": int(test_idx.size), "alpha_up_up": model.theta[0, 0].sum(),
            "alpha_up_from_down": model.theta[0, 1].sum(), "alpha_down_from_up": model.theta[1, 0].sum(),
            "alpha_down_down": model.theta[1, 1].sum(), "hit_rate_model": hit_model,
            "hit_rate_instant_ratio": hit_instant, "brier_model": brier_model,
            "hit_rate_reverse_last": hit_reverse, "n_trades": int(traded.sum()),
            "gross_per_trade_usd": float(gross[traded].mean()) if traded.any() else float("nan"),
            "net_per_trade_usd": float(net[traded].mean()) if traded.any() else float("nan"),
            "net_t": nw["t"], "median_spread_usd": float(np.median(spr))}


def _direction_record(df: pd.DataFrame, p_enter: float) -> pd.DataFrame:
    metrics = {"median_hit_rate_model": float(df.hit_rate_model.median()),
               "median_hit_rate_instant_ratio": float(df.hit_rate_instant_ratio.median()),
               "n_model_beats_reverse_rule": int((df.hit_rate_model > df.hit_rate_reverse_last).sum()),
               "median_hit_rate_reverse_last": float(df.hit_rate_reverse_last.median()),
               "n_net_positive_significant": int(((df.net_t > 1.645) & (df.net_per_trade_usd > 0)).sum()),
               "median_net_per_trade_usd": float(df.net_per_trade_usd.median()),
               "median_gross_per_trade_usd": float(df.gross_per_trade_usd.median())}
    verdict = (f"The up/down Hawkes model calls the next mid-price move correctly {metrics['median_hit_rate_model']:.0%} of the time "
               f"(median; 'reverse the last move' {metrics['median_hit_rate_reverse_last']:.0%}), but after crossing the spread "
               f"the taker rule loses money: median {metrics['median_net_per_trade_usd'] * 100:.2f} cents per share per trade; "
               f"{metrics['n_net_positive_significant']} symbols significantly positive.")
    export.write_experiment("HMD-X2-DIRECTION-ITCH", "Direction of the next mid-price move (up/down Hawkes)", "X2",
                            "backtest", True, ["itch_nasdaq_mid"],
                            {"model": "2-type exponential Hawkes, per-target decay, fitted 09:30-13:00",
                             "signal": "intensity ratio just after each mid-price change", "entry_threshold": p_enter,
                             "costs": "quoted half-spread at entry and exit + $0.003/share each side"},
                            metrics, verdict, tables={"by_symbol": df}, costs="half-spread each way + $0.003/share per side",
                            period="2019-12-30 13:00-16:00")
    return df


KEY_PAIRS = [("NVDA", "SMH"), ("NVDA", "QQQ"), ("AMD", "SMH"), ("SPY", "QQQ"), ("NVDA", "AMD")]
ETFS = ("SMH", "SOXX", "QQQ", "SPY")


def network_fit_and_lr(per: list[np.ndarray]) -> tuple:
    """16-node exponential Hawkes on one full session, and LR tests of every ETF -> stock and stock -> ETF link
    (Holm within the session)."""
    from ..causality import pairwise_lr_tests
    D = len(per)
    full = M.fit_multivariate(per, DAY, baselines=base_pw(), decay="per_target", names=NETWORK, n_grid=16)
    etf = [NETWORK.index(x) for x in ETFS]
    stocks = [i for i in range(D) if i not in etf]
    pairs = [(s_, e_) for e_ in etf for s_ in stocks] + [(e_, s_) for e_ in etf for s_ in stocks]
    lr = pairwise_lr_tests(per, DAY, full_fit=full, pairs=pairs, baselines=base_pw())
    lr_df = pd.DataFrame(lr)
    lr_df["target_name"] = [NETWORK[i] for i in lr_df.target]
    lr_df["source_name"] = [NETWORK[i] for i in lr_df.source]
    lr_df["direction"] = ["ETF->stock" if s_ in etf else "stock->ETF" for s_ in lr_df.source]
    lr_df["p_holm"] = inference.holm(lr_df.p_value.to_numpy())
    return full, lr_df


def run_q4_intraday(n_shifts=20):
    times = load_times("nasdaq", "trades")
    per = [times[s] for s in NETWORK]
    print("  Q4 intraday: full network fit and LR tests", flush=True)
    full, lr_df = network_fit_and_lr(per)
    G = full.model.branching_matrix
    se = np.sqrt(np.nansum(full.se_theta ** 2, axis=2))
    asym = []
    key_pairs = KEY_PAIRS
    rng = np.random.default_rng(20261128)
    for a, b in key_pairs:
        i, j = NETWORK.index(a), NETWORK.index(b)
        w = asymmetry_test(full, i, j)
        rec = {"a": a, "b": b, "alpha_a_from_b": w["alpha_de"], "alpha_b_from_a": w["alpha_ed"], "asym_z": w["z"],
               "asym_p": w["p_value"]}
        for (tgt, src, lab) in ((i, j, "a_from_b"), (j, i, "b_from_a")):
            print(f"  Q4 intraday placebo {NETWORK[tgt]} <- {NETWORK[src]}", flush=True)
            pt = placebo_shift_test([per[tgt], per[src]] + [], DAY, 0, 1, n_shifts=n_shifts, rng=rng,
                                    baselines=base_pw(), decay="per_target", n_grid=12)
            rec[f"placebo_obs_{lab}"] = pt["observed"]
            rec[f"placebo_q95_{lab}"] = pt["null_q95"]
            rec[f"placebo_p_{lab}"] = pt["p_value"]
        asym.append(rec)
    asym_df = pd.DataFrame(asym)
    mat = pd.DataFrame(G, index=NETWORK, columns=NETWORK)
    mat_se = pd.DataFrame(se, index=NETWORK, columns=NETWORK)
    sig = lr_df[lr_df.p_holm < 0.05]
    metrics = {"n_pairs_tested": len(lr_df), "n_significant_holm": len(sig),
               "n_sig_etf_to_stock": int((sig.direction == "ETF->stock").sum()),
               "n_sig_stock_to_etf": int((sig.direction == "stock->ETF").sum()),
               "spectral_radius": full.model.spectral_radius,
               "median_target_mean_lag_ms": float(np.median([1000.0 / b.beta for b in full.model.bases]))}
    verdict = (f"{len(sig)}/{len(lr_df)} ETF-stock trade-arrival links significant (Holm): "
               f"{metrics['n_sig_etf_to_stock']} ETF->stock, {metrics['n_sig_stock_to_etf']} stock->ETF; "
               f"see the placebo and asymmetry table for which links are directional.")
    tables = {"branching_matrix": mat.reset_index().rename(columns={"index": "target"}),
              "branching_se": mat_se.reset_index().rename(columns={"index": "target"}),
              "lr_tests": lr_df, "key_pairs": asym_df}
    export.write_experiment("HMD-Q4-ITCH", "Intraday contagion network of trade arrivals (semiconductors + ETFs)", "Q4",
                            "historical", False, ["itch_nasdaq_trades"],
                            {"nodes": NETWORK, "model": "16-dim exponential Hawkes, per-target decay, 30-minute baselines",
                             "window": "09:30-16:00", "placebo_shifts": n_shifts},
                            metrics, verdict, tables=tables, period="2019-12-30",
                            extra={"decays_per_s": [b.beta for b in full.model.bases], "mu": [m.tolist() for m in full.model.mu]})
    return full, lr_df, asym_df


def transfer_symbol(train_src: np.ndarray, tb: np.ndarray, s: str) -> tuple[dict, np.ndarray]:
    """Excitation fitted on `train_src`'s morning (09:30-13:00), frozen, scored on the full session `tb` (another
    venue or another day) with every model's baseline re-estimated there. Returns the row and the per-block
    H1 - P1 log-likelihood differences (78 five-minute blocks)."""
    train = train_src[train_src < SPLIT]
    fits = {"P1": U.fit_poisson(train, SPLIT, baseline=base_pw()), "H1": U.fit_hawkes(train, SPLIT, baseline=base_pw()),
            "P0": U.fit_poisson(train, SPLIT, baseline=ConstantBaseline()),
            "H0": U.fit_hawkes(train, SPLIT, baseline=ConstantBaseline())}
    oos = _oos_models(tb, fits, T0=0.0, T1=DAY, blocks=BLOCKS_DAY)
    d = oos["H1"]["blocks"] - oos["P1"]["blocks"]
    nw = Dg.newey_west_tstat(d)
    own = U.fit_hawkes(tb, DAY, baseline=base_pw())
    row = {"symbol": s, "n_bx": int(tb.size), "gain_per_event_H1_vs_P1": (oos["H1"]["ll"] - oos["P1"]["ll"]) / tb.size,
           "t_H1_vs_P1": nw["t"], "gain_per_event_H0_vs_P0": (oos["H0"]["ll"] - oos["P0"]["ll"]) / tb.size,
           "bx_branching": own.branching_ratio, "bx_branching_lo": own.branching_ratio - 1.96 * own.se["theta"][0],
           "bx_branching_hi": own.branching_ratio + 1.96 * own.se["theta"][0],
           "nq_branching": fits["H1"].branching_ratio}
    return row, d


def run_q5_bx():
    nq = load_times("nasdaq", "trades")
    bx = load_times("bx", "trades")
    rows = []
    blocks_total = None
    for s in SYMBOLS:
        tb = bx.get(s, np.array([]))
        if tb.size < 100:
            continue
        row, d = transfer_symbol(nq[s], tb, s)
        blocks_total = d if blocks_total is None else blocks_total + d
        rows.append(row)
    df = pd.DataFrame(rows)
    pooled = Dg.newey_west_tstat(blocks_total)
    share = float((df.gain_per_event_H1_vs_P1 > 0).mean())
    supported = share >= 0.8 and pooled["t"] > 2
    metrics = {"n_series": len(df), "share_positive_gain": share, "pooled_nw_t": pooled["t"],
               "median_bx_branching": float(df.bx_branching.median()), "supported": bool(supported)}
    verdict = (f"Excitation estimated on Nasdaq's morning improves the out-of-sample fit on BX (a different venue) for "
               f"{share:.0%} of symbols, pooled t = {pooled['t']:.1f}: {'supported' if supported else 'not supported'} "
               f"under the pre-registered rule.")
    export.write_experiment("HMD-Q5-ITCH-BX", "Does trade clustering survive on another venue (Nasdaq BX)?", "Q5",
                            "out_of_sample", True, ["itch_nasdaq_trades", "itch_bx_trades"],
                            {"train": "Nasdaq 09:30-13:00", "test": "BX 09:30-16:00 (full day, never used for fitting)",
                             "oos_protocol": "excitation frozen, baselines re-estimated on BX", "blocks": "5 minutes (78)",
                             "min_events": 100},
                            metrics, verdict, tables={"by_symbol": df}, period="2019-12-30")
    return df
