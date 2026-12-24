"""Live layer: the streaming engine must reproduce the batch engine exactly, and every component is tested offline
(fixture messages for the exchange parsers, a temporary SQLite store, deterministic replays and simulations)."""
import asyncio
import json
import math

import numpy as np
import pandas as pd
import pytest

from hawkes_detective import diagnostics as Dg
from hawkes_detective import univariate as U
from hawkes_detective.discrete import geometric_features
from hawkes_detective.kernels import ExpKernel, SumExpKernel
from hawkes_detective.live.alerts import AlertConfig, AlertMachine
from hawkes_detective.live.calibrate import CalibConfig, InsufficientData, ParamSet, fit_window
from hawkes_detective.live.engine import EngineConfig, StreamEngine
from hawkes_detective.live.events import LiveEvent, parse_iso_utc
from hawkes_detective.live.online import OnlineHawkes, next_event_time, simulate_online
from hawkes_detective.live.service import LiveService
from hawkes_detective.live.sources import (CoinbaseParser, JsonlTailSource, KrakenParser, ReplaySource,
                                           SourceError, SyntheticSource)
from hawkes_detective.live.store import LiveStore


def _events(seed=5, n=400, T=100.0, ties=True):
    rng = np.random.default_rng(seed)
    t = np.sort(rng.uniform(0, T, n))
    if ties:
        t = np.sort(np.concatenate([t, t[50:53], t[200:201]]))
    return t


@pytest.mark.parametrize("kernel", [ExpKernel(0.6, 3.0), SumExpKernel(0.5, [0.3, 0.7], [10.0, 0.5])])
def test_online_state_equals_batch_intensity_compensator_and_loglik(kernel):
    t = _events()
    model = U.HawkesModel.from_kernel(0.7, kernel)
    on = OnlineHawkes.from_model(model).start_at(0.0)
    rng = np.random.default_rng(1)
    lam_ev, q_times, q_vals, prev = [], [], [], 0.0
    for x in t:
        q = prev + (x - prev) * rng.uniform()          # a query between events
        q_times.append(q)
        q_vals.append(on.intensity(q))
        lam, _ = on.update(x)
        lam_ev.append(lam)
        prev = x
    np.testing.assert_allclose(lam_ev, model.intensity(t, t), rtol=1e-11)
    np.testing.assert_allclose(q_vals, model.intensity(t, np.array(q_times)), rtol=1e-11)
    T = 101.0
    on.advance(T)
    np.testing.assert_allclose(on.compensator, model.compensator(t, [T], 0.0)[0], rtol=1e-11)
    np.testing.assert_allclose(np.sum(np.log(lam_ev)) - on.compensator, model.loglik(t, T, 0.0), rtol=1e-11)


def test_online_with_history_matches_batch_window_loglik():
    t = _events(seed=7, ties=False)
    model = U.HawkesModel.from_kernel(0.9, ExpKernel(0.5, 2.0))
    T0, T1 = 40.0, 100.0
    on = OnlineHawkes.from_model(model).start_at(T0, t[t < T0])
    ll = sum(math.log(on.update(x)[0]) for x in t[(t >= T0) & (t < T1)])
    on.advance(T1)
    np.testing.assert_allclose(ll - on.compensator, model.loglik(t, T1, T0), rtol=1e-11)


def test_late_event_is_folded_in_exactly():
    model = U.HawkesModel.from_kernel(0.5, ExpKernel(0.4, 1.5))
    on = OnlineHawkes.from_model(model).start_at(0.0)
    on.update(1.0)
    on.update(3.0)
    assert all(math.isnan(v) for v in on.update(2.0))          # arrives late
    assert on.n_late == 1
    ev = np.array([1.0, 2.0, 3.0])
    np.testing.assert_allclose(on.intensity(4.5), model.intensity(ev, [4.5])[0], rtol=1e-12)
    on.advance(6.0)
    np.testing.assert_allclose(on.compensator, model.compensator(ev, [6.0], 0.0)[0], rtol=1e-12)


