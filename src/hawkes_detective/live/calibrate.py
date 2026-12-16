"""Rolling calibration: refit the exponential Hawkes model on a trailing window of a live stream.

Every ``every`` seconds of stream time the model is refitted on the last ``window`` seconds (events in the
``history`` seconds before the window enter only as excitation carried into it) by the profile-likelihood
estimator of the research (univariate.fit_hawkes, constant baseline). A Poisson model is fitted on the same
window as the benchmark. Each fit becomes a numbered parameter set; the engine switches to it at the start of the
next scoring block, so every block is scored with parameters estimated strictly before the block began
(prequential evaluation, no look-ahead).

A fit window never spans a feed gap: after a reconnect or a skipped trade id the engine restarts the observation
window at the first event after the gap. Times are re-based to the window start before fitting, because epoch
seconds (~1.8e9) would cost float precision in the decay sums.
"""
from __future__ import annotations

import math
import time
from dataclasses import asdict, dataclass

import numpy as np

from .. import MODEL_VERSION
from .. import diagnostics as Dg
from .. import univariate as U
from ..baseline import ConstantBaseline
from ..data.provenance import utc_now

__all__ = ["CalibConfig", "ParamSet", "InsufficientData", "fit_window"]


class InsufficientData(ValueError):
    pass


@dataclass(frozen=True)
class CalibConfig:
    window: float = 3600.0       # trailing window (s)
    every: float = 900.0         # refit interval (s of stream time)
    warmup: float = 600.0        # first fit once this much stream has been observed (s)
    min_events: int = 200        # fewer events in the window: no fit
    history: float = 600.0       # events this long before the window start carry excitation into it (s)

    def __post_init__(self):
        if not (self.window > 0 and self.every > 0 and self.warmup > 0 and self.min_events >= 2 and self.history >= 0):
            raise ValueError("invalid calibration settings")


@dataclass
class ParamSet:
    stream: str
    version: int
    fitted_utc: str
    t0: float                    # window start (stream clock)
    t1: float                    # window end (stream clock); the parameters use no event at or after t1
    n_events: int
    mu: float
    alpha: float                 # branching ratio
    beta: float                  # decay rate (1/s); mean lag 1/beta
    se_alpha: float
    mean_rate: float             # events / window length: lambda_bar of the alert ratio and the Poisson rate
    loglik: float
    loglik_poisson: float
    ks_p_hawkes: float           # in-sample time-rescaling KS p-values
    ks_p_poisson: float
    converged: bool
    at_shape_bound: bool
    seconds: float               # wall time of the fit
    model_version: str = MODEL_VERSION

    @property
    def mean_lag(self) -> float:
        return 1.0 / self.beta if self.beta > 0 else math.inf

    @property
    def lr_vs_poisson(self) -> float:
        return 2.0 * (self.loglik - self.loglik_poisson)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["branching_ratio"] = self.alpha
        d["mean_lag_s"] = self.mean_lag
        d["lr_vs_poisson"] = self.lr_vs_poisson
        d["window_s"] = self.t1 - self.t0
        return d


def fit_window(stream: str, times, t0: float, t1: float, version: int, cfg: CalibConfig | None = None) -> ParamSet:
    """Fit H (exponential Hawkes, constant baseline) and P (Poisson) on events in [t0, t1)."""
    cfg = cfg or CalibConfig()
    if not t1 > t0:
        raise ValueError("empty window")
    t = np.sort(np.asarray(times, dtype=float))
    W = t1 - t0
    rel = t - t0
    sc = rel[(rel >= 0) & (rel < W)]
    hist = rel[(rel < 0) & (rel >= -cfg.history)]
    if sc.size < cfg.min_events:
        raise InsufficientData(f"{sc.size} events in the window, need {cfg.min_events}")
    w0 = time.perf_counter()
    fh = U.fit_hawkes(sc, W, 0.0, history=hist, baseline=ConstantBaseline(), compute_se=False)
    fp = U.fit_poisson(sc, W, 0.0)
    ev = np.concatenate([hist, sc])
    ks_h = Dg.ks_exponential(Dg.rescaled_gaps(fh.model.compensator(ev, sc, 0.0)))["p_value"]
    ks_p = Dg.ks_exponential(Dg.rescaled_gaps(fp.model.compensator(sc, sc, 0.0)))["p_value"]
    k = fh.kernel
    se = fh.se.get("theta", [math.nan])
    return ParamSet(stream=stream, version=version, fitted_utc=utc_now(), t0=float(t0), t1=float(t1),
                    n_events=int(sc.size), mu=float(fh.model.mu[0]), alpha=float(k.alpha), beta=float(k.beta),
                    se_alpha=float(se[0]) if len(se) else math.nan, mean_rate=float(sc.size / W),
                    loglik=float(fh.loglik), loglik_poisson=float(fp.loglik), ks_p_hawkes=float(ks_h),
                    ks_p_poisson=float(ks_p), converged=bool(fh.converged),
                    at_shape_bound=bool(fh.info.get("at_shape_bound", False)),
                    seconds=float(time.perf_counter() - w0))
