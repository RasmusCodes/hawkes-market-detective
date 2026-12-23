"""Tutorial figures: intermediate calculations, not just final outputs (docs/figures/*.png).

Synthetic figures are reproducible from the seeds below. Real-data figures (ITCH, CRSP, EDGAR) show derived
quantities only (fitted intensities, estimates, ratios) and are skipped when the data are not built locally.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hawkes_detective import decay, diagnostics, simulate  # noqa: E402
from hawkes_detective import univariate as U  # noqa: E402
from hawkes_detective.basis import PowerLawLaplace  # noqa: E402
from hawkes_detective.kernels import ExpKernel, HistogramKernel, PowerLawKernel, SumExpKernel  # noqa: E402

OUT = ROOT / "docs" / "figures"
OUT.mkdir(parents=True, exist_ok=True)
plt.rcParams.update({"figure.dpi": 110, "font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.titlesize": 10, "axes.titleweight": "bold", "legend.frameon": False})
INK, ACC, ACC2, GREY, RED = "#1a1a18", "#14594b", "#b4690e", "#8f8c84", "#b42318"


def save(fig, name):
    fig.tight_layout()
    fig.savefig(OUT / name, bbox_inches="tight")
    plt.close(fig)
    print("wrote", name)


def fig_poisson():
    rng = np.random.default_rng(1)
    mu, T = 2.0, 30.0
    t = simulate.simulate_poisson(mu, T, rng)
    fig, ax = plt.subplots(1, 3, figsize=(10, 2.8))
    ax[0].step(np.concatenate([[0], t]), np.arange(t.size + 1), where="post", color=ACC, label="N(t)")
    ax[0].plot([0, T], [0, mu * T], color=GREY, ls="--", label="mu t")
    ax[0].plot(t, np.zeros_like(t) - 2, "|", color=INK, ms=8)
    ax[0].set(title="Counting process", xlabel="time", ylabel="events")
    ax[0].legend()
    big = simulate.simulate_poisson(mu, 5000.0, rng)
    g = np.diff(big)
    ax[1].hist(g, bins=60, density=True, color=ACC, alpha=0.6, label="inter-arrival gaps")
    x = np.linspace(0, g.max(), 200)
    ax[1].plot(x, mu * np.exp(-mu * x), color=RED, label="mu exp(-mu x)")
    ax[1].set(title="Gaps are exponential", xlabel="gap")
    ax[1].legend()
    counts = np.histogram(big, bins=np.arange(0, 5001, 5.0))[0]
    vals, freq = np.unique(counts, return_counts=True)
    from scipy import stats
    ax[2].bar(vals, freq / freq.sum(), color=ACC, alpha=0.6, label="counts per 5 units")
    ax[2].plot(vals, stats.poisson.pmf(vals, mu * 5), "o", color=RED, ms=3, label="Poisson(mu * 5)")
    ax[2].set(title=f"Counts: var/mean = {counts.var() / counts.mean():.2f}", xlabel="count")
    ax[2].legend()
    save(fig, "01_poisson.png")


def fig_thinning():
    rng = np.random.default_rng(2)
    rate = lambda s: 1.0 + 0.9 * np.sin(2 * np.pi * s / 10)
    kept, tr = simulate.simulate_inhomogeneous(rate, 1.9, 20.0, rng, return_trace=True)
    fig, ax = plt.subplots(figsize=(10, 2.6))
    s = np.linspace(0, 20, 500)
    ax.plot(s, rate(s), color=ACC, label="lambda(t)")
    ax.axhline(1.9, color=GREY, ls="--", label="lambda_max (proposal rate)")
    y = tr["u"] * tr["lam_max"]
    ax.scatter(tr["candidates"][tr["accepted"]], y[tr["accepted"]], s=14, color=ACC, label="accepted (u * lam_max < lambda)")
    ax.scatter(tr["candidates"][~tr["accepted"]], y[~tr["accepted"]], s=14, facecolors="none", edgecolors=RED, label="rejected")
    ax.plot(kept, np.zeros_like(kept) - 0.1, "|", color=INK, ms=10)
    ax.set(title="Lewis-Shedler thinning: propose at lambda_max, keep with probability lambda(t)/lambda_max", xlabel="time")
    ax.legend(ncol=4, loc="upper center", bbox_to_anchor=(0.5, -0.25))
    save(fig, "02_thinning.png")


def fig_intensity_and_recursion():
    rng = np.random.default_rng(3)
    k = ExpKernel(0.7, 1.5)
    t = simulate.simulate_hawkes_branching(0.4, k, 25.0, rng).times
    m = U.HawkesModel.from_kernel(0.4, k)
    s = np.linspace(0, 25, 2000)
    lam = m.intensity(t, s)
    comp = m.compensator(t, s)
    fig, ax = plt.subplots(3, 1, figsize=(10, 6.2), sharex=True, gridspec_kw={"height_ratios": [2, 1.2, 1]})
    ax[0].plot(s, lam, color=ACC, lw=1.2, label="lambda(t) = mu + sum alpha beta e^{-beta (t - t_j)}")
    ax[0].axhline(0.4, color=GREY, ls="--", label="baseline mu")
    ax[0].axhline(0.4 / 0.3, color=ACC2, ls=":", label="stationary mean mu / (1 - alpha)")
    ax[0].plot(t, np.zeros_like(t), "|", color=INK, ms=12)
    ax[0].set(title="Conditional intensity of an exponential Hawkes process (alpha = 0.7, beta = 1.5)")
    ax[0].legend(loc="upper left", ncol=3)
    # recursion: A_i built step by step
    A = decay.decay_sums_loop(t, k.beta)
    ax[1].bar(t, A, width=0.15, color=ACC2, label="A_i = e^{-beta dt} (1 + A_{i-1})")
    ax[1].plot(t, np.exp(-k.beta * np.diff(np.concatenate([[t[0]], t]))), "k.", ms=3, label="decay factor e^{-beta dt}")
    ax[1].set(title="The O(n) recursion: each event's excitation sum from the previous one")
    ax[1].legend(loc="upper left", ncol=2)
    ax[2].plot(s, comp, color=ACC, label="compensator Lambda(t)")
    ax[2].step(np.concatenate([[0], t]), np.arange(t.size + 1), where="post", color=INK, lw=0.8, label="N(t)")
    ax[2].set(title="Compensator tracks the counting process", xlabel="time")
    ax[2].legend(loc="upper left")
    save(fig, "03_intensity_recursion.png")


def fig_branching():
    rng = np.random.default_rng(4)
    s = simulate.simulate_hawkes_branching(0.15, ExpKernel(0.75, 1.0), 60.0, rng)
    cid = s.cluster_id
    fig, ax = plt.subplots(figsize=(10, 3.2))
    colors = plt.cm.tab10(np.arange(10))
    for i in range(s.times.size):
        c = colors[cid[i] % 10]
        ax.scatter(s.times[i], s.generation[i], color=c, s=18, zorder=3)
        if s.parent[i] >= 0:
            p = s.parent[i]
            ax.plot([s.times[p], s.times[i]], [s.generation[p], s.generation[i]], color=c, lw=0.8)
    ax.set(title=f"Branching (cluster) structure: {int((s.parent < 0).sum())} immigrants, {s.times.size} events; "
                 f"expected cluster size 1/(1 - n) = 4", xlabel="time", ylabel="generation")
    save(fig, "04_branching.png")


def fig_kernels_and_laplace():
    x = np.logspace(-3, 3, 400)
    ks = {"exponential (beta = 1)": ExpKernel(1, 1.0), "power law (c = 0.05, theta = 0.4)": PowerLawKernel(1, 0.05, 0.4),
          "sum of exps (1 ms ... 30 s)": SumExpKernel(1, [0.4, 0.3, 0.2, 0.1], [1000, 33.3, 1, 1 / 30]),
          "histogram": HistogramKernel(1, [0, 0.01, 0.1, 1, 10, 100], [0.3, 0.3, 0.2, 0.15, 0.05])}
    fig, ax = plt.subplots(1, 2, figsize=(10, 3.2))
    for (name, k), col in zip(ks.items(), [ACC, ACC2, RED, GREY]):
        ax[0].loglog(x, np.maximum(k.density(x), 1e-12), label=name, color=col)
    ax[0].set(title="Kernel densities f(t) (each integrates to 1)", xlabel="lag t", ylim=(1e-7, 1e4))
    ax[0].legend()
    t = np.sort(np.random.default_rng(5).uniform(0, 500, 400))
    lap = PowerLawLaplace(t[:1], np.array([0.0]), 1e-6, 1e5)
    c, th = 0.05, 0.4
    w = lap.weights(c, th)
    xx = np.logspace(-3, 3, 300)
    approx = np.exp(-np.outer(xx, lap.s)) @ w
    exact = PowerLawKernel(1, c, th).density(xx)
    ax[1].loglog(xx, exact, color=ACC2, lw=2.5, alpha=0.5, label="exact Lomax density")
    ax[1].loglog(xx, approx, color=INK, ls="--", lw=1, label=f"sum of {lap.s.size} exponentials (trapezoid in log s)")
    for sk, wk in list(zip(lap.s, w))[::6]:
        ax[1].loglog(xx, np.maximum(wk * np.exp(-sk * xx), 1e-12), color=GREY, lw=0.5)
    ax[1].set(title="Power law = continuous mixture of exponentials", xlabel="lag", ylim=(1e-7, 1e3))
    ax[1].legend()
    save(fig, "05_kernels_laplace.png")


def fig_estimation():
    rng = np.random.default_rng(6)
    T = 1500.0
    t = simulate.simulate_hawkes_branching(0.5, ExpKernel(0.6, 2.0), T, rng, burn_in=100).times
    prof = U.fit_hawkes(t, T)
    fig, ax = plt.subplots(1, 3, figsize=(11, 3.2))
    p = prof.info["profile"]
    ax[0].semilogx(p["beta"], p["loglik"], "o-", color=ACC, ms=3)
    ax[0].axvline(prof.kernel.beta, color=RED, ls="--", label=f"beta hat = {prof.kernel.beta:.2f}")
    ax[0].axvline(2.0, color=GREY, ls=":", label="truth 2.0")
    ax[0].set(title="Profile log-likelihood in beta", xlabel="beta", ylim=(max(p["loglik"]) - 80, max(p["loglik"]) + 5))
    ax[0].legend()
    al = np.linspace(0.3, 0.9, 50)
    be = np.exp(np.linspace(np.log(0.8), np.log(5), 50))
    Z = np.array([[U.loglik_exp(t, T, prof.model.mu[0], a, b) for a in al] for b in be])
    cs = ax[1].contour(al, be, Z - Z.max(), levels=[-20, -10, -5, -2, -0.5], colors=[GREY] * 4 + [ACC])
    ax[1].clabel(cs, fontsize=7)
    ax[1].plot(prof.kernel.alpha, prof.kernel.beta, "*", color=RED, ms=10, label="MLE")
    ax[1].plot(0.6, 2.0, "x", color=INK, label="truth")
    ax[1].set(title="Log-likelihood surface (mu at its MLE)", xlabel="alpha", ylabel="beta", yscale="log")
    ax[1].legend()
    em = U.fit_exp_em(t, T, n_iter=200)
    h = pd.DataFrame(em.info["history"])
    ax[2].plot(h["iter"], h["loglik"], color=ACC, label="EM log-likelihood")
    ax[2].axhline(prof.loglik, color=RED, ls="--", label="profile-MLE optimum")
    ax[2].set(title="EM climbs monotonically", xlabel="iteration", ylim=(prof.loglik - 60, prof.loglik + 5))
    ax[2].legend()
    save(fig, "06_estimation.png")


def fig_em_responsibilities():
    rng = np.random.default_rng(7)
    k = ExpKernel(0.6, 1.0)
    s = simulate.simulate_hawkes_branching(0.3, k, 40.0, rng)
    t = s.times
    lam = 0.3 + k.alpha * k.beta * decay.decay_sums(t, t, k.beta)
    P = np.zeros((t.size, t.size))
    for i in range(t.size):
        P[i, i] = 0.3 / lam[i]
        for j in range(i):
            P[i, j] = k.phi(np.array([t[i] - t[j]]))[0] / lam[i]
    fig, ax = plt.subplots(1, 2, figsize=(10, 3.6))
    im = ax[0].imshow(P, cmap="Greens", vmin=0, vmax=1)
    ax[0].plot(np.where(s.parent >= 0, s.parent, np.arange(t.size)), np.arange(t.size), "x", color=RED, ms=4,
               label="true parent (diagonal = immigrant)")
    ax[0].set(title="E-step: p_ij = P(event i was triggered by j)", xlabel="j (candidate parent)", ylabel="i (event)")
    ax[0].legend(loc="lower left")
    fig.colorbar(im, ax=ax[0], fraction=0.046)
    ax[1].bar(np.arange(t.size), np.diag(P), color=ACC, label="P(immigrant)")
    ax[1].plot(np.arange(t.size), (s.parent < 0).astype(float), "o", mfc="none", color=RED, ms=4, label="truly an immigrant")
    ax[1].set(title="Immigrant probabilities vs truth", xlabel="event")
    ax[1].legend()
    save(fig, "07_em_responsibilities.png")


def fig_ogata():
    rng = np.random.default_rng(8)
    k = ExpKernel(0.6, 2.0)
    t, tr = simulate.simulate_hawkes_thinning(0.5, k, 12.0, rng, return_trace=True)
    m = U.HawkesModel.from_kernel(0.5, k)
    s = np.linspace(0, 12, 1500)
    fig, ax = plt.subplots(figsize=(10, 2.8))
    ax.plot(s, m.intensity(t, s), color=ACC, label="lambda(t)")
    ax.step(tr["t"], tr["bound"], where="pre", color=GREY, lw=0.8, label="local upper bound (intensity after last point)")
    ax.scatter(tr["t"][tr["accepted"]], tr["lam"][tr["accepted"]], color=ACC, s=16, zorder=3, label="accepted")
    ax.scatter(tr["t"][~tr["accepted"]], tr["lam"][~tr["accepted"]], facecolors="none", edgecolors=RED, s=16, label="rejected")
    ax.set(title="Ogata thinning: the intensity can only decay until the next event, so it bounds itself", xlabel="time")
    ax.legend(ncol=4, loc="upper center", bbox_to_anchor=(0.5, -0.25))
    save(fig, "08_ogata.png")


def fig_residuals():
    rng = np.random.default_rng(9)
    T = 3000.0
    t = simulate.simulate_hawkes_branching(0.5, ExpKernel(0.6, 2.0), T, rng, burn_in=100).times
    fit_h = U.fit_hawkes(t, T)
    fit_p = U.fit_poisson(t, T)
    fig, ax = plt.subplots(1, 2, figsize=(10, 3.2))
    for f, col, name in ((fit_p, RED, "Poisson"), (fit_h, ACC, "Hawkes")):
        xi = diagnostics.rescaled_gaps(f.model.compensator(t, t))
        q = diagnostics.qq_exponential(xi)
        ks = diagnostics.ks_exponential(xi)
        ax[0].plot(q["theoretical"], q["empirical"], ".", ms=3, color=col, label=f"{name}: KS D = {ks['D']:.3f}")
        lb = diagnostics.ljung_box(xi, 20)
        ax[1].bar(np.arange(1, 21) + (0.2 if name == "Hawkes" else -0.2), lb["acf"], width=0.4, color=col,
                  label=f"{name}: Ljung-Box p = {lb['p_value']:.2g}")
    ax[0].plot([0, 8], [0, 8], color=GREY, ls="--")
    ax[0].set(title="Time-rescaled gaps vs Exp(1) quantiles", xlabel="theoretical", ylabel="empirical")
    ax[0].legend()
    ax[1].axhline(0, color=GREY)
    ax[1].set(title="Autocorrelation of rescaled gaps", xlabel="lag")
    ax[1].legend()
    save(fig, "09_residuals.png")


def _load_result(eid):
    p = ROOT / "results" / "experiments" / eid / "result.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def fig_real_branching():
    p = ROOT / "results" / "experiments" / "HMD-Q1-ITCH-TRADES" / "by_symbol.csv"
    if not p.exists():
        return
    d = pd.read_csv(p).sort_values("H1_branching")
    fig, ax = plt.subplots(1, 2, figsize=(10, 3.6))
    y = np.arange(len(d))
    ax[0].barh(y, d.H1_branching, color=ACC, label="exponential kernel (H1)")
    if "HM_branching" in d:
        ax[0].plot(d.HM_branching, y, "o", color=ACC2, ms=4, label="multi-scale kernel (HM)")
    ax[0].set_yticks(y, d.symbol)
    ax[0].set(title="Branching ratio of trade arrivals, 09:30-13:00", xlabel="n")
    ax[0].legend()
    ax[1].barh(y, d.H1_vs_P1_gain_per_event, color=ACC)
    ax[1].set_yticks(y, d.symbol)
    ax[1].set(title="Out-of-sample gain vs Poisson, 13:00-16:00", xlabel="log-likelihood gain per event (nats)")
    save(fig, "10_itch_branching.png")


def fig_real_baseline():
    p = ROOT / "results" / "experiments" / "HMD-S2-BASELINE" / "replications.csv"
    if not p.exists():
        return
    d = pd.read_csv(p)
    fig, ax = plt.subplots(figsize=(6, 3))
    for i, (ta, g) in enumerate(d.groupby("true_alpha")):
        ax.scatter(np.full(len(g), i - 0.1), g.alpha_constant_baseline, color=RED, s=10, label="constant baseline" if i == 0 else None)
        ax.scatter(np.full(len(g), i + 0.1), g.alpha_seasonal_baseline, color=ACC, s=10, label="30-minute baseline" if i == 0 else None)
        ax.hlines(ta, i - 0.3, i + 0.3, color=INK, lw=1)
    ax.set_xticks([0, 1], ["no excitation (truth 0)", "true branching 0.3"])
    ax.set(title="Seasonality masquerades as self-excitation (synthetic)", ylabel="estimated branching ratio")
    ax.legend()
    save(fig, "11_baseline_misspecification.png")


def fig_cover():
    """Project cover: a simulated Hawkes intensity, events coloured by the cluster (family) they belong to."""
    rng = np.random.default_rng(12)
    k = ExpKernel(0.72, 2.2)
    s = simulate.simulate_hawkes_branching(0.22, k, 60.0, rng, burn_in=20)
    m = U.HawkesModel.from_kernel(0.22, k)
    grid = np.linspace(0, 60, 3000)
    lam = m.intensity(s.times, grid)
    fig, ax = plt.subplots(figsize=(12, 6), dpi=100)
    fig.patch.set_facecolor("#fbfaf6")
    ax.set_facecolor("#fbfaf6")
    ax.fill_between(grid, 0, lam, color=ACC, alpha=0.12, lw=0)
    ax.plot(grid, lam, color=ACC, lw=1.6)
    ax.axhline(0.22, color=GREY, lw=1, ls="--")
    palette = ["#14594b", "#c2410c", "#2563eb", "#9333ea", "#0891b2", "#a16207", "#be185d", "#4d7c0f"]
    cid = s.cluster_id
    roots = {c: i for i, c in enumerate(dict.fromkeys(cid))}
    for i, t in enumerate(s.times):
        col = palette[roots[cid[i]] % len(palette)]
        ax.vlines(t, -0.55, -0.12, color=col, lw=2.2)
        if s.parent[i] >= 0:
            p = s.times[s.parent[i]]
            xs = np.linspace(p, t, 30)
            ax.plot(xs, -0.55 - 0.25 * np.sin(np.pi * (xs - p) / max(t - p, 1e-9)), color=col, lw=0.9, alpha=0.8)
    ax.set_xlim(0, 60)
    ax.set_ylim(-0.95, lam.max() * 1.08)
    ax.axis("off")
    fig.tight_layout(pad=0.2)
    fig.savefig(OUT / "cover.png", facecolor=fig.get_facecolor())
    plt.close(fig)
    print("wrote cover.png")


def fig_live_online():
    """Chapter 10: the streaming state, its agreement with the batch formulas, prequential scoring, exact sampling."""
    from hawkes_detective.live.online import OnlineHawkes, next_event_time, simulate_online
    mu, theta, betas = 0.5, np.array([0.3, 0.3]), np.array([20.0, 1.0])
    rng = np.random.default_rng(10)
    t = simulate_online(mu, theta, betas, 12.0, rng)
    fig, ax = plt.subplots(2, 2, figsize=(10, 6.4))
    # (a) the K = 2 numbers that are remembered, stepped forward on a fine grid
    grid = np.linspace(0, 12, 2400)
    st = OnlineHawkes(mu, theta, betas).start_at(0.0)
    S, lam, j = np.zeros((grid.size, 2)), np.zeros(grid.size), 0
    for i, g in enumerate(grid):
        while j < t.size and t[j] <= g:
            st.update(t[j])
            j += 1
        st.advance(g)
        S[i] = st.s_minus + st.n_at_tau
        lam[i] = st.intensity(g)
    ax[0, 0].plot(grid, S[:, 0], color=ACC, lw=1, label="S_1(t), beta_1 = 20 (fast)")
    ax[0, 0].plot(grid, S[:, 1], color=ACC2, lw=1, label="S_2(t), beta_2 = 1 (slow)")
    ax[0, 0].plot(t, np.zeros_like(t) - 0.15, "|", color=INK, ms=8)
    ax[0, 0].set(title="The whole memory: K numbers, +1 at each event, decaying between", xlabel="time")
    ax[0, 0].legend(loc="upper left")
    # (b) online lambda(t_i-) against the batch formula at every event of a longer path
    tt = simulate_online(mu, theta, betas, 400.0, np.random.default_rng(11))
    on = OnlineHawkes(mu, theta, betas).start_at(0.0)
    lam_on = np.array([on.update(x)[0] for x in tt])
    model = U.HawkesModel.from_kernel(mu, SumExpKernel(float(theta.sum()), theta / theta.sum(), betas))
    lam_b = model.intensity(tt, tt)
    err = np.max(np.abs(lam_on - lam_b) / lam_b)
    ax[0, 1].loglog(lam_b, lam_on, ".", color=ACC, ms=3)
    lo, hi = lam_b.min(), lam_b.max()
    ax[0, 1].plot([lo, hi], [lo, hi], color=GREY, lw=0.8, ls="--")
    ax[0, 1].set(title=f"O(K) update = batch O(n) formula (max rel. error {err:.0e})", xlabel="batch lambda(t_i-)",
                 ylabel="online lambda(t_i-)")
    # (c) prequential blocks: Hawkes (true parameters) vs a Poisson rate from the first 100 s
    tl = simulate_online(mu, theta, betas, 2100.0, np.random.default_rng(12))
    r = np.sum(tl < 100.0) / 100.0
    edges = np.arange(100.0, 2100.0 + 1e-9, 100.0)
    on = OnlineHawkes(mu, theta, betas).start_at(100.0, tl[tl < 100.0])
    gains = []
    for a, b in zip(edges[:-1], edges[1:]):
        on.advance(a)
        c0, ll = on.compensator, 0.0
        x = tl[(tl >= a) & (tl < b)]
        for v in x:
            ll += np.log(on.update(v)[0])
        on.advance(b)
        gains.append(ll - (on.compensator - c0) - (x.size * np.log(r) - r * (b - a)))
    gains = np.array(gains)
    ax[1, 0].bar(edges[:-1] + 50, gains, width=90, color=np.where(gains > 0, ACC, RED))
    ax2 = ax[1, 0].twinx()
    ax2.plot(edges[1:], np.cumsum(gains), color=INK, lw=1)
    ax2.set_ylabel("cumulative gain (nats)")
    ax[1, 0].set(title="Prequential score per block: log lambda(t_i-) - Lambda, minus Poisson", xlabel="time",
                 ylabel="gain per block (nats)")
    # (d) exact sampler: waiting time from a fixed state vs the closed-form distribution
    st = OnlineHawkes(mu, theta, betas).start_at(0.0, [-0.05, -0.02, 0.0])
    rng = np.random.default_rng(13)
    w = np.sort([next_event_time(st, rng) - st.tau for _ in range(20000)])
    E = st.excitation_after()
    x = np.linspace(0, np.quantile(w, 0.99), 300)
    F = 1 - np.exp(-mu * x - np.sum(E[:, None] * (1 - np.exp(-betas[:, None] * x)) / betas[:, None], axis=0))
    ax[1, 1].plot(w, np.arange(1, w.size + 1) / w.size, color=ACC, lw=2, label="20,000 exact draws (empirical CDF)")
    ax[1, 1].plot(x, F, color=RED, lw=1, ls="--", label="1 - exp(-mu w - sum E_k (1 - e^{-beta_k w}) / beta_k)")
    ax[1, 1].set(title="Dassios-Zhao: next event without thinning", xlabel="waiting time w", ylabel="P(W <= w)")
    ax[1, 1].legend(loc="lower right")
    save(fig, "10_live_online.png")


def fig_multivariate():
    """Chapter 6: a planted 3-node network, from one target's intensity to the estimated network and attribution."""
    from hawkes_detective import multivariate as M
    rng = np.random.default_rng(14)
    names = ["A", "B", "C"]
    cols = [ACC, ACC2, "#2563eb"]
    mu = np.array([0.15, 0.10, 0.12])
    G = np.array([[0.3, 0.0, 0.1], [0.4, 0.2, 0.0], [0.0, 0.3, 0.25]])     # row = target, column = source
    beta, T = 1.2, 6000.0
    s = simulate.simulate_multivariate_branching(mu, G, beta, T, rng, burn_in=200)
    per = M.split_by_mark(s.times, s.marks, 3)
    fit = M.fit_multivariate(per, T, names=names)
    Gh = fit.model.branching_matrix
    se = np.sqrt(np.sum(fit.se_theta ** 2, axis=2))         # NaN where the estimate sits on its zero bound
    betas = [b.shape()["beta"] for b in fit.model.bases]
    fig, ax = plt.subplots(2, 2, figsize=(10, 6.8))
    # (a) target B's intensity built from its parts: lambda_B = mu_B + sum_e alpha_Be beta S^e_beta(t)
    w0, w1 = 400.0, 445.0
    grid = np.linspace(w0, w1, 1800)
    parts = [np.full(grid.size, mu[1])] + [G[1, e] * beta * decay.decay_sums(per[e], grid, beta) for e in range(3)]
    ax[0, 0].stackplot(grid, *parts, colors=[GREY] + cols, alpha=0.75,
                       labels=["baseline mu_B", "from A (alpha_BA = 0.4)", "from B itself (0.2)", "from C (0)"])
    for e in range(3):
        x = per[e][(per[e] >= w0) & (per[e] < w1)]
        ax[0, 0].plot(x, np.full(x.size, -0.12 - 0.12 * e), "|", color=cols[e], ms=7)
    ax[0, 0].set(title="Target B's intensity, source by source (true parameters)", xlabel="time",
                 ylabel="lambda_B(t)   |  events A, B, C")
    ax[0, 0].legend(loc="upper left", fontsize=7, ncol=2)
    # (b) one 1-D profile search per target
    prof = np.array(fit.info["profile"]["loglik"])
    bg = np.array(fit.info["profile"]["beta"])
    for d in range(3):
        ax[0, 1].semilogx(bg, prof[d] - prof[d].max(), "o-", ms=3, color=cols[d],
                          label=f"target {names[d]}: beta = {betas[d]:.2f}")
    ax[0, 1].axvline(beta, color=INK, lw=0.8, ls="--", label="true beta = 1.2")
    ax[0, 1].set_xlim(0.05, 50)
    ax[0, 1].set_ylim(-60, 5)
    ax[0, 1].set(title="Profile log-likelihood of each target's decay", xlabel="beta (log scale)",
                 ylabel="l_p(beta) - max")
    ax[0, 1].legend(fontsize=7)
    # (c) the estimated branching matrix with standard errors
    ax[1, 0].imshow(Gh, cmap="Greens", vmin=0, vmax=0.6)
    for d in range(3):
        for e in range(3):
            txt = f"{Gh[d, e]:.2f} \u00b1 {se[d, e]:.2f}" if np.isfinite(se[d, e]) else "0 (on bound)"
            ax[1, 0].text(e, d, f"{txt}\ntrue {G[d, e]:.2f}", ha="center", va="center", fontsize=8, color=INK)
    ax[1, 0].set_xticks(range(3), [f"source {n}" for n in names])
    ax[1, 0].set_yticks(range(3), [f"target {n}" for n in names])
    ax[1, 0].set_title(f"Estimated G \u00b1 SE: spectral radius {fit.model.spectral_radius:.2f} "
                       f"(true {np.max(np.abs(np.linalg.eigvals(G))):.2f})")
    # (d) E-step attribution: who triggered each target's events, estimated vs the simulation's true parents
    keep = s.times > 20.0                       # parents before the window start are unknown to both
    y = 0
    labels = []
    for d in range(3):
        idx = np.flatnonzero(keep & (s.marks == d))
        pm = np.where(s.parent[idx] >= 0, s.marks[np.clip(s.parent[idx], 0, None)], -1)
        truth = [np.mean(pm == -1)] + [np.mean(pm == e) for e in range(3)]
        q = s.times[idx]
        contrib = [fit.model.bases[d].sums(per[e], q) @ fit.model.theta[d, e] for e in range(3)]
        lam = fit.model.mu[d][0] + np.sum(contrib, axis=0)
        est = [np.mean(fit.model.mu[d][0] / lam)] + [np.mean(c / lam) for c in contrib]
        for row, vals in ((y, truth), (y + 0.8, est)):
            left = 0.0
            for j, v in enumerate(vals):
                ax[1, 1].barh(row, v, left=left, height=0.7, color=([GREY] + cols)[j],
                              label=(["immigrant (baseline)", "parent A", "parent B", "parent C"][j]
                                     if d == 0 and row == y else None))
                left += v
        labels += [f"{names[d]}: true parents", f"{names[d]}: E-step"]
        y += 2.2
    ax[1, 1].set_yticks(np.concatenate([[k * 2.2, k * 2.2 + 0.8] for k in range(3)]), labels, fontsize=8)
    ax[1, 1].invert_yaxis()
    ax[1, 1].set(title="Share of each target's events by source of the trigger", xlabel="share of events")
    ax[1, 1].legend(loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=4, fontsize=7)
    save(fig, "12_multivariate.png")