@pytest.mark.parametrize("theta,betas", [([0.5], [2.0]), ([0.2, 0.3], [10.0, 0.5])])
def test_exact_simulator_passes_time_rescaling_under_the_true_model(theta, betas):
    mu, T = 0.8, 6000.0
    t = simulate_online(mu, theta, betas, T, np.random.default_rng(11))
    n_bar = sum(theta)
    expected = mu * T / (1 - n_bar)
    assert abs(t.size - expected) < 5 * math.sqrt(mu * T / (1 - n_bar) ** 3)
    st = OnlineHawkes(mu, theta, betas).start_at(0.0)
    xi = np.array([st.update(x)[1] for x in t])
    ks = Dg.ks_exponential(xi)
    assert ks["p_value"] > 1e-3
    if len(theta) == 1:
        fit = U.fit_hawkes(t, T, compute_se=False)
        assert abs(fit.kernel.alpha - theta[0]) < 0.06
        assert abs(math.log(fit.kernel.beta / betas[0])) < 0.25


def test_next_event_time_without_excitation_is_exponential():
    st = OnlineHawkes(2.0, [0.0], [1.0]).start_at(0.0)
    rng = np.random.default_rng(3)
    waits = np.array([next_event_time(st, rng) for _ in range(4000)])
    assert Dg.ks_exponential(2.0 * waits)["p_value"] > 1e-3


def test_alert_machine_hysteresis_cooldown_and_counts():
    m = AlertMachine("s", AlertConfig(enter=3.0, exit=1.5, cooldown=10.0))
    seq = [(0, 1.0), (1, 3.5), (2, 2.0), (3, 5.0), (4, 1.6), (5, 1.4), (6, 4.0), (16, 3.2), (17, 1.0)]
    log = []
    for t, r in seq:
        kind, ep = m.on_tick(float(t), r, 7)
        if t in (2, 3):
            m.on_event()
        if kind:
            log.append((kind, t))
    assert log == [("open", 1), ("close", 5), ("open", 16), ("close", 17)]
    first = m.closed[0]
    assert first.peak_ratio == 5.0 and first.peak_time == 3.0 and first.n_events == 2 and first.duration == 4.0
    assert first.params_version == 7 and m.n_opened == 2
    with pytest.raises(ValueError):
        AlertConfig(enter=1.0, exit=2.0)


def _params(mu, alpha, beta, rate, version=1, t1=0.0):
    return ParamSet("s", version, "2026-01-01T00:00:00Z", t1 - 1.0, t1, 100, mu, alpha, beta, 0.01, rate, 0.0, 0.0,
                    0.5, 0.5, True, False, 0.0)


def test_engine_blocks_equal_batch_block_loglik():
    mu, alpha, beta = 0.6, 0.5, 3.0
    t = simulate_online(mu, [alpha], [beta], 2000.0, np.random.default_rng(2))
    eng = StreamEngine("s", "synthetic", EngineConfig(tick=1.0, block=100.0, trace_step=5.0),
                       ccfg=CalibConfig(window=1000.0, warmup=1000.0), on_fit_due=None, t_unit="s")
    rate = 1.2
    eng.pending = _params(mu, alpha, beta, rate)
    for x in t:
        eng.on_event(float(x))
    eng.finish(2000.0)
    sc = eng.scores
    assert sc[0]["block_start"] == 100.0 and sc[-1]["block_end"] == 2000.0 and len(sc) == 19
    model = U.HawkesModel.from_kernel(mu, ExpKernel(alpha, beta))
    edges = np.arange(100.0, 2000.0 + 1, 100.0)
    np.testing.assert_allclose([s["ll_hawkes"] for s in sc], model.loglik_blocks(t, edges), rtol=1e-9, atol=1e-9)
    n = np.histogram(t, edges)[0]
    np.testing.assert_allclose([s["ll_poisson"] for s in sc], n * math.log(rate) - rate * 100.0, rtol=1e-12)
    assert [s["n_events"] for s in sc] == n.tolist()
    tr = eng.snapshot()["trace"]
    assert tr["t"][-1] == 2000.0 and sum(tr["count"]) == t.size
    assert eng.prequential()["blocks"] == 19


def test_engine_config_validation():
    with pytest.raises(ValueError):
        EngineConfig(tick=1.0, block=2.5)
    with pytest.raises(ValueError):
        StreamEngine("s", "live", EngineConfig(history=100.0), ccfg=CalibConfig(window=3600.0))


