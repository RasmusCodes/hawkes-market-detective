"""Forecast-evaluation metrics implemented from scratch (checked against scikit-learn in the tests)."""
from __future__ import annotations

import numpy as np
from scipy import stats

__all__ = ["auc", "auc_with_ci", "precision_recall_at", "brier", "log_score_bernoulli", "spearman"]


def auc(y_true, score) -> float:
    """Area under the ROC curve = P(score of a random positive > score of a random negative) (Mann-Whitney),
    ties counted as 1/2. Computed from mid-ranks in O(n log n)."""
    y = np.asarray(y_true, bool)
    s = np.asarray(score, dtype=float)
    n1, n0 = int(y.sum()), int((~y).sum())
    if n1 == 0 or n0 == 0:
        return float("nan")
    r = stats.rankdata(s)          # mid-ranks handle ties
    return float((r[y].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def auc_with_ci(y_true, score, n_boot: int = 500, block: int = 20, rng=None) -> dict:
    """AUC with a moving-block bootstrap 90% interval (blocks keep serial dependence in the outcomes)."""
    rng = rng or np.random.default_rng(0)
    y = np.asarray(y_true, bool)
    s = np.asarray(score, dtype=float)
    n = y.size
    a = auc(y, s)
    if n < 2 * block:
        return {"auc": a, "lo": float("nan"), "hi": float("nan")}
    nb = int(np.ceil(n / block))
    vals = []
    for _ in range(n_boot):
        starts = rng.integers(0, n - block + 1, nb)
        idx = (starts[:, None] + np.arange(block)[None, :]).ravel()[:n]
        v = auc(y[idx], s[idx])
        if np.isfinite(v):
            vals.append(v)
    vals = np.array(vals)
    return {"auc": a, "lo": float(np.quantile(vals, 0.05)), "hi": float(np.quantile(vals, 0.95))}


def precision_recall_at(y_true, flag) -> dict:
    y = np.asarray(y_true, bool)
    f = np.asarray(flag, bool)
    tp = int((y & f).sum())
    fp = int((~y & f).sum())
    fn = int((y & ~f).sum())
    prec = tp / (tp + fp) if tp + fp else float("nan")
    rec = tp / (tp + fn) if tp + fn else float("nan")
    base = float(y.mean()) if y.size else float("nan")
    return {"tp": tp, "fp": fp, "fn": fn, "precision": prec, "recall": rec, "base_rate": base,
            "lift": prec / base if base and np.isfinite(prec) else float("nan"), "alert_rate": float(f.mean()) if f.size else float("nan")}


def brier(y_true, p) -> float:
    y = np.asarray(y_true, dtype=float)
    p = np.asarray(p, dtype=float)
    return float(np.mean((p - y) ** 2))


def log_score_bernoulli(y_true, p, eps: float = 1e-12) -> float:
    y = np.asarray(y_true, dtype=float)
    p = np.clip(np.asarray(p, dtype=float), eps, 1 - eps)
    return float(np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def spearman(x, y) -> float:
    return float(stats.spearmanr(x, y).statistic)
