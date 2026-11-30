"""Directional or merely correlated? Tests on estimated excitation networks (tutorial chapter 10).

Hawkes excitation alpha_de > 0 is "Granger causality for point processes": past type-e events raise the
current type-d intensity beyond what type-d's own past and baseline explain (Eichler, Dahlhaus & Dueck
2017). It is *not* structural causality. Three ways it can be spurious, and the tool for each:

1. Contemporaneous common shocks recorded with coarse clocks (same-day events) -> use the discrete-time
   model, which only lets days < t excite day t, and report same-day co-occurrence separately.
2. A common driver (market or sector news) that hits both series with different delays -> add the driver
   as an extra node and check whether alpha_de survives (``conditional_excitation``).
3. Shared slow variation in activity (both series busier in the same hours or years) -> placebo test:
   shift the source series circularly by a random offset (which keeps its own clustering and its
   intraday/seasonal profile only approximately) and re-estimate; real lead-lag excitation should
   vanish under the shift (``placebo_shift_test``).

Asymmetry: alpha_de vs alpha_ed with a Wald test from the per-target information matrices.
"""
from __future__ import annotations

import numpy as np
from scipy import stats

from .inference import lr_test_boundary
from .multivariate import fit_multivariate

__all__ = ["pairwise_lr_tests", "asymmetry_test", "placebo_shift_test"]


def pairwise_lr_tests(per_type, T1, T0=0.0, full_fit=None, pairs=None, **fit_kwargs) -> list[dict]:
    """LR test of alpha_de = 0 for each requested (target d, source e) pair; boundary-corrected p-values.

    Uses the separability of the likelihood: dropping alpha_de only changes target d's log-likelihood.
    The restricted fit keeps the target's decay at the full-model value (the decay stays identified through
    the other excitations), so the 0.5 chi2_0 + 0.5 chi2_1 reference applies.
    """
    D = len(per_type)
    full = full_fit or fit_multivariate(per_type, T1, T0, **fit_kwargs)
    shapes = [b.shape() for b in full.model.bases]
    pairs = pairs or [(d, e) for d in range(D) for e in range(D) if d != e]
    out = []
    kw = dict(fit_kwargs)
    kw.pop("decay", None)
    kw.pop("shape", None)
    for d, e in pairs:
        fz = np.zeros((D, D), bool)
        fz[d, e] = True
        restricted = fit_multivariate(per_type, T1, T0, decay="fixed", shape=shapes, fixed_zero=fz, **kw)
        test = lr_test_boundary(full.loglik_by_target[d], restricted.loglik_by_target[d])
        out.append({"target": d, "source": e, "alpha": float(full.model.branching_matrix[d, e]),
                    "lr": test["lr"], "p_value": test["p_value"]})
    return out


def asymmetry_test(fit, d: int, e: int) -> dict:
    """Wald test of alpha_de = alpha_ed using the two targets' (independent) standard errors."""
    G = fit.model.branching_matrix
    se = np.sqrt(np.nansum(fit.se_theta ** 2, axis=2))
    a, b = G[d, e], G[e, d]
    sa, sb = se[d, e], se[e, d]
    if not (np.isfinite(sa) and np.isfinite(sb)) or sa + sb == 0:
        return {"alpha_de": float(a), "alpha_ed": float(b), "z": float("nan"), "p_value": float("nan")}
    z = (a - b) / np.sqrt(sa ** 2 + sb ** 2)
    return {"alpha_de": float(a), "alpha_ed": float(b), "z": float(z), "p_value": float(2 * stats.norm.sf(abs(z)))}


def placebo_shift_test(per_type, T1, d: int, e: int, T0: float = 0.0, n_shifts: int = 50, min_shift=None,
                       rng: np.random.Generator | None = None, **fit_kwargs) -> dict:
    """Null distribution of alpha_de when source e is circularly shifted by a random offset.

    The shift wraps the source's events around the window [T0, T1). It preserves the source's own
    clustering but destroys its timing relative to the target, so any alpha_de that survives the shift
    measures shared slow variation or estimation bias, not lead-lag excitation.
    """
    rng = rng or np.random.default_rng(0)
    span = T1 - T0
    min_shift = 0.05 * span if min_shift is None else min_shift
    obs_fit = fit_multivariate([per_type[d], per_type[e]], T1, T0, **fit_kwargs)
    observed = float(obs_fit.model.branching_matrix[0, 1])
    null = []
    for _ in range(n_shifts):
        s = rng.uniform(min_shift, span - min_shift)
        src = per_type[e]
        src = src[(src >= T0) & (src < T1)]
        shifted = np.sort(T0 + np.mod(src - T0 + s, span))
        f = fit_multivariate([per_type[d], shifted], T1, T0, **fit_kwargs)
        null.append(float(f.model.branching_matrix[0, 1]))
    null = np.array(null)
    p = (1 + np.sum(null >= observed)) / (1 + null.size)
    return {"target": d, "source": e, "observed": observed, "null_mean": float(null.mean()),
            "null_q95": float(np.quantile(null, 0.95)), "p_value": float(p), "null": null.tolist()}