def test_fit_window_recovers_parameters_and_refuses_thin_windows():
    t = simulate_online(1.0, [0.5], [4.0], 4000.0, np.random.default_rng(8)) + 1000.0
    ps = fit_window("s", t, 1000.0, 5000.0, 3)
    assert ps.version == 3 and ps.n_events == t.size and ps.converged
    assert abs(ps.alpha - 0.5) < 0.07 and abs(math.log(ps.beta / 4.0)) < 0.3
    assert ps.mean_rate == pytest.approx(t.size / 4000.0)
    assert ps.lr_vs_poisson > 50 and ps.ks_p_hawkes > ps.ks_p_poisson
    with pytest.raises(InsufficientData):
        fit_window("s", t[:50], 1000.0, 5000.0, 4)


def _run(svc):
    return asyncio.run(svc.run())


def test_service_synthetic_run_is_prequential_and_reproducible(tmp_path):
    def make(db):
        src = SyntheticSource(1.0, 0.5, 5.0, seed=4, duration=4000.0, speed=0.0)
        return LiveService([src], "synthetic", store_path=db, snapshot_path=tmp_path / "snap.json",
                           ecfg=EngineConfig(block=100.0), ccfg=CalibConfig(window=1500.0, every=500.0, warmup=1000.0),
                           deterministic=True, log=lambda *a: None)
    snap = _run(make(tmp_path / "a.sqlite"))
    s = snap["streams"][0]
    assert snap["mode"] == "synthetic" and s["label"] == "synthetic" and s["n_fits"] >= 6
    hist = {p["version"]: p for p in s["params_history"]}
    for p in s["params_history"]:
        assert p["t1"] <= p["adopted_at"]                      # fitted before it was used
    for sc in s["scores"]:
        p = hist[sc["params_version"]]
        assert p["t1"] <= p["adopted_at"] <= sc["block_start"]
    assert 0.35 < s["params"]["alpha"] < 0.65
    json.dumps(snap, allow_nan=False)
    on_disk = json.loads((tmp_path / "snap.json").read_text(encoding="utf-8"))
    assert on_disk["session"] == snap["session"]
    st = LiveStore(tmp_path / "a.sqlite")
    assert st.count("events") == s["n_events"] and st.count("params") == s["n_fits"]
    assert st.count("scores") == len(s["scores"]) and st.journal_mode == "wal"
    st.close()
    snap2 = _run(make(tmp_path / "b.sqlite"))
    s2 = snap2["streams"][0]
    assert [x["ll_hawkes"] for x in s2["scores"]] == [x["ll_hawkes"] for x in s["scores"]]
    assert s2["params"]["alpha"] == s["params"]["alpha"]


def test_replay_source_runs_through_the_engine_to_the_end(tmp_path):
    rng = np.random.default_rng(0)
    streams = {"replay:a": np.sort(rng.uniform(0, 3000, 3000)), "replay:b": np.sort(rng.uniform(0, 3000, 1500))}
    src = ReplaySource(streams, end_time=3000.0)
    svc = LiveService([src], "replay", ecfg=EngineConfig(block=300.0),
                      ccfg=CalibConfig(window=900.0, every=600.0, warmup=900.0), deterministic=True,
                      t_unit="s", log=lambda *a: None)
    snap = _run(svc)
    by = {s["stream"]: s for s in snap["streams"]}
    assert by["replay:a"]["n_events"] == 3000 and by["replay:b"]["n_events"] == 1500
    assert src.finished and by["replay:a"]["scores"][-1]["block_end"] == 3000.0
    # Poisson data. With no clustering, a slowly decaying kernel can mimic a constant rate (the decay sits on its
    # lower bound and alpha is not identified), so alpha itself is not checked: no fit may look significant in
    # sample, and out of sample the Hawkes model must not beat the Poisson model.
    for s in by.values():
        assert max(p["lr_vs_poisson"] for p in s["params_history"]) < 10
        assert s["prequential"]["gain_total"] < 2.0
    assert snap["label_note"].startswith("Replay")


def test_store_is_idempotent(tmp_path):
    st = LiveStore(tmp_path / "s.sqlite")
    rows = [LiveEvent("x", 1.0 + i, i, "live", 10.0, 1.0, "buy").row("sess") for i in range(5)]
    for r in rows:
        st.buffer_event(r)
    assert st.flush() == (5, 0)
    for r in rows[2:] + [LiveEvent("x", 9.0, 9, "live").row("sess")]:
        st.buffer_event(r)
    assert st.flush() == (1, 3)
    np.testing.assert_allclose(st.event_times("x"), [1, 2, 3, 4, 5, 9])
    st.add_params("sess", {"stream": "x", "version": 1, "alpha": 0.3})
    st.add_params("sess", {"stream": "x", "version": 1, "alpha": 0.3})
    assert st.count("params") == 1 and st.journal_mode == "wal"
    with pytest.raises(ValueError):
        LiveEvent("x", 1.0, 1, "backtest")
    st.close()


