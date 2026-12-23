"""Cross-check the from-scratch engine against `tick` (X-DataInitiative), a production Hawkes library.

Run with an environment that has tick installed (tick 0.8 needs `numpydoc` to parse its own attribute docs):

    .venv-ref/Scripts/python scripts/compare_with_tick.py

The script writes tests/fixtures/tick_reference.json: the synthetic event data plus tick's log-likelihoods
and estimates. tests/test_reference_tick.py then checks this engine against those frozen numbers on every
test run (CI included), without needing tick.

Conventions (verified on a hand-computed example): tick's exponential kernel is phi(t) = alpha beta e^{-beta t},
the same convention as this engine; its loss is (-loglik - D*T) / n_jumps, so loglik = -(loss * n_jumps + D * T).
tick's power-law kernel is multiplier * (cutoff + t)^-exponent on [0, support]; this engine's is
alpha theta c^theta (t + c)^-(1+theta), so cutoff = c, exponent = 1 + theta, multiplier = alpha theta c^theta
(support set far beyond any lag, so tick's truncation never bites).

tick has no power-law likelihood model, so case 7's reference log-likelihood is assembled from tick's own kernel
code: every kernel value and every kernel integral comes from tick's C++ (get_values, get_primitive_values),
summed over all pairs of events. Cases 8-9 record the output of tick's simulators (many paths with fixed seeds)
so the test can compare this engine's simulators with them in distribution.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tick.hawkes import HawkesEM, HawkesKernelPowerLaw, SimuHawkes, SimuHawkesExpKernels  # noqa: E402
from tick.hawkes.model import ModelHawkesExpKernLogLik, ModelHawkesSumExpKernLogLik  # noqa: E402

from hawkes_detective import simulate  # noqa: E402
from hawkes_detective.kernels import ExpKernel  # noqa: E402


def tick_loglik(model, events, T, coeffs):
    model.fit(events, end_times=T)
    loss = model.loss(np.asarray(coeffs, dtype=float))
    return -(loss * model.n_jumps + len(events) * T)


def tick_powerlaw(alpha, c, theta, support=1e8):
    """tick's power-law kernel with this engine's parameters (see the conventions above)."""
    return HawkesKernelPowerLaw(alpha * theta * c ** theta, c, 1.0 + theta, support=support)


def tick_kernel_loglik(kernel, mu, events, T):
    """sum_i log(mu + sum_{j<i} phi(t_i - t_j)) - mu T - sum_j int_0^{T - t_j} phi, with phi and its integral
    evaluated by tick's kernel object (exact O(n^2) pair sums, no approximation)."""
    ev = np.asarray(events, dtype=float)
    lam = np.full(ev.size, float(mu))
    for i in range(1, ev.size):
        lam[i] += float(np.sum(kernel.get_values(np.ascontiguousarray(ev[i] - ev[:i]))))
    comp = mu * T + float(np.sum(kernel.get_primitive_values(np.ascontiguousarray(T - ev))))
    return float(np.sum(np.log(lam)) - comp)


def tick_paths(make_sim, n_paths, seed0, gap_rng, n_gaps=6000):
    """Simulate n_paths paths with seeds seed0, seed0 + 1, ...; keep the count of every path and a random
    subsample of the pooled within-path gaps."""
    counts, gaps = [], []
    for i in range(n_paths):
        sim = make_sim(seed0 + i)
        sim.simulate()
        ts = np.asarray(sim.timestamps[0], dtype=float)
        counts.append(int(ts.size))
        gaps.append(np.diff(ts))
    g = np.concatenate(gaps)
    g = gap_rng.choice(g, size=min(n_gaps, g.size), replace=False)
    return counts, np.sort(g).tolist()