def fig_multivariate_numerics():
    """Chapter 6: spectral radius near one, and two sources whose events coincide (collinear design columns)."""
    from hawkes_detective import multivariate as M
    from hawkes_detective.basis import ExpBasis
    from hawkes_detective.baseline import ConstantBaseline
    fig, ax = plt.subplots(1, 2, figsize=(10, 3.6))
    G0 = np.array([[0.3, 0.0, 0.1], [0.4, 0.2, 0.0], [0.0, 0.3, 0.25]])
    mu = np.array([0.15, 0.10, 0.12])
    r0 = np.max(np.abs(np.linalg.eigvals(G0)))
    rho = np.linspace(0.05, 0.99, 150)
    amp = [np.linalg.solve(np.eye(3) - G0 * r / r0, mu).sum() / mu.sum() for r in rho]
    cond = [np.linalg.cond(np.eye(3) - G0 * r / r0) for r in rho]
    ax[0].semilogy(rho, amp, color=ACC, label="sum (I - G)^-1 mu / sum mu (mean rate / baseline)")
    ax[0].semilogy(rho, 1 / (1 - rho), color=GREY, ls="--", label="1 / (1 - rho)")
    ax[0].semilogy(rho, cond, color=ACC2, label="condition number of I - G")
    ax[0].set(title="As rho(G) -> 1 rates explode and I - G turns singular", xlabel="spectral radius rho(G)")
    ax[0].legend(fontsize=7)
    rng = np.random.default_rng(15)
    T, qs = 4000.0, [0.0, 0.25, 0.5, 0.75, 0.9, 0.97]
    est, err, kappa = [], [], []
    for q in qs:
        a_ev = simulate.simulate_poisson(0.3, T, rng)                          # source A
        pick = a_ev[rng.random(a_ev.size) < q]
        copy = pick + rng.exponential(0.002, pick.size)                         # A' repeats A 2 ms later ...
        a2 = np.sort(np.concatenate([copy, simulate.simulate_poisson(0.3 * (1 - q), T, rng)]))  # ... same rate
        kids = np.repeat(a_ev, rng.poisson(0.5, a_ev.size))                     # target: excited by A only
        b_ev = np.sort(np.concatenate([kids + rng.exponential(1.0, kids.size), simulate.simulate_poisson(0.1, T, rng)]))
        b_ev = b_ev[b_ev < T]
        per = [a_ev, a2, b_ev]
        f = M.fit_multivariate(per, T, decay="fixed", shape={"beta": 1.0})
        est.append(f.model.branching_matrix[2, :2])
        err.append(np.sqrt(np.nansum(f.se_theta[2, :2] ** 2, axis=1)))
        X, c = M._design_target(per, 2, 0.0, T, ConstantBaseline(), ExpBasis(1.0))
        th = np.concatenate([f.model.mu[2], f.model.theta[2].ravel()])
        lam = X @ th
        info = X.T @ (X / lam[:, None] ** 2)
        kappa.append(np.linalg.cond(info))
    est, err = np.array(est), np.array(err)
    x = np.arange(len(qs))
    ax[1].errorbar(x - 0.06, est[:, 0], yerr=2 * err[:, 0], fmt="o", color=ACC, capsize=3,
                   label="alpha from A (true 0.5)")
    ax[1].errorbar(x + 0.06, est[:, 1], yerr=2 * err[:, 1], fmt="s", color=RED, capsize=3,
                   label="alpha from A' (true 0)")
    ax[1].axhline(0.5, color=ACC, lw=0.6, ls=":")
    ax[1].axhline(0.0, color=RED, lw=0.6, ls=":")
    ax[1].set_xticks(x, [f"{q:g}" for q in qs])
    ax[1].set(title="A' copies a share q of A's events 2 ms later: who excites?",
              xlabel="share q of A's events that A' repeats", ylabel="estimate +/- 2 SE")
    ax2 = ax[1].twinx()
    ax2.semilogy(x, kappa, color=GREY, lw=1, marker=".", label="condition number of the information matrix")
    ax2.set_ylabel("condition number", color=GREY)
    h1, l1 = ax[1].get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax[1].legend(h1 + h2, l1 + l2, fontsize=7, loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=2)
    save(fig, "13_multivariate_numerics.png")