def test_coinbase_parser_merges_fills_detects_gaps_and_duplicates():
    p = CoinbaseParser()
    T = "2026-12-14T15:00:00.123456Z"

    def m(tid, taker, side="sell", size="0.5", price="100.0", time=T, typ="match"):
        return {"type": typ, "trade_id": tid, "maker_order_id": f"m{tid}", "taker_order_id": taker, "side": side,
                "size": size, "price": price, "product_id": "BTC-USD", "sequence": 1000 + tid, "time": time}

    assert p.feed({"type": "subscriptions", "channels": []}, 0.0) == ([], [])
    assert p.feed(m(100, "old", time="2026-12-14T14:59:00Z", typ="last_match"), 0.0) == ([], [])
    assert p.feed(m(101, "A"), 1.0) == ([], [])
    assert p.feed(m(102, "A", size="0.25", price="100.5"), 1.0) == ([], [])
    ev, gaps = p.feed(m(103, "B", side="buy"), 1.1)
    assert len(ev) == 1 and not gaps
    a = ev[0]
    assert (a.stream, a.seq, a.n_fills, a.size, a.price, a.side) == ("coinbase:BTC-USD", 101, 2, 0.75, 100.5, "buy")
    assert a.t == pytest.approx(parse_iso_utc(T)) and a.label == "live"
    ev, _ = p.feed({"type": "heartbeat", "product_id": "BTC-USD", "last_trade_id": 103}, 1.2)
    assert len(ev) == 1 and ev[0].seq == 103 and ev[0].side == "sell"
    ev, gaps = p.feed(m(106, "C"), 2.0)
    assert gaps == [{"stream": "coinbase:BTC-USD", "t": parse_iso_utc(T), "kind": "skipped_trade_ids",
                     "detail": "104..105"}]
    assert p.feed(m(106, "C"), 2.0) == ([], []) and p.n_duplicates == 1
    assert [e.seq for e in p.flush()] == [106]
    with pytest.raises(SourceError):
        p.feed({"type": "error", "message": "Failed to subscribe", "reason": "bad product"}, 3.0)


def test_kraken_parser_snapshot_merge_and_gap():
    p = KrakenParser()

    def tr(tid, ts, side="buy", qty=0.1):
        return {"symbol": "BTC/USD", "side": side, "price": 90000.0, "qty": qty, "ord_type": "market",
                "trade_id": tid, "timestamp": ts}

    snap = {"channel": "trade", "type": "snapshot", "data": [tr(10, "2026-12-14T15:00:00.000001Z"),
                                                            tr(11, "2026-12-14T15:00:00.5Z")]}
    assert p.feed(snap, 0.0) == ([], [])
    upd = {"channel": "trade", "type": "update", "data": [tr(12, "2026-12-14T15:00:01.25Z"),
                                                         tr(13, "2026-12-14T15:00:01.25Z", qty=0.3),
                                                         tr(14, "2026-12-14T15:00:01.25Z", side="sell")]}
    ev, gaps = p.feed(upd, 1.0)
    assert len(ev) == 1 and ev[0].n_fills == 2 and ev[0].size == pytest.approx(0.4) and ev[0].stream == "kraken:BTC-USD"
    assert not gaps
    ev, _ = p.feed({"channel": "heartbeat"}, 1.1)
    assert [e.seq for e in ev] == [14]
    ev, gaps = p.feed({"channel": "trade", "type": "update", "data": [tr(17, "2026-12-14T15:00:02Z")]}, 2.0)
    assert gaps[0]["detail"] == "15..16"
    with pytest.raises(SourceError):
        p.feed({"method": "subscribe", "success": False, "error": "Currency pair not supported"}, 3.0)


