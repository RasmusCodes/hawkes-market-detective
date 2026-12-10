"""Export derived data for the research terminal (web/data/*.json) and copy the experiment records for download.

Only derived quantities leave the machine: fitted parameters, test statistics, matrices, per-second and per-bin
aggregates of exchange data, weekly/monthly counts of open SEC data. Run after scripts/run_research.py.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hawkes_detective import MODEL_VERSION  # noqa: E402
from hawkes_detective import univariate as U  # noqa: E402
from hawkes_detective.baseline import ConstantBaseline, PiecewiseBaseline  # noqa: E402
from hawkes_detective.data.provenance import utc_now  # noqa: E402
from hawkes_detective.export import _clean  # noqa: E402

WEB = ROOT / "web" / "data"
RES = ROOT / "results" / "experiments"
PROC = ROOT / "data" / "processed"


def write(name, obj, sources):
    """Write web/data/<name>; idempotent: if only generated_utc would change, the file is left as it is."""
    obj = json.loads(json.dumps(_clean({"generated_utc": utc_now(), "model_version": MODEL_VERSION,
                                        "source_experiments": sources, **obj})))
    path = WEB / name
    if path.exists():
        old = json.loads(path.read_text(encoding="utf-8"))
        if {k: v for k, v in old.items() if k != "generated_utc"} == {k: v for k, v in obj.items() if k != "generated_utc"}:
            print("unchanged", name)
            return
    path.write_text(json.dumps(obj, separators=(",", ":")), encoding="utf-8", newline="\n")
    print("wrote", name, path.stat().st_size, "bytes")


def rec(eid):
    return json.loads((RES / eid / "result.json").read_text(encoding="utf-8"))


def tab(eid, name):
    return pd.read_csv(RES / eid / f"{name}.csv")


def records(df):
    return json.loads(df.to_json(orient="records"))


def export_overview():
    idx = json.loads((ROOT / "results" / "index.json").read_text(encoding="utf-8"))
    pj = json.loads((ROOT / "project.json").read_text(encoding="utf-8"))
    write("overview.json", {"project": pj, "experiments": idx["experiments"]}, ["all"])


def export_itch():
    q1 = tab("HMD-Q1-ITCH-TRADES", "by_symbol")
    q1m = tab("HMD-Q1-ITCH-MID", "by_symbol")
    q2w = tab("HMD-Q2-ITCH", "by_window")
    q2 = tab("HMD-Q2-ITCH", "by_symbol")
    bx = tab("HMD-Q5-ITCH-BX", "by_symbol")
    x1 = tab("HMD-X1-BASELINE", "by_symbol")
    q3 = tab("HMD-Q3-ITCH", "by_symbol")
    x2 = tab("HMD-X2-DIRECTION-ITCH", "by_symbol")
    x3 = tab("HMD-X3-ALERTS-ITCH", "by_symbol")
    out = {"trades": records(q1.drop(columns=[c for c in q1.columns if c.endswith("_aic_train")])),
           "mid": records(q1m[["symbol", "n_train", "n_test", "H1_branching", "H1_mean_lag_s", "H1_vs_P1_gain_per_event",
                               "H1_vs_P1_t", "HM_branching", "HM_vs_H1_gain_per_event", "P1_ks_test", "H1_ks_test"]]),
           "stability_windows": records(q2w), "stability": records(q2), "bx": records(bx), "baseline": records(x1),
           "forecast": records(q3), "direction": records(x2), "alerts": records(x3),
           "multi_scale_weights": rec("HMD-Q1-ITCH-TRADES").get("extra", {}).get("multi_scale_weights", {})}
    # per-second aggregates and model-implied expected counts for a 10-minute window (derived, aggregated)
    tr = pd.read_parquet(PROC / "itch_nasdaq_trades.parquet") if (PROC / "itch_nasdaq_trades.parquet").exists() else None
    if tr is not None:
        win0, win1 = 12600.0, 13200.0
        edges = np.arange(win0, win1 + 1e-9, 1.0)
        snaps = {}
        profile = {}
        bins = np.arange(0, 23400 + 1, 1800.0)
        for s in ["NVDA", "AMD", "MU", "INTC", "SMH", "QQQ", "SPY", "AAPL"]:
            t = np.sort(tr[tr.symbol == s].t.to_numpy())
            train = t[t < 12600.0]
            h1 = U.fit_hawkes(train, 12600.0, baseline=PiecewiseBaseline(bins[bins <= 12600.0]))
            m1, _ = U.refit_baseline(h1.model, t, 23400.0, 12600.0, baseline=PiecewiseBaseline(bins))
            p1 = U.fit_poisson(t[(t >= 12600) & (t < 23400)], 23400.0, 12600.0, baseline=PiecewiseBaseline(bins))
            cnt = np.histogram(t, edges)[0]
            exp_h = np.diff(m1.compensator(t, edges, win0))
            exp_p = np.diff(p1.model.compensator(t, edges, win0))
            snaps[s] = {"t0": win0, "counts": cnt.tolist(), "expected_hawkes": np.round(exp_h, 4).tolist(),
                        "expected_poisson": np.round(exp_p, 4).tolist(),
                        "branching": h1.branching_ratio, "beta": h1.kernel.beta, "mu_test": m1.mu.tolist()}
            profile[s] = np.histogram(t, bins)[0].tolist()
        out["snapshots"] = snaps
        out["intraday_profile"] = {"bin_edges_s": bins.tolist(), "counts": profile}
    write("itch.json", out, ["HMD-Q1-ITCH-TRADES", "HMD-Q1-ITCH-MID", "HMD-Q2-ITCH", "HMD-Q3-ITCH", "HMD-Q5-ITCH-BX",
                             "HMD-X1-BASELINE", "HMD-X2-DIRECTION-ITCH", "HMD-X3-ALERTS-ITCH"])


def _matrix(df, key):
    names = df[key].tolist()
    return {"names": names, "values": df.drop(columns=[key]).to_numpy().tolist()}


def export_networks():
    r = rec("HMD-Q4-ITCH")
    out = {"itch": {"matrix": _matrix(tab("HMD-Q4-ITCH", "branching_matrix"), "target"),
                    "se": _matrix(tab("HMD-Q4-ITCH", "branching_se"), "target"),
                    "lr": records(tab("HMD-Q4-ITCH", "lr_tests")), "pairs": records(tab("HMD-Q4-ITCH", "key_pairs")),
                    "decays_per_s": r.get("extra", {}).get("decays_per_s"), "metrics": r["metrics"]},
           "daily": {"matrix": _matrix(tab("HMD-Q4-DAILY", "branching_matrix"), "target"),
                     "cooccurrence": _matrix(tab("HMD-Q4-DAILY", "cooccurrence_ratio"), "series"),
                     "lr": records(tab("HMD-Q4-DAILY", "lr_tests")), "placebo": records(tab("HMD-Q4-DAILY", "nvda_placebo")),
                     "metrics": rec("HMD-Q4-DAILY")["metrics"]},
           "credit": {"matrix": _matrix(tab("HMD-X4-CREDIT", "sector_matrix"), "target"),
                      "lr": records(tab("HMD-X4-CREDIT", "sector_lr_tests"))}}
    write("networks.json", out, ["HMD-Q4-ITCH", "HMD-Q4-DAILY", "HMD-X4-CREDIT"])


def export_daily():
    out = {"q1": records(tab("HMD-Q1-DAILY", "by_series")), "q2": records(tab("HMD-Q2-DAILY", "by_series")),
           "q2_windows": records(tab("HMD-Q2-DAILY", "by_window")), "q3": records(tab("HMD-Q3-DAILY", "by_stock")),
           "q5": records(tab("HMD-Q5-DAILY", "by_series")), "alerts": records(tab("HMD-X3-ALERTS-DAILY", "pooled")),
           "alerts_by_stock": records(tab("HMD-X3-ALERTS-DAILY", "by_stock")),
           "direction": records(tab("HMD-X2-DIRECTION-DAILY", "by_stock"))}
    # derived event-intensity path for NVDA large moves (monthly event counts + monthly mean model intensity)
    try:
        from hawkes_detective.discrete import fit_discrete
        from hawkes_detective.research.daily_studies import panel
        R, N, valid, years, rows = panel()
        months = pd.Series(1, index=R.index).groupby([R.index.year, R.index.month]).size().index
        paths = {}
        for name in ["NVDA", "AMD", "MKT", "SEMI"]:
            d = list(N.columns).index(name)
            f = fit_discrete(N[[name]].to_numpy(), *rows["train"], valid=valid[[name]].to_numpy())
            lam = pd.Series(f.intensity(N[[name]].to_numpy())[:, 0], index=R.index).where(valid[name])
            ev = N[name].where(valid[name])
            g = pd.DataFrame({"events": ev, "lam": lam}).loc["2000":].groupby([lambda x: x.year, lambda x: x.month])
            paths[name] = {"month": [f"{a}-{b:02d}" for a, b in g.size().index], "events": g.events.sum().tolist(),
                           "expected": np.round(g.lam.sum().to_numpy(), 3).tolist()}
        out["monthly_paths"] = paths
    except Exception as e:  # data not built locally
        print("daily paths skipped:", e)
    write("daily.json", out, ["HMD-Q1-DAILY", "HMD-Q2-DAILY", "HMD-Q3-DAILY", "HMD-Q5-DAILY", "HMD-X2-DIRECTION-DAILY",
                              "HMD-X3-ALERTS-DAILY"])


def export_edgar():
    out = {"news": records(tab("HMD-X4-NEWS", "comparison")), "credit": records(tab("HMD-X4-CREDIT", "comparison")),
           "credit_by_year": records(tab("HMD-X4-CREDIT", "filings_by_year")),
           "earnings_moves": records(tab("HMD-X4-EARNINGS-MOVES", "by_stock"))}
    if (PROC / "edgar_bankruptcy_8k.parquet").exists():
        bk = pd.read_parquet(PROC / "edgar_bankruptcy_8k.parquet")
        m = bk.groupby(bk.file_date.dt.to_period("M")).size()
        out["bankruptcy_monthly"] = {"month": [str(p) for p in m.index], "count": m.tolist()}
        er = pd.read_parquet(PROC / "edgar_earnings_releases.parquet")
        et = er.release_utc.dt.tz_convert("America/New_York").dt.tz_localize(None)
        w = et.dt.to_period("W").value_counts().sort_index()
        out["earnings_weekly"] = {"week": [str(p.start_time.date()) for p in w.index], "count": w.tolist()}
    write("edgar.json", out, ["HMD-X4-NEWS", "HMD-X4-CREDIT", "HMD-X4-EARNINGS-MOVES"])


def export_synthetic():
    s1 = rec("HMD-S1-RECOVERY")
    s2 = tab("HMD-S2-BASELINE", "replications")
    write("synthetic.json", {"s1": s1["metrics"], "s1_truth": s1["parameters"]["truth"],
                             "s1_reps": records(tab("HMD-S1-RECOVERY", "replications")[["alpha_hat", "beta_hat", "mu_hat", "alpha_se", "beta_se", "mu_se"]]),
                             "s2": records(s2), "s3": rec("HMD-S3-TIES")["metrics"]},
          ["HMD-S1-RECOVERY", "HMD-S2-BASELINE", "HMD-S3-TIES"])


def export_golden():
    """Parity vectors for the JavaScript engine (web/test): same events -> same numbers as Python."""
    from hawkes_detective import decay, diagnostics, simulate
    from hawkes_detective.kernels import ExpKernel, PowerLawKernel
    rng = np.random.default_rng(20261128)
    t = simulate.simulate_hawkes_branching(0.5, ExpKernel(0.6, 2.0), 300.0, rng, burn_in=50).times
    T = 300.0
    m = U.HawkesModel.from_kernel(0.5, ExpKernel(0.6, 2.0))
    grid = np.linspace(0, T, 101)
    f = U.fit_hawkes(t, T)
    fp = U.fit_poisson(t, T)
    xi = diagnostics.rescaled_gaps(f.model.compensator(t, t))
    pl = U.HawkesModel.from_kernel(0.5, PowerLawKernel(0.5, 0.3, 1.2))
    out = {"events": t.tolist(), "T": T, "mu": 0.5, "alpha": 0.6, "beta": 2.0,
           "decay_sums_beta2": decay.decay_sums(t, t, 2.0).tolist(),
           "loglik_true": U.loglik_exp(t, T, 0.5, 0.6, 2.0), "intensity_grid": grid.tolist(),
           "intensity_true": m.intensity(t, grid).tolist(), "compensator_true": m.compensator(t, grid).tolist(),
           "powerlaw": {"c": 0.3, "theta": 1.2, "alpha": 0.5, "intensity": pl.intensity(t, grid).tolist(),
                        "loglik": pl.loglik(t, T)},
           "fit": {"mu": float(f.model.mu[0]), "alpha": f.kernel.alpha, "beta": f.kernel.beta, "loglik": f.loglik},
           "poisson_loglik": fp.loglik, "ks_D_fit": diagnostics.ks_exponential(xi)["D"]}
    write("golden.json", out, ["synthetic"])


def copy_results():
    """Mirror results/ (JSON + CSV) into web/data/results for download; only changed files are rewritten."""
    src, dst = ROOT / "results", WEB / "results"
    wanted = {p.relative_to(src) for p in src.rglob("*") if p.is_file() and p.suffix in (".json", ".csv")}
    if dst.exists():
        for p in dst.rglob("*"):
            if p.is_file() and p.relative_to(dst) not in wanted:
                p.unlink()
    n = 0
    for rel in sorted(wanted):
        s, q = src / rel, dst / rel
        if not q.exists() or q.read_bytes() != s.read_bytes():
            q.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(s, q)
            n += 1
    print(f"results mirror: {n} of {len(wanted)} files updated")


def main():
    WEB.mkdir(parents=True, exist_ok=True)
    for f in (export_overview, export_itch, export_networks, export_daily, export_edgar, export_synthetic, export_golden,
              copy_results):
        f()


if __name__ == "__main__":
    main()
