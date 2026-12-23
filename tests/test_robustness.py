"""Robustness-study helpers (R1-R4) and the Yahoo-only daily mode (no WRDS needed)."""
import json

import numpy as np
import pandas as pd
import pytest

from hawkes_detective import export
from hawkes_detective import univariate as U
from hawkes_detective.data.sources import SEMI_TICKERS, YAHOO_EXTRA
from hawkes_detective.research import daily_studies as D
from hawkes_detective.research import itch_studies as S
from hawkes_detective.research import robustness as R


def test_frozen_carry_forward_poisson_equals_hand_computed_likelihood():
    """A frozen piecewise Poisson model scored on the afternoon is a constant-rate Poisson process there:
    log L = n log(rate) - rate * duration, with rate = the 12:00-13:00 training rate."""
    rng = np.random.default_rng(3)
    t = np.sort(rng.uniform(0, S.DAY, 40_000))
    fit = U.fit_poisson(t[t < S.SPLIT], S.SPLIT, baseline=S.base_pw())
    level = float(np.mean(fit.model.mu[R.LAST_HOUR]))
    m = R.frozen_model(fit.model, level)
    assert np.all(m.mu[R.NB_TRAIN:] == level) and np.all(m.mu[:R.NB_TRAIN] == fit.model.mu[:R.NB_TRAIN])
    n_test = int(((t >= S.SPLIT) & (t < S.DAY)).sum())
    hand = n_test * np.log(level) - level * (S.DAY - S.SPLIT)
    assert m.loglik_blocks(t, S.BLOCKS_TEST).sum() == pytest.approx(hand, rel=1e-12)
    # the training rate in 12:00-13:00 is that hour's count over 3,600 s
    assert level == pytest.approx(((t >= 9000) & (t < S.SPLIT)).sum() / 3600.0, rel=1e-12)


def test_ewma_rate_known_answers():
    assert R.ewma_rate(np.full(3000, 30.0))[-1] == pytest.approx(3.0, rel=1e-12)   # 30 per 10 s = 3 per s
    x = np.zeros(100)
    x[0] = 10.0
    r = R.ewma_rate(x)
    steps = int(R.R3_HALF_LIFE / R.R3_STEP)
    assert r[steps] == pytest.approx(r[0] / 2, rel=1e-12)                          # halves every half-life


def test_logistic_fit_matches_statsmodels():
    sm = pytest.importorskip("statsmodels.api")
    rng = np.random.default_rng(0)
    X = rng.normal(size=(5000, 3))
    p = 1 / (1 + np.exp(-(-0.7 + X @ np.array([0.9, -0.4, 0.0]))))
    y = (rng.random(5000) < p).astype(float)
    w = R.logistic_fit(X, y, ridge=0.0)
    ref = sm.Logit(y, sm.add_constant(X)).fit(disp=0).params
    np.testing.assert_allclose(w, ref, rtol=1e-8, atol=1e-10)
    np.testing.assert_allclose(R.logistic_predict(w, X), 1 / (1 + np.exp(-(sm.add_constant(X) @ ref))), rtol=1e-8)


def _synthetic_yahoo(path):
    rng = np.random.default_rng(7)
    idx = pd.bdate_range("2000-01-03", "2026-06-30")
    cols = SEMI_TICKERS + YAHOO_EXTRA
    vol = 0.01 * np.exp(0.3 * np.sin(np.arange(idx.size) / 400.0))[:, None]
    ret = pd.DataFrame(rng.standard_t(5, size=(idx.size, len(cols))) * vol / np.sqrt(5 / 3), index=idx, columns=cols)
    ret.iloc[0] = np.nan
    ret.to_parquet(path)


def test_yahoo_only_daily_mode_runs_without_crsp(tmp_path, monkeypatch):
    proc = tmp_path / "processed"
    proc.mkdir()
    _synthetic_yahoo(proc / "yahoo_daily_returns.parquet")        # no CRSP file anywhere in this folder
    monkeypatch.setattr(D, "PROC", proc)
    monkeypatch.setattr(export, "RESULTS", tmp_path / "results")
    monkeypatch.setenv("HMD_DAILY_SOURCE", "yahoo")
    assert D.source() == "yahoo"
    Rt = D.load_returns()
    assert list(Rt.columns) == D.NODES and Rt.index[0] == pd.Timestamp("2000-01-03")
    D.run_q1()
    rec = json.loads((tmp_path / "results" / "experiments" / "HMD-Q1-DAILY-YF" / "result.json").read_text(encoding="utf-8"))
    assert [d["dataset"] for d in rec["data"]] == ["yahoo_daily_returns"]
    assert rec["parameters"]["data_source"].startswith("yahoo") and "survivorship" in rec["notes"]
    assert rec["metrics"]["n_series"] == len(D.NODES)
    assert not (tmp_path / "results" / "experiments" / "HMD-Q1-DAILY").exists()   # the CRSP record is never touched
    with pytest.raises(SystemExit):
        D.daily_alert_model()                                     # the live model stays CRSP-trained
    with pytest.raises(SystemExit):
        R.run_r2()
    monkeypatch.setenv("HMD_DAILY_SOURCE", "bloomberg")
    with pytest.raises(ValueError):
        D.source()
    monkeypatch.delenv("HMD_DAILY_SOURCE")
    assert D.source() == "crsp"
