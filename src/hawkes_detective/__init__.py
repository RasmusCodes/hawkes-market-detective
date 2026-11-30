"""Hawkes Market Detective: point-process statistics for financial event data, implemented from scratch.

Modules
-------
decay         exponentially decaying sums (three cross-checked implementations)
linear        concave maximum likelihood for intensities linear in their parameters (EM + projected Newton)
kernels       exponential, sum-of-exponentials, power-law and histogram kernels
baseline      constant and piecewise / periodic baselines
basis         kernel bases (features) used by the estimators
univariate    Poisson, inhomogeneous Poisson and Hawkes models; profile, direct and EM estimators
multivariate  mutually exciting Hawkes processes and network estimation
discrete      discrete-time Hawkes model for binned (daily) data with same-day ties
simulate      thinning (Lewis-Shedler, Ogata) and branching simulation
diagnostics   time-rescaling residuals, KS, Ljung-Box, Newey-West tests
inference     boundary likelihood-ratio tests, Hessians, cluster statistics, Holm correction
causality     pairwise excitation tests, asymmetry, placebo shifts
forecast      expected intensities and counts, alert rules
metrics       AUC, precision/recall, Brier and log scores
"""
__version__ = "1.0.0"
MODEL_VERSION = "hmd-engine-1.0.0"

from .baseline import ConstantBaseline, PiecewiseBaseline  # noqa: E402
from .kernels import ExpKernel, HistogramKernel, PowerLawKernel, SumExpKernel  # noqa: E402
from .univariate import (HawkesModel, UnivariateFit, fit_exp_direct, fit_exp_em, fit_hawkes,  # noqa: E402
                         fit_poisson, loglik_exp)
from .multivariate import MultiFit, MultiHawkesModel, fit_multivariate  # noqa: E402
from .discrete import DiscreteFit, fit_discrete  # noqa: E402

__all__ = [
    "__version__", "MODEL_VERSION",
    "ConstantBaseline", "PiecewiseBaseline",
    "ExpKernel", "SumExpKernel", "PowerLawKernel", "HistogramKernel",
    "HawkesModel", "UnivariateFit", "fit_poisson", "fit_hawkes", "fit_exp_direct", "fit_exp_em", "loglik_exp",
    "MultiHawkesModel", "MultiFit", "fit_multivariate",
    "DiscreteFit", "fit_discrete",
]
