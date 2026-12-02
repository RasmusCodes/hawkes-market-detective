"""Validation studies where the right answer is known (all synthetic, seeded)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .. import export
from .. import multivariate as M
from .. import simulate
from .. import univariate as U
from ..baseline import ConstantBaseline, PiecewiseBaseline
from ..discrete import cooccurrence, fit_discrete
from ..kernels import ExpKernel


def recovery_and_coverage(n_rep=100, seed=1):
    rng = np.random.default_rng(seed)
    truth = {"mu": 0.5, "alpha": 0.6, "beta": 2.0}
    rows = []
    for r in range(n_rep):
        s = simulate.simulate_hawkes_branching(truth["mu"], ExpKernel(truth["alpha"], truth["beta"]), 2000.0, rng, burn_in=100)
        f = U.fit_hawkes(s.times, 2000.0)
        est = {"mu": float(f.model.mu[0]), "alpha": f.kernel.alpha, "beta": f.kernel.beta}
        se = {"mu": f.se["mu"][0], "alpha": f.se["theta"][0], "beta": f.se["beta"]}
        rows.append({"rep": r, "n": s.times.size, **{f"{k}_hat": v for k, v in est.items()},
                     **{f"{k}_se": v for k, v in se.items()},
                     **{f"{k}_covered": abs(est[k] - truth[k]) <= 1.96 * se[k] for k in truth}})
    df = pd.DataFrame(rows)
    m = {f"{k}_coverage": float(df[f"{k}_covered"].mean()) for k in truth}
    m |= {f"{k}_bias": float(df[f"{k}_hat"].mean() - truth[k]) for k in truth}
    m |= {f"{k}_mean_se": float(df[f"{k}_se"].mean()) for k in truth}
    m["mean_events"] = float(df.n.mean())
    verdict = (f"Nominal 95% intervals cover the truth {m['alpha_coverage']:.0%} (alpha), {m['beta_coverage']:.0%} (beta) and "
               f"{m['mu_coverage']:.0%} (mu) of the time over {n_rep} simulated paths of ~{m['mean_events']:.0f} events.")
    export.write_experiment("HMD-S1-RECOVERY", "Parameter recovery and interval coverage (synthetic)", "S1", "synthetic", False,
                            [], {"truth": truth, "T": 2000.0, "replications": n_rep, "estimator": "profile MLE, observed-information SEs"},
                            m, verdict, tables={"replications": df}, synthetic=True)
    return df


def baseline_misspecification(n_rep=30, seed=2):
    rng = np.random.default_rng(seed)
    day = 23400.0
    edges = np.arange(0, day + 1, 1800.0)

    def rate(t):  # U-shaped intraday activity, no excitation
        x = t / day - 0.5
        return 0.4 + 6.0 * x * x

    rows = []
    for r in range(n_rep):
        for true_alpha in (0.0, 0.3):
            if true_alpha == 0:
                t = simulate.simulate_inhomogeneous(rate, rate(0.0), day, rng)
            else:
                t = simulate.simulate_hawkes_branching(1.0, ExpKernel(true_alpha, 2.0), day, rng,
                                                       baseline_fn=lambda s: 0.7 * rate(s), baseline_max=0.7 * rate(0.0)).times
            h0 = U.fit_hawkes(t, day, baseline=ConstantBaseline())
            h1 = U.fit_hawkes(t, day, baseline=PiecewiseBaseline(edges))
            rows.append({"rep": r, "true_alpha": true_alpha, "n": t.size, "alpha_constant_baseline": h0.branching_ratio,
                         "alpha_seasonal_baseline": h1.branching_ratio})
    df = pd.DataFrame(rows)
    g = df.groupby("true_alpha")[["alpha_constant_baseline", "alpha_seasonal_baseline"]].mean()
    m = {"no_excitation_alpha_constant": float(g.loc[0.0, "alpha_constant_baseline"]),
         "no_excitation_alpha_seasonal": float(g.loc[0.0, "alpha_seasonal_baseline"]),
         "true0p3_alpha_constant": float(g.loc[0.3, "alpha_constant_baseline"]),
         "true0p3_alpha_seasonal": float(g.loc[0.3, "alpha_seasonal_baseline"])}
    verdict = (f"With no excitation at all, a constant baseline 'finds' a branching ratio of {m['no_excitation_alpha_constant']:.2f}; "
               f"30-minute baselines give {m['no_excitation_alpha_seasonal']:.2f}. With a true 0.3: {m['true0p3_alpha_constant']:.2f} vs "
               f"{m['true0p3_alpha_seasonal']:.2f}.")
    export.write_experiment("HMD-S2-BASELINE", "Seasonality masquerading as self-excitation (synthetic)", "S2", "synthetic", False,
                            [], {"rate": "0.4 + 6 (t/T - 0.5)^2 events/s over a 6.5-hour day", "replications": n_rep},
                            m, verdict, tables={"replications": df}, synthetic=True)
    return df


def ties_and_common_shocks(seed=3, days=8000):
    rng = np.random.default_rng(seed)
    common = rng.random(days) < 0.02
    a = (rng.random(days) < 0.03) | common
    b = (rng.random(days) < 0.03) | common
    N = np.column_stack([a, b]).astype(float)
    disc = fit_discrete(N)
    co = cooccurrence(N, disc.intensity(N))
    # continuous-time model on the same days with uniform jitter inside each day
    ta = np.sort(np.where(a)[0] + rng.random(int(a.sum())))
    tb = np.sort(np.where(b)[0] + rng.random(int(b.sum())))
    cont = M.fit_multivariate([ta, tb], float(days), decay="per_target")
    G = cont.model.branching_matrix
    m = {"discrete_alpha_ab": float(disc.alpha[0, 1]), "discrete_alpha_ba": float(disc.alpha[1, 0]),
         "cooccurrence_ratio": float(np.array(co["ratio"])[0, 1]),
         "continuous_jitter_alpha_ab": float(G[0, 1]), "continuous_jitter_alpha_ba": float(G[1, 0])}
    verdict = (f"Two series linked only by same-day common shocks: the discrete-time model finds lagged excitation "
               f"{m['discrete_alpha_ab']:.3f}/{m['discrete_alpha_ba']:.3f} and a co-occurrence ratio of {m['cooccurrence_ratio']:.1f}; "
               f"a continuous-time model on jittered timestamps reports spurious cross-excitation {m['continuous_jitter_alpha_ab']:.2f}/"
               f"{m['continuous_jitter_alpha_ba']:.2f}.")
    export.write_experiment("HMD-S3-TIES", "Same-day common shocks look like contagion in continuous time (synthetic)", "S3",
                            "synthetic", False, [], {"days": days, "common_shock_prob": 0.02, "idiosyncratic_prob": 0.03},
                            m, verdict, synthetic=True)
    return m


def run_all():
    recovery_and_coverage()
    baseline_misspecification()
    ties_and_common_shocks()
