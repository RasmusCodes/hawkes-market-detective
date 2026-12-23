"""Univariate point-process models: Poisson, inhomogeneous Poisson and Hawkes processes.

Conditional intensity (tutorial eq. 3.1):

    lambda(t) = mu(t) + sum_{t_j < t} phi(t - t_j),        phi(t) = sum_k theta_k g_k(t)

Log-likelihood on a window [T0, T1) given everything before T0 as history (tutorial eq. 2.6):

    l = sum_{T0 <= t_i < T1} log lambda(t_i) - integral_{T0}^{T1} lambda(s) ds

Estimation (tutorial chapter 4): for fixed kernel shape the log-likelihood is concave in (mu, theta) and is
maximised exactly by ``linear.maximize``; the shape parameters are then chosen by maximising the *profile*
likelihood (a 1-D search for an exponential decay, 2-D for a power law). Two independent routes are kept for
cross-checking: ``fit_exp_direct`` (joint L-BFGS-B on all three parameters with the analytic gradient of
eq. 4.7) and ``fit_exp_em`` (the EM algorithm of the branching structure, eq. 5.3).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from scipy import optimize

from . import linear
from .baseline import Baseline, ConstantBaseline
from .basis import Basis, ExpBasis, HistogramBasis, PowerLawBasis, PowerLawLaplace, SumExpBasis, make_basis
from .decay import decay_sums, decay_sums_loop, lagged_decay_sums
from .kernels import ExpKernel, HistogramKernel, Kernel, PowerLawKernel, SumExpKernel

__all__ = [
    "HawkesModel",
    "UnivariateFit",
    "fit_poisson",
    "fit_hawkes",
    "fit_exp_direct",
    "fit_exp_em",
    "loglik_exp",
    "loglik_exp_grad",
    "basis_from_kernel",
    "default_shape_bounds",
    "refit_baseline",
]


def basis_from_kernel(kernel: Kernel) -> tuple[Basis, np.ndarray]:
    if isinstance(kernel, ExpKernel):
        return ExpBasis(kernel.beta), np.array([kernel.alpha])
    if isinstance(kernel, SumExpKernel):
        return SumExpBasis(kernel.betas), kernel.alpha * kernel.weights
    if isinstance(kernel, PowerLawKernel):
        return PowerLawBasis(kernel.c, kernel.theta), np.array([kernel.alpha])
    if isinstance(kernel, HistogramKernel):
        return HistogramBasis(kernel.edges), kernel.alpha * kernel.masses
    raise TypeError(type(kernel))


@dataclass
class HawkesModel:
    """A fully specified univariate model: baseline mu(t) plus an optional excitation kernel."""
    baseline: Baseline
    mu: np.ndarray
    basis: Basis | None = None
    theta: np.ndarray | None = None

    @classmethod
    def from_kernel(cls, mu, kernel: Kernel | None = None, baseline: Baseline | None = None):
        baseline = baseline or ConstantBaseline()
        mu = np.atleast_1d(np.asarray(mu, dtype=float))
        if kernel is None:
            return cls(baseline, mu)
        b, th = basis_from_kernel(kernel)
        return cls(baseline, mu, b, th)

    @property
    def kernel(self) -> Kernel | None:
        return None if self.basis is None else self.basis.kernel(self.theta)

    @property
    def branching_ratio(self) -> float:
        return 0.0 if self.theta is None else float(np.sum(self.theta))

    def _design(self, events, query, T0, T1):
        events = np.sort(np.asarray(events, dtype=float))
        q = np.asarray(query, dtype=float)
        Xb = self.baseline.features(q)
        cb = self.baseline.exposure(T0, T1)
        if self.basis is None:
            return Xb, cb, np.concatenate([self.mu])
        Xk = self.basis.sums(events, q)
        ck = self.basis.integrals(events, T0, T1)
        return np.hstack([Xb, Xk]), np.concatenate([cb, ck]), np.concatenate([self.mu, self.theta])

    def intensity(self, events, grid) -> np.ndarray:
        """lambda(t) on ``grid`` (left limit: an event at t does not count at t itself)."""
        events = np.sort(np.asarray(events, dtype=float))
        grid = np.asarray(grid, dtype=float)
        lam = self.baseline.rate(grid, self.mu)
        if self.basis is not None:
            lam = lam + self.basis.sums(events, grid) @ self.theta
        return lam

    def compensator(self, events, query, T0: float = 0.0) -> np.ndarray:
        """Lambda(q) = integral_{T0}^{q} lambda(s) ds."""
        events = np.sort(np.asarray(events, dtype=float))
        q = np.asarray(query, dtype=float)
        val = self.baseline.cumulative(q, T0) @ self.mu
        if self.basis is not None:
            val = val + self.basis.cumulative(events, q, T0) @ self.theta
        return val

    def loglik(self, events, T1: float, T0: float = 0.0) -> float:
        """Log-likelihood of the events in [T0, T1); events before T0 act as history."""
        events = np.sort(np.asarray(events, dtype=float))
        scored = events[(events >= T0) & (events < T1)]
        X, c, th = self._design(events, scored, T0, T1)
        return linear.loglik_linear(th, X, c)

    def loglik_blocks(self, events, edges) -> np.ndarray:
        """Log-likelihood contribution of each block [edges[k], edges[k+1]) (sums to the window total)."""
        events = np.sort(np.asarray(events, dtype=float))
        edges = np.asarray(edges, dtype=float)
        T0 = edges[0]
        scored = events[(events >= T0) & (events < edges[-1])]
        lam = self.intensity(events, scored)
        comp = self.compensator(events, edges, T0)
        idx = np.searchsorted(edges, scored, side="right") - 1
        logsum = np.bincount(idx, weights=np.log(lam), minlength=edges.size - 1)
        return logsum - np.diff(comp)

    def mean_intensity(self) -> float:
        """Stationary mean rate mu_bar / (1 - n) for a constant baseline (inf if n >= 1)."""
        n = self.branching_ratio
        mu = float(np.mean(self.mu))
        return mu / (1 - n) if n < 1 else float("inf")

    def to_dict(self) -> dict:
        k = self.kernel
        return {"baseline": self.baseline.to_dict(), "mu": self.mu.tolist(),
                "kernel": None if k is None else k.to_dict(), "branching_ratio": self.branching_ratio}


@dataclass
class UnivariateFit:
    family: str
    model: HawkesModel
    T0: float
    T1: float
    n_events: int
    loglik: float
    n_params: int
    converged: bool
    method: str
    se: dict = field(default_factory=dict)
    info: dict = field(default_factory=dict)

    @property
    def branching_ratio(self) -> float:
        return self.model.branching_ratio

    @property
    def kernel(self):
        return self.model.kernel

    @property
    def aic(self) -> float:
        return 2 * self.n_params - 2 * self.loglik

    @property
    def bic(self) -> float:
        return self.n_params * math.log(max(self.n_events, 1)) - 2 * self.loglik

    def summary(self) -> dict:
        k = self.kernel
        out = {"family": self.family, "method": self.method, "n_events": self.n_events, "T0": self.T0,
               "T1": self.T1, "loglik": self.loglik, "n_params": self.n_params, "aic": self.aic, "bic": self.bic,
               "converged": self.converged, "branching_ratio": self.branching_ratio,
               "mu": self.model.mu.tolist(), "kernel": None if k is None else k.to_dict(), "se": self.se}
        if k is not None:
            out["mean_lag"] = k.mean_lag()
        return out


# --------------------------------------------------------------------------------------------- Poisson
def fit_poisson(times, T1: float, T0: float = 0.0, baseline: Baseline | None = None) -> UnivariateFit:
    """MLE of a (possibly piecewise-constant) Poisson rate: mu_k = n_k / exposure_k (tutorial chapter 1)."""
    baseline = baseline or ConstantBaseline()
    t = np.sort(np.asarray(times, dtype=float))
    t = t[(t >= T0) & (t < T1)]
    X = baseline.features(t)
    c = baseline.exposure(T0, T1)
    counts = X.sum(axis=0)
    mu = np.where(c > 0, counts / np.where(c > 0, c, 1), 0.0)
    model = HawkesModel(baseline, mu)
    ll = model.loglik(t, T1, T0)
    se = {"mu": np.where(c > 0, np.sqrt(np.maximum(counts, 0)) / np.where(c > 0, c, 1), np.nan).tolist()}
    return UnivariateFit("poisson", model, T0, T1, t.size, ll, baseline.n_params, True, "closed_form", se)


# --------------------------------------------------------------------------------------- profile fits
def default_shape_bounds(times, T0: float, T1: float, family: str) -> dict:
    """Data-driven search ranges in the data's own time unit.

    Decay rates from 2 / window length (memory as long as half the sample) up to 1000 / median gap
    (memory far shorter than the typical spacing between events); power-law onset scale c over the same
    span of time scales.
    """
    t = np.sort(np.asarray(times, dtype=float))
    span = max(T1 - T0, 1e-12)
    gaps = np.diff(t)
    gaps = gaps[gaps > 0]
    med = float(np.median(gaps)) if gaps.size else span / max(t.size, 1)
    if family == "exponential":
        return {"beta": (2.0 / span, max(1000.0 / med, 4.0 / span))}
    if family == "power_law":
        return {"c": (max(med * 1e-3, span * 1e-9), span / 10.0), "theta": (0.05, 5.0)}
    return {}


def _inner_fit(times_scored, events_all, T0, T1, baseline, basis, theta0=None, upper=None, fixed_zero=None):
    Xb = baseline.features(times_scored)
    cb = baseline.exposure(T0, T1)
    Xk = basis.sums(events_all, times_scored)
    ck = basis.integrals(events_all, T0, T1)
    X = np.hstack([Xb, Xk])
    c = np.concatenate([cb, ck])
    ub = None
    if upper is not None:
        ub = np.concatenate([np.full(Xb.shape[1], np.inf), np.full(Xk.shape[1], upper)])
    return linear.maximize(X, c, theta0=theta0, upper=ub, fixed_zero=fixed_zero)


def fit_hawkes(times, T1: float, T0: float = 0.0, family: str = "exponential", baseline: Baseline | None = None,
               history=None, shape: dict | None = None, shape_bounds: dict | None = None, n_grid: int = 24,
               alpha_max: float | None = None, compute_se: bool = True) -> UnivariateFit:
    """Fit a univariate Hawkes process by profile likelihood.

    family: "exponential" (shape beta optimised), "power_law" (c, theta optimised), "sum_exponential"
    (decays fixed via shape={"betas": [...]}), "histogram" (bins fixed via shape={"edges": [...]}).
    Passing ``shape`` for exponential / power_law fixes the shape instead of optimising it.
    """
    baseline = baseline or ConstantBaseline()
    t = np.sort(np.asarray(times, dtype=float))
    scored = t[(t >= T0) & (t < T1)]
    hist = np.sort(np.asarray(history, dtype=float)) if history is not None and len(history) else np.empty(0)
    hist = hist[hist < T0]
    events_all = np.concatenate([hist, scored])
    info: dict = {}

    def run(shape_dict, warm=None):
        basis = make_basis(family, shape_dict)
        return basis, _inner_fit(scored, events_all, T0, T1, baseline, basis, theta0=warm, upper=alpha_max)

    optimise = family in ("exponential", "power_law") and shape is None
    if family == "power_law" and optimise:
        # precompute the exponential-mixture representation once; each profile evaluation is then O(n M)
        bnds_pl = shape_bounds or default_shape_bounds(scored, T0, T1, family)
        mlag_pl = bnds_pl.get("median_lag", bnds_pl["c"])
        c_min = mlag_pl[0] / math.expm1(math.log(2.0) / bnds_pl["theta"][0])
        s_max = 60.0 / c_min
        s_min = 1e-7 / max(T1 - (events_all[0] if events_all.size else T0), 1e-12)
        lap = PowerLawLaplace(events_all, scored, s_min, s_max)
        Xb_pl = baseline.features(scored)
        cb_pl = baseline.exposure(T0, T1)
        info["laplace_nodes"] = int(lap.s.size)

        def run(shape_dict, warm=None):  # noqa: F811  (power-law fast path)
            basis = PowerLawBasis(float(shape_dict["c"]), float(shape_dict["theta"]))
            xk = lap.sums(basis.c, basis.theta)[:, None]
            ck = basis.integrals(events_all, T0, T1)
            X = np.hstack([Xb_pl, xk])
            cc = np.concatenate([cb_pl, ck])
            ub = None if alpha_max is None else np.concatenate([np.full(Xb_pl.shape[1], np.inf), [alpha_max]])
            return basis, linear.maximize(X, cc, theta0=warm, upper=ub)
    if not optimise:
        if shape is None:
            need = {"sum_exponential": 'shape={"betas": [...]} (the fixed decay rates, e.g. [0.1, 1.0, 10.0])',
                    "histogram": 'shape={"edges": [...]} (kernel bin edges in lag units, e.g. [0, 0.5, 1, 2, 4])'}
            raise ValueError(f"family {family} needs {need.get(family, 'shape=...')}")
        basis, lf = run(shape)
        best_shape = dict(shape)
    elif family == "exponential":
        lo, hi = (shape_bounds or default_shape_bounds(scored, T0, T1, family))["beta"]
        grid = np.exp(np.linspace(math.log(lo), math.log(hi), n_grid))
        vals = []
        for b in grid:
            vals.append(run({"beta": b})[1].loglik)
        vals = np.array(vals)
        k = int(np.nanargmax(vals))
        info["profile"] = {"beta": grid.tolist(), "loglik": vals.tolist()}
        a = math.log(grid[max(k - 1, 0)])
        bnd = math.log(grid[min(k + 1, n_grid - 1)])
        res = optimize.minimize_scalar(lambda lb: -run({"beta": math.exp(lb)})[1].loglik, bounds=(a, bnd),
                                       method="bounded", options={"xatol": 1e-7})
        best_shape = {"beta": math.exp(res.x)}
        basis, lf = run(best_shape)
        if vals[k] > lf.loglik:          # grid point better than the refinement (flat profile)
            best_shape = {"beta": grid[k]}
            basis, lf = run(best_shape)
        info["at_shape_bound"] = bool(k == 0 or k == n_grid - 1)
    else:  # power law: 2-D profile over (log median lag, log theta)
        # c and theta trade off along a ridge (a larger onset scale with a steeper tail gives a similar
        # typical delay). Searching over the *median* delay m = c (2^{1/theta} - 1) and theta instead
        # makes the two coordinates nearly orthogonal; L-BFGS-B then handles the box bounds properly.
        bnds = shape_bounds or default_shape_bounds(scored, T0, T1, family)
        mlag = bnds.get("median_lag", bnds["c"])
        lb = np.log([mlag[0], bnds["theta"][0]])
        ub = np.log([mlag[1], bnds["theta"][1]])

        def to_shape(z):
            m, th = math.exp(z[0]), math.exp(z[1])
            return {"c": m / math.expm1(math.log(2.0) / th), "theta": th}

        def negprof(z):
            return -run(to_shape(z))[1].loglik

        gm = np.linspace(lb[0], ub[0], 6)
        gt = np.linspace(lb[1], ub[1], 5)
        surface = np.array([[-negprof(np.array([a, b])) for b in gt] for a in gm])
        info["profile_grid"] = {"median_lag": np.exp(gm).tolist(), "theta": np.exp(gt).tolist(),
                                "loglik": surface.tolist()}
        flat = np.argsort(surface, axis=None)[::-1][:3]
        best_val, best_z = -np.inf, None
        for f_idx in flat:
            i, j = np.unravel_index(f_idx, surface.shape)
            res = optimize.minimize(negprof, np.array([gm[i], gt[j]]), method="L-BFGS-B",
                                    bounds=list(zip(lb, ub)), options={"eps": 1e-4, "ftol": 1e-12, "maxiter": 200})
            if -res.fun > best_val:
                best_val, best_z = -res.fun, np.clip(res.x, lb, ub)
        best_shape = to_shape(best_z)
        basis, lf = run(best_shape)
        info["at_shape_bound"] = bool(np.any(np.abs(best_z - lb) < 1e-3) or np.any(np.abs(best_z - ub) < 1e-3))
        info["loglik_laplace"] = lf.loglik
        if scored.size <= 20000:
            # report the likelihood with the exact O(n K) sums as well (agreement is a built-in check)
            exact = _inner_fit(scored, events_all, T0, T1, baseline, basis, theta0=lf.theta, upper=alpha_max)
            info["loglik_exact"] = exact.loglik
            lf = exact

    B = baseline.n_params
    mu, theta = lf.theta[:B], lf.theta[B:]
    model = HawkesModel(baseline, mu, basis, theta)
    n_shape = len([k for k in ("beta", "c", "theta") if k in best_shape]) if optimise else 0
    n_params = B + basis.n_basis + n_shape
    se_lin = lf.standard_errors()
    se = {"mu": se_lin[:B].tolist(), "theta": se_lin[B:].tolist()}
    if compute_se and optimise:
        se.update(_profile_shape_se(family, best_shape, run))
    info["inner_converged"] = lf.converged
    info["inner_iterations"] = lf.n_iter
    info["at_bound"] = lf.at_bound.tolist()
    fit = UnivariateFit(family, model, T0, T1, scored.size, lf.loglik, n_params, lf.converged, "profile", se, info)
    fit.info["shape"] = best_shape
    return fit


def _profile_shape_se(family, shape, run) -> dict:
    """Standard errors of the shape parameters from the curvature of the profile log-likelihood.

    For a profile likelihood l_p(psi) = max_theta l(theta, psi), -d2 l_p / d psi2 at the optimum equals
    the inverse of the (psi, psi) block of the inverse full information matrix, so the profile curvature
    gives the correct marginal standard error of psi (tutorial section 4.5). Computed on the log scale and
    mapped back with the delta method.
    """
    keys = ["beta"] if family == "exponential" else ["c", "theta"]
    z0 = np.log([shape[k] for k in keys])

    def lp(z):
        return run({k: math.exp(v) for k, v in zip(keys, z)})[1].loglik

    h = 1e-3
    p = len(keys)
    H = np.zeros((p, p))
    f0 = lp(z0)
    for i in range(p):
        for j in range(i, p):
            ei = np.zeros(p); ei[i] = h
            ej = np.zeros(p); ej[j] = h
            if i == j:
                H[i, i] = (lp(z0 + ei) - 2 * f0 + lp(z0 - ei)) / h ** 2
            else:
                H[i, j] = H[j, i] = (lp(z0 + ei + ej) - lp(z0 + ei - ej) - lp(z0 - ei + ej) + lp(z0 - ei - ej)) / (4 * h * h)
    # "theta" already names the kernel weights' standard errors (se["theta"][k], the branching ratio's for one
    # basis function), so the power law's tail exponent theta is reported as "tail_theta".
    names = {"theta": "tail_theta"}
    out = {}
    try:
        cov = np.linalg.inv(-H)
        for i, k in enumerate(keys):
            v = cov[i, i]
            out[f"log_{names.get(k, k)}"] = float(math.sqrt(v)) if v > 0 else float("nan")
            out[names.get(k, k)] = float(math.exp(z0[i]) * math.sqrt(v)) if v > 0 else float("nan")
    except np.linalg.LinAlgError:
        for k in keys:
            out[names.get(k, k)] = float("nan")
    return out


def refit_baseline(model: HawkesModel, events, T1: float, T0: float, baseline: Baseline | None = None):
    """Re-estimate only the baseline on [T0, T1) with the excitation (kernel and weights) frozen.

    Used for intraday out-of-sample tests: a morning cannot reveal the afternoon's seasonal level, so every
    model gets its baseline re-fitted on the test window while the excitation parameters stay at their
    training values. The frozen excitation enters the solver as a fixed intensity offset.
    Returns (new model, log-likelihood on the window).
    """
    baseline = baseline or model.baseline
    ev = np.sort(np.asarray(events, dtype=float))
    ev = ev[ev < T1]
    scored = ev[ev >= T0]
    Xb = baseline.features(scored)
    cb = baseline.exposure(T0, T1)
    if model.basis is None:
        lf = linear.maximize(Xb, cb)
    else:
        off = model.basis.sums(ev, scored) @ model.theta
        oexp = float(model.basis.integrals(ev, T0, T1) @ model.theta)
        lf = linear.maximize(Xb, cb, offset=off, offset_exposure=oexp)
    return HawkesModel(baseline, lf.theta, model.basis, model.theta), lf.loglik


# ------------------------------------------------------------------- textbook exponential likelihood
def loglik_exp(times, T: float, mu: float, alpha: float, beta: float) -> float:
    """Exponential-kernel log-likelihood on [0, T] with the O(n) recursion (tutorial eq. 3.4)."""
    t = np.sort(np.asarray(times, dtype=float))
    A = decay_sums_loop(t, beta)
    lam = mu + alpha * beta * A
    if np.any(lam <= 0):
        return -np.inf
    comp = mu * T + alpha * np.sum(-np.expm1(-beta * (T - t)))
    return float(np.sum(np.log(lam)) - comp)


def loglik_exp_grad(times, T: float, mu: float, alpha: float, beta: float):
    """Log-likelihood and its analytic gradient in (mu, alpha, beta) (tutorial eq. 4.7)."""
    t = np.sort(np.asarray(times, dtype=float))
    A = decay_sums_loop(t, beta)                    # sum_{j<i} e^{-beta (t_i - t_j)}
    U = lagged_decay_sums(t, t, beta)               # sum_{j<i} (t_i - t_j) e^{-beta (t_i - t_j)}
    lam = mu + alpha * beta * A
    tail = T - t
    e = np.exp(-beta * tail)
    ll = float(np.sum(np.log(lam)) - mu * T - alpha * np.sum(1 - e))
    inv = 1.0 / lam
    g_mu = float(np.sum(inv) - T)
    g_alpha = float(np.sum(beta * A * inv) - np.sum(1 - e))
    # d lambda_i / d beta = alpha (A_i - beta U_i);  d comp / d beta = alpha sum (T - t_j) e^{-beta (T - t_j)}
    g_beta = float(np.sum(alpha * (A - beta * U) * inv) - alpha * np.sum(tail * e))
    return ll, np.array([g_mu, g_alpha, g_beta])


def fit_exp_direct(times, T: float, x0=None) -> UnivariateFit:
    """Joint MLE of (mu, alpha, beta) with L-BFGS-B on log-parameters and the analytic gradient."""
    t = np.sort(np.asarray(times, dtype=float))
    n = t.size
    if x0 is None:
        x0 = np.log([0.5 * n / T, 0.5, 10.0 * n / T])
    else:
        x0 = np.log(x0)

    def f(z):
        p = np.exp(z)
        ll, g = loglik_exp_grad(t, T, *p)
        if not np.isfinite(ll):
            return 1e300, np.zeros(3)
        return -ll, -g * p          # chain rule for the log transform

    res = optimize.minimize(f, x0, jac=True, method="L-BFGS-B", options={"maxiter": 2000, "ftol": 1e-14, "gtol": 1e-9})
    mu, alpha, beta = np.exp(res.x)
    model = HawkesModel.from_kernel(mu, ExpKernel(alpha, beta))
    return UnivariateFit("exponential", model, 0.0, T, n, -float(res.fun), 3, bool(res.success), "direct_lbfgsb",
                         info={"n_iter": int(res.nit), "message": str(res.message)})


def fit_exp_em(times, T: float, mu0=None, alpha0: float = 0.5, beta0=None, n_iter: int = 500, tol: float = 1e-10,
               keep_history: bool = True) -> UnivariateFit:
    """EM algorithm for the exponential Hawkes process (Veen & Schoenberg 2008), O(n) per iteration.

    E-step: event i is an immigrant with probability p_ii = mu / lambda_i and a child of j < i with
    probability p_ij = alpha beta e^{-beta (t_i - t_j)} / lambda_i. Only three sums over these
    probabilities are needed, and they reduce to the decay sums A_i and U_i:
        sum_i p_ii,   sum_{i,j} p_ij = sum_i alpha beta A_i / lambda_i,   sum p_ij (t_i - t_j) = sum alpha beta U_i / lambda_i.
    M-step: mu = sum p_ii / T; alpha and beta maximise the expected complete-data log-likelihood
        Q = N_off (log alpha + log beta) - beta L - alpha sum_j (1 - e^{-beta (T - t_j)}),
    giving alpha = N_off / sum_j (1 - e^{-beta(T - t_j)}) and a 1-D root for beta (edge-corrected).
    """
    t = np.sort(np.asarray(times, dtype=float))
    n = t.size
    mu = 0.5 * n / T if mu0 is None else mu0
    alpha = alpha0
    beta = 10.0 * n / T if beta0 is None else beta0
    hist = []
    prev = -np.inf
    tail = T - t
    it = 0
    for it in range(1, n_iter + 1):
        A = decay_sums(t, t, beta)
        U = lagged_decay_sums(t, t, beta)
        lam = mu + alpha * beta * A
        ll = float(np.sum(np.log(lam)) - mu * T - alpha * np.sum(-np.expm1(-beta * tail)))
        hist.append({"iter": it, "loglik": ll, "mu": mu, "alpha": alpha, "beta": beta})
        if abs(ll - prev) < tol * max(1.0, abs(ll)):
            break
        prev = ll
        p_imm = mu / lam
        n_off = float(np.sum(alpha * beta * A / lam))
        lag_w = float(np.sum(alpha * beta * U / lam))
        mu = float(np.sum(p_imm) / T)

        def q_beta(b):
            # dQ/dbeta with alpha profiled out: N_off / b - L - N_off * S1(b) / S0(b)
            e = np.exp(-b * tail)
            s0 = np.sum(1 - e)
            s1 = np.sum(tail * e)
            return n_off / b - lag_w - n_off * s1 / s0

        lo, hi = beta / 50, beta * 50
        try:
            if q_beta(lo) > 0 > q_beta(hi):
                beta = optimize.brentq(q_beta, lo, hi, xtol=1e-12 * beta)
            else:
                beta = n_off / lag_w if lag_w > 0 else beta
        except ValueError:
            beta = n_off / lag_w if lag_w > 0 else beta
        alpha = n_off / float(np.sum(-np.expm1(-beta * tail)))
    model = HawkesModel.from_kernel(mu, ExpKernel(alpha, beta))
    ll = loglik_exp(t, T, mu, alpha, beta)
    return UnivariateFit("exponential", model, 0.0, T, n, ll, 3, it < n_iter, "em",
                         info={"history": hist if keep_history else [], "n_iter": it})