def test_jsonl_tail_source_follows_appended_lines(tmp_path):
    f = tmp_path / "events.jsonl"
    f.write_text('{"stream": "ibkr:NVDA", "t": 100.0, "seq": 1}\n{"stream": "ibkr:NVDA", "t": 100.5, "seq": 2}\n'
                 '{"stream": "ibkr:NVDA", "t"', encoding="utf-8")
    src = JsonlTailSource(f, from_start=True, poll=0.02)
    got, gaps = [], []

    async def go():
        stop = asyncio.Event()
        task = asyncio.create_task(src.run(got.append, stop, lambda *a: gaps.append(a)))
        await asyncio.sleep(0.15)
        with open(f, "a", encoding="utf-8") as h:
            h.write(': 101.0, "seq": 3, "price": 180.5}\nnot json\n')
        await asyncio.sleep(0.15)
        stop.set()
        await task

    asyncio.run(go())
    assert [(e.seq, e.t) for e in got] == [(1, 100.0), (2, 100.5), (3, 101.0)]
    assert got[2].price == 180.5 and src.stats["parse_errors"] == 1 and gaps[0][2] == "parse_error"


def test_iso_parse_keeps_fractions():
    assert parse_iso_utc("1970-01-01T00:00:01.000001Z") == pytest.approx(1.000001, abs=1e-9)
    assert parse_iso_utc("1970-01-01T00:01:00+00:00") == 60.0


def test_daily_forecast_uses_the_frozen_filter_exactly(tmp_path):
    rng = np.random.default_rng(9)
    idx = pd.bdate_range("2020-01-01", periods=400)
    r = pd.Series(rng.standard_t(4, 400) * 0.02, index=idx)
    m = {"q_abs_return": 0.04, "mu": 0.01, "alpha": 0.3, "beta": 0.2, "t_dof": 4.0, "threshold_hawkes": 0.02,
         "threshold_ewma_t": 0.03}
    from hawkes_detective.data.events import ewma_sigma
    from hawkes_detective.live.daily import run_daily, stock_forecast
    f = stock_forecast(r, m)
    v = ewma_sigma(r).shift(1).notna().to_numpy()
    B = ((r.abs().to_numpy() > 0.04) & v).astype(float)
    F = geometric_features(B[:, None], 0.2)[:, 0]
    a = math.exp(-0.2)
    F_next = a * F[-1] + (1 - a) * B[-1]
    assert f["p_hawkes"] == pytest.approx(1 - math.exp(-(0.01 + 0.3 * F_next)), rel=1e-12)
    np.testing.assert_allclose(f["history"]["p_hawkes"].to_numpy()[:-1], -np.expm1(-(0.01 + 0.3 * F)), rtol=1e-12)
    assert f["alert_hawkes"] == (f["p_hawkes"] > 0.02)
    model = {"source_experiment": "TEST", "stocks": {"AAA": m}}
    mp = tmp_path / "model.json"
    mp.write_text(json.dumps(model), encoding="utf-8")
    R = pd.DataFrame({"AAA": r})
    s1 = run_daily(mp, tmp_path, returns=R.iloc[:-1], log=lambda *a: None)
    s2 = run_daily(mp, tmp_path, returns=R, log=lambda *a: None)
    s3 = run_daily(mp, tmp_path, returns=R, log=lambda *a: None)
    track = pd.read_csv(tmp_path / "daily_track.csv")
    assert len(track) == 2 and s3["track_record"]["rows"] == 2      # one row per as-of date, re-runs idempotent
    first = track.iloc[0]
    assert first["as_of"] == s1["as_of"] and first["next_session"] == s2["as_of"]
    assert first["burst_next"] == float(B[-1])
    assert s2["track_record"]["rows_with_outcome"] == 1
    assert b"\r\n" not in (tmp_path / "daily_alerts.json").read_bytes()   # LF on every platform, like the repo copy


def test_daily_job_ignores_an_unfinished_session():
    from hawkes_detective.live.daily import completed_sessions
    df = pd.DataFrame({"adjclose": [1.0, 2.0, 3.0]}, index=pd.to_datetime(["2026-12-11", "2026-12-14", "2026-12-15"]))
    during = completed_sessions(df, pd.Timestamp("2026-12-15 15:00", tz="UTC"))       # 10:00 in New York
    after = completed_sessions(df, pd.Timestamp("2026-12-15 21:31", tz="UTC"))        # 16:31 in New York
    weekend = completed_sessions(df, pd.Timestamp("2026-12-19 15:00", tz="UTC"))      # Saturday
    assert list(during.adjclose) == [1.0, 2.0] and len(after) == 3 and len(weekend) == 3