def fig_discrete_time():
    """Chapter 7: the geometric filter step by step, the discretised kernel, and the same-day common-shock trap."""
    from hawkes_detective.discrete import geometric_features
    rng = np.random.default_rng(16)
    b = 0.7
    a = np.exp(-b)
    mu = np.array([0.08, 0.05])
    A = np.array([[0.3, 0.0], [0.4, 0.1]])                  # row = target: series 2 is excited by series 1
    n = 400
    N, F, lam = np.zeros((n, 2)), np.zeros((n, 2)), np.zeros((n, 2))
    for t in range(n):
        if t:
            F[t] = a * F[t - 1] + (1 - a) * N[t - 1]          # the recursion of eq. (7.1)
        lam[t] = mu + A @ F[t]
        N[t] = rng.poisson(lam[t])
    assert np.allclose(geometric_features(N, b), F)          # the library's lfilter gives the same filter
    fig, ax = plt.subplots(1, 3, figsize=(11, 3.3), gridspec_kw={"width_ratios": [2.2, 1, 1]})
    d0, d1 = 120, 260
    days = np.arange(d0, d1)
    ax[0].stackplot(days, np.full(days.size, mu[1]), A[1, 0] * F[d0:d1, 0], A[1, 1] * F[d0:d1, 1],
                    colors=[GREY, ACC, ACC2], alpha=0.75, step="post",
                    labels=["mu_2", "alpha_21 F_1[t] (from series 1)", "alpha_22 F_2[t] (own past)"])
    for d, (col, off) in enumerate(((ACC, -0.06), (ACC2, -0.12))):
        hit = days[N[d0:d1, d] > 0]
        ax[0].plot(hit, np.full(hit.size, off), "|", color=col, ms=8)
    ax[0].set(title="Series 2's daily intensity: only earlier days enter,\nthrough F[t] = a F[t-1] + (1-a) N[t-1]",
              xlabel="day (ticks: days with events of series 1 and 2)", ylabel="lambda_2[t]")
    ax[0].legend(loc="upper left", fontsize=7)
    k = np.arange(1, 11)
    ax[1].bar(k, (1 - a) * a ** (k - 1), color=ACC, alpha=0.6, label="g(k) = (1 - a) a^(k-1)")
    ax[1].plot(k, np.exp(-b * (k - 1)) - np.exp(-b * k), "o", color=RED, ms=4,
               label="integral of b e^(-b s) over day k")
    ax[1].set(title=f"Geometric kernel\n(b = {b}, a = e^-b)", xlabel="lag k (days)")
    ax[1].legend(fontsize=7)
    r = _load_result("HMD-S3-TIES")
    if r is not None:
        m = r["metrics"]
        vals = [m["continuous_jitter_alpha_ab"], m["continuous_jitter_alpha_ba"], m["discrete_alpha_ab"],
                m["discrete_alpha_ba"]]
        ax[2].bar(range(4), vals, color=[RED, RED, ACC, ACC])
        ax[2].set_xticks(range(4), ["cont.\nA->B", "cont.\nB->A", "discr.\nA->B", "discr.\nB->A"])
        ax[2].set(title=f"Common shocks only (HMD-S3):\nsame-day ratio {m['cooccurrence_ratio']:.1f}",
                  ylabel="estimated lagged excitation")
    save(fig, "14_discrete_time.png")