def tick_mle(model, events, T, x0):
    """Maximise tick's own log-likelihood (loss + gradient from tick's C++ model) with SciPy's bounded L-BFGS-B.

    tick 0.8's BFGS solver rejects the positivity constraint, so tick's model is paired with a standard
    optimiser here; the comparison is tick's likelihood vs this engine's, each at its own optimum.
    """
    from scipy import optimize

    model.fit(events, end_times=T)
    n = model.n_jumps

    def f(x):
        x = np.ascontiguousarray(x, dtype=float)
        return float(model.loss(x)) * n, np.asarray(model.grad(x), dtype=float) * n

    res = optimize.minimize(f, np.asarray(x0, dtype=float), jac=True, method="L-BFGS-B",
                            bounds=[(0.0, None)] * len(x0), options={"ftol": 1e-15, "gtol": 1e-10, "maxiter": 5000})
    return res.x, -(res.fun + len(events) * T), bool(res.success)


def main():
    rng = np.random.default_rng(20261128)
    out = {"tick_version": __import__("tick").__version__, "cases": {}}

    # 1) univariate exponential
    T1 = 4000.0
    s = simulate.simulate_hawkes_branching(0.4, ExpKernel(0.65, 1.7), T1, rng, burn_in=200)
    ev1 = s.times
    probes = [[0.4, 0.65, 1.7], [0.3, 0.5, 1.0], [0.8, 0.2, 5.0]]
    ll = []
    for mu, a, b in probes:
        ll.append(tick_loglik(ModelHawkesExpKernLogLik(b), [ev1], T1, [mu, a]))
    x1, ll1, ok1 = tick_mle(ModelHawkesExpKernLogLik(1.7), [ev1], T1, [0.3, 0.3])
    out["cases"]["univariate_exp"] = {
        "T": T1, "events": [ev1.tolist()], "probes": probes, "tick_loglik": ll,
        "fixed_beta": 1.7, "tick_fit": {"mu": [x1[0]], "alpha": [x1[1]], "loglik": ll1, "converged": ok1},
    }

    # 2) multivariate exponential, shared decay
    A = np.array([[0.3, 0.0, 0.1], [0.4, 0.2, 0.0], [0.0, 0.3, 0.25]])
    mu = np.array([0.15, 0.1, 0.12])
    T2 = 6000.0
    sm = simulate.simulate_multivariate_branching(mu, A, 1.2, T2, rng, burn_in=200)
    per = [sm.times[sm.marks == d] for d in range(3)]
    probes2 = [np.concatenate([mu, A.ravel()]).tolist(), np.concatenate([[0.1, 0.1, 0.1], np.full(9, 0.1)]).tolist()]
    ll2 = [tick_loglik(ModelHawkesExpKernLogLik(1.2), per, T2, p) for p in probes2]
    x2, llm, ok2 = tick_mle(ModelHawkesExpKernLogLik(1.2), per, T2, np.full(12, 0.1))
    out["cases"]["multivariate_exp"] = {
        "T": T2, "events": [x.tolist() for x in per], "probes": probes2, "tick_loglik": ll2, "fixed_beta": 1.2,
        "tick_fit": {"mu": x2[:3].tolist(), "alpha": x2[3:].reshape(3, 3).tolist(), "loglik": llm, "converged": ok2},
    }

    # 3) sum of exponentials (fixed decays), univariate
    decays = np.array([0.3, 3.0, 30.0])
    probes3 = [[0.4, 0.2, 0.3, 0.1], [0.5, 0.1, 0.1, 0.1]]
    ll3 = [tick_loglik(ModelHawkesSumExpKernLogLik(decays), [ev1], T1, p) for p in probes3]
    x3, ll3fit, ok3 = tick_mle(ModelHawkesSumExpKernLogLik(decays), [ev1], T1, [0.3, 0.1, 0.1, 0.1])
    out["cases"]["univariate_sumexp"] = {
        "T": T1, "probes": probes3, "tick_loglik": ll3, "decays": decays.tolist(),
        "tick_fit": {"mu": [x3[0]], "alpha": x3[1:].tolist(), "loglik": ll3fit, "converged": ok3},
    }

    # 4) non-parametric EM (piecewise-constant kernel), univariate
    support, size = 4.0, 8
    em = HawkesEM(kernel_support=support, kernel_size=size, max_iter=5000, tol=1e-12)
    em.fit([ev1], end_times=T1)
    out["cases"]["univariate_em"] = {
        "T": T1, "kernel_support": support, "kernel_size": size,
        "tick_fit": {"mu": np.ravel(em.baseline).tolist(), "kernel_heights": np.ravel(em.kernel[0, 0]).tolist()},
    }

    # 5) cross-simulation: tick simulates, this engine estimates (checked in the test)
    sim = SimuHawkesExpKernels(adjacency=np.array([[0.5]]), decays=np.array([[3.0]]), baseline=np.array([0.6]),
                               end_time=20000.0, seed=7, verbose=False)
    sim.simulate()
    out["cases"]["tick_simulated"] = {"T": 20000.0, "truth": {"mu": 0.6, "alpha": 0.5, "beta": 3.0},
                                      "events": [sim.timestamps[0].tolist()]}

    # 6) power-law kernel values and integrals, two parameter sets (this engine's parametrisation)
    grid = np.concatenate([[0.0], np.logspace(-4, 4, 33)])
    pk = []
    for alpha, c, theta in ([0.5, 0.2, 1.2], [0.8, 0.01, 0.4]):
        k = tick_powerlaw(alpha, c, theta)
        pk.append({"alpha": alpha, "c": c, "theta": theta, "t": grid.tolist(),
                   "values": np.asarray(k.get_values(grid)).tolist(),
                   "primitive": np.asarray(k.get_primitive_values(grid)).tolist(), "norm": float(k.get_norm())})
    out["cases"]["power_law_kernel"] = {"sets": pk}

    # 7) power law: tick simulates; reference log-likelihoods from tick's kernel code at three probes
    T7 = 6000.0
    truth7 = {"mu": 0.5, "alpha": 0.5, "c": 0.2, "theta": 1.2}
    sim7 = SimuHawkes(kernels=[[tick_powerlaw(0.5, 0.2, 1.2)]], baseline=[0.5], end_time=T7, seed=11, verbose=False)
    sim7.simulate()
    ev7 = np.asarray(sim7.timestamps[0], dtype=float)
    probes7 = [[0.5, 0.5, 0.2, 1.2], [0.4, 0.6, 0.05, 0.8], [0.7, 0.3, 1.0, 2.0]]
    ll7 = [tick_kernel_loglik(tick_powerlaw(a, c, th), mu, ev7, T7) for mu, a, c, th in probes7]
    out["cases"]["power_law_simulated"] = {"T": T7, "truth": truth7, "events": [ev7.tolist()],
                                           "probes": probes7, "tick_loglik": ll7}

    # 8-9) simulators in distribution: 400 paths each from tick's exponential and general (power-law) simulators
    grng = np.random.default_rng(5)
    n_paths, Ts = 400, 200.0
    cnt_e, gap_e = tick_paths(lambda s: SimuHawkesExpKernels(adjacency=np.array([[0.6]]), decays=np.array([[2.0]]),
                                                             baseline=np.array([0.5]), end_time=Ts, seed=s,
                                                             verbose=False), n_paths, 1000, grng)
    out["cases"]["simulator_exp"] = {"T": Ts, "truth": {"mu": 0.5, "alpha": 0.6, "beta": 2.0}, "n_paths": n_paths,
                                     "counts": cnt_e, "gaps": gap_e}
    cnt_p, gap_p = tick_paths(lambda s: SimuHawkes(kernels=[[tick_powerlaw(0.5, 0.1, 1.5)]], baseline=[0.5],
                                                   end_time=Ts, seed=s, verbose=False), n_paths, 5000, grng)
    out["cases"]["simulator_power_law"] = {"T": Ts, "truth": {"mu": 0.5, "alpha": 0.5, "c": 0.1, "theta": 1.5},
                                           "n_paths": n_paths, "counts": cnt_p, "gaps": gap_p}

    path = ROOT / "tests" / "fixtures" / "tick_reference.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out), encoding="utf-8")
    print("wrote", path, "size", path.stat().st_size)
    for k, v in out["cases"].items():
        print(k, {kk: vv for kk, vv in v.items() if kk in ("tick_loglik", "tick_fit")})
    for k in ("simulator_exp", "simulator_power_law"):
        c = out["cases"][k]
        print(k, "mean count", np.mean(c["counts"]), "sd", np.std(c["counts"], ddof=1), "median gap", np.median(c["gaps"]))


if __name__ == "__main__":
    main()