def test_daily_price_cache_never_reused_across_the_close(tmp_path):
    from hawkes_detective.live.daily import cache_key, prune_cache
    before = cache_key(pd.Timestamp("2026-12-16 21:29", tz="UTC"))     # 16:29 in New York, session still open
    after = cache_key(pd.Timestamp("2026-12-16 22:00", tz="UTC"))      # 17:00, the scheduled run
    late = cache_key(pd.Timestamp("2026-12-17 01:00", tz="UTC"))       # 20:00 on the 16th, a delayed run
    next_day = cache_key(pd.Timestamp("2026-12-17 22:00", tz="UTC"))   # 17:00 on the 17th
    summer = cache_key(pd.Timestamp("2026-07-15 20:45", tz="UTC"))     # 16:45 EDT
    assert (before, after, late, next_day) == ("20261216-before-close", "20261216-close", "20261216-close",
                                               "20261217-close")
    assert summer == "20260715-close"
    names = ["20261216", "20261216-before-close", "20261216-close", "20261217-before-close", "20261217-close",
             "20261218-close", "20261221-close"]                         # chronological; the first is the old format
    assert sorted(names) == names
    for name in names:
        (tmp_path / name).mkdir()
        (tmp_path / name / "NVDA.json").write_text("{}", encoding="utf-8")
    assert prune_cache(tmp_path, keep=5) == names[:2]
    assert sorted(p.name for p in tmp_path.iterdir()) == names[2:]
    assert prune_cache(tmp_path / "missing") == []


def test_daily_logged_run_records_progress_and_failures(tmp_path, monkeypatch):
    import hawkes_detective.live.daily as D
    from hawkes_detective.cli import main
    log = tmp_path / "logs" / "daily.log"
    monkeypatch.setattr(D, "run_daily", lambda log, **kw: log(f"[daily] ok from {kw['start']}"))
    assert D.run_logged(log, start="2010-01-01") == 0

    def boom(log, **kw):
        log("[daily] fetching")
        raise RuntimeError("chart API unreachable")
    monkeypatch.setattr(D, "run_daily", boom)
    with pytest.raises(SystemExit) as exc:
        main(["live", "daily", "--log", str(log)])
    assert exc.value.code == 1
    text = log.read_text(encoding="utf-8")
    assert "[daily] ok from 2010-01-01" in text and "[daily] fetching" in text
    assert "[daily] FAILED" in text and "RuntimeError: chart API unreachable" in text
    assert "\r\n" not in log.read_bytes().decode("utf-8")


_DAILY_M = {"q_abs_return": 0.04, "mu": 0.01, "alpha": 0.3, "beta": 0.2, "t_dof": 4.0, "threshold_hawkes": 0.02,
            "threshold_ewma_t": 0.03}


def _daily_model(folder, names):
    p = folder / "model.json"
    p.write_text(json.dumps({"source_experiment": "TEST", "stocks": {n: _DAILY_M for n in names}}), encoding="utf-8")
    return p


def _price_path(end="2026-12-23", n=300, seed=3):
    rng = np.random.default_rng(seed)
    return pd.Series(100 * np.exp(np.cumsum(rng.normal(0, 0.02, n))), index=pd.bdate_range(end=end, periods=n))


def _yahoo_file(folder, ticker, closes):
    """Save ``closes`` as a cached chart-API response; NaN = a session that the download returned without prices."""
    vals = [None if pd.isna(v) else float(v) for v in closes]
    ts = [int(pd.Timestamp(f"{d.date()} 09:30", tz="America/New_York").timestamp()) for d in closes.index]
    quote = {k: vals for k in ("open", "high", "low", "close")}
    quote["volume"] = [None if v is None else 1000 for v in vals]
    js = {"chart": {"result": [{"timestamp": ts, "indicators": {"quote": [quote], "adjclose": [{"adjclose": vals}]}}]}}
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{ticker}.json").write_text(json.dumps(js), encoding="utf-8")