def fig_forecast():
    """Chapter 9: expected intensity and counts after a burst (closed form vs Monte Carlo), next-event type."""
    from hawkes_detective import forecast as Fc
    rng = np.random.default_rng(17)
    mu, alpha, beta, lam0, h = 0.5, 0.6, 2.0, 4.0, 6.0
    x0 = lam0 - mu                                         # excitation carried at the forecast origin
    s = np.linspace(0, h, 121)
    k = ExpKernel(alpha, beta)
    n_mc = 3000
    lam_mc, cnt_mc = np.zeros((n_mc, s.size)), np.zeros((n_mc, s.size))
    for i in range(n_mc):
        ev = simulate.simulate_hawkes_thinning(mu, k, h, rng, baseline_fn=lambda u: mu + x0 * np.exp(-beta * u),
                                               baseline_max=mu + x0)
        lam_mc[i] = mu + x0 * np.exp(-beta * s) + alpha * beta * decay.decay_sums(ev, s, beta)
        cnt_mc[i] = np.searchsorted(ev, s, side="right")
    m_inf = mu / (1 - alpha)
    fig, ax = plt.subplots(1, 3, figsize=(11, 3.3))
    mm, sd = lam_mc.mean(0), lam_mc.std(0) / np.sqrt(n_mc)
    ax[0].fill_between(s, mm - 2 * sd, mm + 2 * sd, color=ACC, alpha=0.25, lw=0, label=f"Monte Carlo mean +/- 2 SE ({n_mc} paths)")
    ax[0].plot(s, np.ravel(Fc.expected_intensity_exp(lam0, mu, alpha, beta, s)), color=ACC, lw=1.5,
               label="m(s): decays at beta (1 - alpha)")
    ax[0].plot(s, mu + x0 * np.exp(-beta * s), color=GREY, ls="--", label="if no new events: decays at beta")
    ax[0].axhline(m_inf, color=INK, lw=0.7, ls=":", label="m_inf = mu / (1 - alpha)")
    ax[0].set(title="Expected intensity after a burst (lambda = 4)", xlabel="horizon s", ylabel="E[lambda(t+s)]")
    ax[0].legend(fontsize=7)
    cm, cs = cnt_mc.mean(0), cnt_mc.std(0) / np.sqrt(n_mc)
    ax[1].fill_between(s, cm - 2 * cs, cm + 2 * cs, color=ACC, alpha=0.25, lw=0, label="Monte Carlo +/- 2 SE")
    ax[1].plot(s, Fc.expected_count_exp(lam0, mu, alpha, beta, s), color=ACC, lw=1.5, label="closed form")
    ax[1].plot(s, m_inf * s, color=GREY, ls="--", label="stationary rate only")
    ax[1].set(title="Expected number of events in (t, t+h]", xlabel="horizon h", ylabel="E[N(t, t+h)]")
    ax[1].legend(fontsize=7)
    # next event: up or down? Millisecond kernels (beta = 1000/s), baselines 1/s each; after an up move the
    # up intensity carries excitation E = c beta (c = expected number of up events still to be triggered)
    bk = 1000.0
    c = np.linspace(0, 3, 61)
    exact = Fc.next_mark_probability_exp([1.0, 1.0], np.column_stack([c * bk, np.zeros_like(c)]), [bk, bk])[:, 0]
    ratio = (1 + c * bk) / (2 + c * bk)
    grid = np.concatenate([[0.0], np.logspace(-7, 2, 4000)])
    mc = []
    for cc in c[::6]:
        e = rng.exponential(size=20000)                     # first up arrival: Lambda_up(s) = s + cc (1 - e^{-bk s})
        t_up = np.interp(e, grid + cc * -np.expm1(-bk * grid), grid)
        t_dn = rng.exponential(1.0, 20000)
        mc.append(np.mean(t_up < t_dn))
    ax[2].plot(c, ratio, color=RED, ls="--", label="intensity ratio just after the move")
    ax[2].plot(c, exact, color=ACC, lw=1.5, label="exact: integral over the waiting time")
    ax[2].plot(c[::6], mc, "o", color=INK, ms=3, label="simulation (20,000 draws)")
    ax[2].set(title="P(next move is up), 1 ms kernels", xlabel="excitation left after the move (expected events)",
              ylabel="probability")
    ax[2].legend(fontsize=7, loc="lower right")
    save(fig, "15_forecast.png")


FIGURES = (fig_poisson, fig_thinning, fig_intensity_and_recursion, fig_branching, fig_kernels_and_laplace,
           fig_estimation, fig_em_responsibilities, fig_ogata, fig_residuals, fig_real_branching, fig_real_baseline,
           fig_live_online, fig_cover, fig_multivariate, fig_multivariate_numerics, fig_discrete_time, fig_forecast)


def main():
    """All figures, or only those named: python scripts/make_figures.py fig_forecast fig_discrete_time"""
    chosen = sys.argv[1:]
    for f in FIGURES:
        if not chosen or f.__name__ in chosen:
            f()


if __name__ == "__main__":
    main()