def test_daily_gap_is_filled_from_an_earlier_download_that_agrees(tmp_path):
    from hawkes_detective.live.daily import complete_recent, run_daily, stock_forecast
    full, gap, root = _price_path(), pd.Timestamp("2026-12-22"), tmp_path / "yahoo"
    _yahoo_file(root / "20261222-close", "AAA", full[full.index <= gap])           # the evening before: complete
    bad = full.copy()
    bad[gap] = np.nan                                        # what happened on 2026-12-23: 12-22 came back empty
    _yahoo_file(root / "20261223-before-close", "AAA", bad[bad.index < "2026-12-23"])  # agrees, but has the gap too
    _yahoo_file(root / "20261223-close", "AAA", bad)
    lines = []
    s = run_daily(_daily_model(tmp_path, ["AAA"]), tmp_path / "out", cache_dir=root / "20261223-close",
                  log=lines.append)
    f = stock_forecast(full.pct_change(fill_method=None), _DAILY_M)
    assert s["as_of"] == "2026-12-23"                        # not the stale 2026-12-21 that the gap would give
    assert s["stocks"][0]["p_hawkes"] == pytest.approx(f["p_hawkes"], rel=1e-12)
    assert s["stocks"][0]["p_ewma_t"] == pytest.approx(f["p_ewma_t"], rel=1e-12)
    assert "[daily] AAA: no price for 2026-12-22 in this download; taken from the 20261222-close download" in lines
    # a session missing from a download altogether is a gap as well
    _yahoo_file(root / "20261222-close", "BBB", full[full.index <= gap])
    px, left_out = complete_recent(pd.DataFrame({"BBB": full.drop(gap)}), root / "20261223-close", lines.append)
    assert left_out == []
    pd.testing.assert_series_equal(px["BBB"], full, check_names=False, check_freq=False)


def test_daily_stock_with_an_unfillable_gap_is_left_out(tmp_path):
    from hawkes_detective.live.daily import complete_recent
    full, gap = _price_path(), pd.Timestamp("2026-12-22")
    bad = full.copy()
    bad[gap] = np.nan
    lines = []
    # no earlier download at all: AAA goes, BBB (complete) stays
    px, left_out = complete_recent(pd.DataFrame({"AAA": bad, "BBB": full}), tmp_path / "a" / "20261223-close",
                                   lines.append)
    assert left_out == ["AAA"] and list(px.columns) == ["BBB"]
    assert lines[-1] == ("[daily] AAA: left out of this run: no price for 2026-12-22 in this download or an earlier "
                         "one that agrees with it")
    # an earlier download that disagrees before the gap (a dividend rescaled every adjusted close in between)
    _yahoo_file(tmp_path / "b" / "20261222-close", "AAA", full[full.index <= gap] * 0.99)
    assert complete_recent(pd.DataFrame({"AAA": bad}), tmp_path / "b" / "20261223-close", lines.append)[1] == ["AAA"]
    # a download made before the close: its bar for its own date is only the latest trade, so it is never used
    _yahoo_file(tmp_path / "c" / "20261222-before-close", "AAA", full[full.index <= gap])
    assert complete_recent(pd.DataFrame({"AAA": bad}), tmp_path / "c" / "20261223-close", lines.append)[1] == ["AAA"]


def test_daily_first_forecast_and_outcome_are_kept(tmp_path, monkeypatch):
    import hawkes_detective.live.daily as D
    rng = np.random.default_rng(11)
    idx = pd.bdate_range("2020-01-01", periods=300)
    r = pd.Series(rng.standard_t(4, 300) * 0.02, index=idx)
    r.iloc[-2] = 0.001                                       # no burst on the day that scores the first forecast
    mp = _daily_model(tmp_path, ["AAA"])

    def run(returns, when):
        monkeypatch.setattr(D, "utc_now", lambda: when)
        return D.run_daily(mp, tmp_path, returns=pd.DataFrame({"AAA": returns}), log=lambda *a: None)

    run(r.iloc[:-2], "2026-12-21T22:00:15+00:00")
    first = pd.read_csv(tmp_path / "daily_track.csv").iloc[0]
    r2 = r.copy()
    r2.iloc[-40:-2] *= 1.5                                   # a later download disagrees about the history
    assert D.stock_forecast(r2.iloc[:-2], _DAILY_M)["p_ewma_t"] != pytest.approx(first["p_ewma_t"], rel=1e-6)
    run(r2.iloc[:-1], "2026-12-22T22:00:16+00:00")
    t2 = pd.read_csv(tmp_path / "daily_track.csv")
    assert len(t2) == 2
    for c in ("as_of", "p_hawkes", "p_ewma_t", "alert_hawkes", "alert_ewma_t", "run_utc"):
        assert t2.iloc[0][c] == first[c]                     # the forecast made first is the one kept
    assert t2.iloc[0]["next_session"] == str(idx[-2].date()) and t2.iloc[0]["burst_next"] == 0.0
    r3 = r2.copy()
    r3.iloc[-2] = 0.5                                        # a still later download disagrees about the outcome day
    run(r3, "2026-12-23T22:00:20+00:00")
    t3 = pd.read_csv(tmp_path / "daily_track.csv")
    assert len(t3) == 3 and t3.iloc[0]["burst_next"] == 0.0  # the outcome recorded first stays as well
    assert t3.iloc[0]["abs_return_next_over_q"] == pytest.approx(0.001 / 0.04)
    s4 = run(r2, "2026-12-24T22:00:00+00:00")               # the same as-of date again, from different prices
    assert len(pd.read_csv(tmp_path / "daily_track.csv")) == 3
    shown = s4["stocks"][0]                                  # the alerts file shows the recorded forecast
    assert shown["p_hawkes"] == t3.iloc[2]["p_hawkes"] and shown["run_utc"] == "2026-12-23T22:00:20+00:00"
    assert shown["p_hawkes"] != pytest.approx(D.stock_forecast(r2, _DAILY_M)["p_hawkes"], rel=1e-9)


def test_daily_stale_prices_never_replace_a_newer_record(tmp_path):
    from hawkes_detective.live.daily import run_daily
    rng = np.random.default_rng(12)
    idx = pd.bdate_range("2020-01-01", periods=300)
    r = pd.Series(rng.standard_t(4, 300) * 0.02, index=idx)
    R = pd.DataFrame({"AAA": r, "BBB": r.to_numpy()[::-1]}, index=idx)
    mp, lines = _daily_model(tmp_path, ["AAA", "BBB"]), []
    run_daily(mp, tmp_path, returns=R, log=lines.append)
    track = (tmp_path / "daily_track.csv").read_bytes()
    stale = R.copy()
    stale.iloc[-1, 0] = np.nan                               # AAA's prices end a session early in this download
    s = run_daily(mp, tmp_path, returns=stale, log=lines.append)
    day, prev = str(idx[-1].date()), str(idx[-2].date())
    assert (f"[daily] AAA: left out of this run: its prices end at {prev}, before its last recorded as-of date "
            f"{day}") in lines
    assert [x["stock"] for x in s["stocks"]] == ["BBB"] and (tmp_path / "daily_track.csv").read_bytes() == track
    alerts = (tmp_path / "daily_alerts.json").read_bytes()
    with pytest.raises(RuntimeError, match="no stock has complete, current prices"):
        run_daily(mp, tmp_path, returns=R.iloc[:-1], log=lines.append)    # every stock stale: nothing is written
    assert (tmp_path / "daily_track.csv").read_bytes() == track
    assert (tmp_path / "daily_alerts.json").read_bytes() == alerts


def test_cli_synthetic_session(tmp_path):
    from hawkes_detective.cli import main
    snap = tmp_path / "snap.json"
    main(["live", "synthetic", "--T", "1500", "--window", "900", "--every", "300", "--warmup", "600",
          "--db", str(tmp_path / "x.sqlite"), "--snapshot", str(snap)])
    d = json.loads(snap.read_text(encoding="utf-8"))
    assert d["schema"] == "hmd-live-1.0" and d["mode"] == "synthetic" and d["streams"][0]["n_fits"] >= 2
    assert "price" not in json.dumps(d["streams"][0]["trace"])


def test_api_live_endpoints_from_saved_snapshot(tmp_path):
    from fastapi.testclient import TestClient
    from hawkes_detective.api import create_app
    snap = {"schema": "hmd-live-1.0", "session": "s1", "mode": "live", "generated_utc": "x",
            "streams": [{"stream": "coinbase:BTC-USD", "label": "live", "n_events": 5, "rate_last_minute": 0.1,
                         "alert_active": False, "n_alerts": 0, "params": {"version": 2, "alpha": 0.4}}]}
    p = tmp_path / "live.json"
    p.write_text(json.dumps(snap), encoding="utf-8")
    c = TestClient(create_app(snapshot_path=p))
    st = c.get("/api/live/status").json()
    assert st["from_snapshot"] and st["streams"][0]["branching_ratio"] == 0.4 and st["streams"][0]["params_version"] == 2
    assert c.get("/api/live/snapshot").json()["session"] == "s1"
    assert c.get("/api/live/stream").status_code == 503
    c2 = TestClient(create_app(snapshot_path=tmp_path / "missing.json"))
    assert c2.get("/api/live/status").status_code == 404
