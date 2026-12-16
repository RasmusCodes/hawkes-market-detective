"""The live service: runs sources, engines, refits, the store, the snapshot and publish/subscribe in one event loop.

Two clocks:
  * deterministic (replays and simulations at full speed): event time alone drives the engines and refits run
    inline, so a run is exactly reproducible;
  * wall clock (live feeds and real-time replays): a 1-s timer advances every engine to
        now - (median arrival delay) - lag
    so ticks continue while a market is quiet; the arrival delay (local receive time minus exchange time) absorbs
    network latency and the offset between the two clocks. Refits run in a worker thread and never block the feed.

The snapshot (JSON, written atomically every few seconds and at the end) holds aggregates only: rates, fitted
parameters, alert episodes, scores and the intensity trace. Raw trades stay in the local SQLite store.
"""
from __future__ import annotations

import asyncio
import json
import math
import os
import statistics
import time
import uuid
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

from .. import MODEL_VERSION, __version__
from ..data.provenance import utc_now
from .alerts import AlertConfig
from .calibrate import CalibConfig, InsufficientData, fit_window
from .engine import EngineConfig, StreamEngine
from .events import LiveEvent, iso_utc
from .store import LiveStore

SNAPSHOT_SCHEMA = "hmd-live-1.0"

__all__ = ["LiveService", "SNAPSHOT_SCHEMA", "new_session_id"]


def new_session_id(mode: str) -> str:
    return f"{mode}-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{uuid.uuid4().hex[:6]}"


def _clean(x):
    """JSON-safe copy: NaN and infinities become null."""
    if isinstance(x, float):
        return x if math.isfinite(x) else None
    if isinstance(x, dict):
        return {k: _clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_clean(v) for v in x]
    if hasattr(x, "item") and not isinstance(x, (str, bytes)):
        try:
            return _clean(x.item())
        except (AttributeError, ValueError):
            pass
    return x


def write_json_atomic(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(_clean(obj), separators=(",", ":"), allow_nan=False), encoding="utf-8")
    os.replace(tmp, path)


class LiveService:
    def __init__(self, sources: list, mode: str, store_path: str | Path | None = None,
                 snapshot_path: str | Path | None = None, ecfg: EngineConfig | None = None,
                 acfg: AlertConfig | None = None, ccfg: CalibConfig | None = None, duration: float | None = None,
                 deterministic: bool = False, lag: float = 2.0, snapshot_every: float = 10.0,
                 session: str | None = None, log=print, t_unit: str | None = None):
        if mode not in ("live", "replay", "synthetic"):
            raise ValueError("mode must be live, replay or synthetic")
        self.sources = sources
        self.mode = mode
        self.ecfg = ecfg or EngineConfig()
        self.acfg = acfg or AlertConfig()
        self.ccfg = ccfg or CalibConfig()
        self.duration = duration
        self.deterministic = deterministic
        self.lag = lag
        self.snapshot_every = snapshot_every
        self.snapshot_path = Path(snapshot_path) if snapshot_path else None
        self.store = LiveStore(store_path) if store_path else None
        self.session = session or new_session_id(mode)
        self.log = log
        self.t_unit = t_unit or ("s_since_0930_et" if mode == "replay" else ("s" if deterministic else "epoch_s"))
        self.engines: dict[str, StreamEngine] = {}
        self.stream_source: dict = {}
        self.subscribers: set[asyncio.Queue] = set()
        self.delays: deque = deque(maxlen=500)
        self.started_utc: str | None = None
        self.ended_utc: str | None = None
        self.running = False
        self.n_events = 0
        self.gap_log: deque = deque(maxlen=200)
        self._fit_tasks: set = set()
        self._stop: asyncio.Event | None = None

    # ---------------------------------------------------------------------------------- config record
    def config(self) -> dict:
        e, a, c = self.ecfg, self.acfg, self.ccfg
        return {"tick_s": e.tick, "block_s": e.block, "trace_step_s": e.trace_step, "horizon_s": e.horizon,
                "alert_enter": a.enter, "alert_exit": a.exit, "alert_cooldown_s": a.cooldown,
                "fit_window_s": c.window, "fit_every_s": c.every, "fit_warmup_s": c.warmup,
                "fit_min_events": c.min_events, "fit_history_s": c.history, "deterministic": self.deterministic,
                "lag_s": self.lag, "duration_s": self.duration}

    # ------------------------------------------------------------------------------------- dispatch
    def engine(self, stream: str, label: str) -> StreamEngine:
        eng = self.engines.get(stream)
        if eng is None:
            eng = StreamEngine(stream, label, self.ecfg, self.acfg, self.ccfg, on_fit_due=self._fit_due,
                               t_unit=self.t_unit)
            self.engines[stream] = eng
        return eng

    def _emitter(self, source):
        def emit(ev: LiveEvent) -> None:
            if ev.stream not in self.stream_source:
                self.stream_source[ev.stream] = source
            self.emit(ev)
        return emit

    def emit(self, ev: LiveEvent) -> None:
        eng = self.engine(ev.stream, ev.label)
        eng.on_event(ev.t)
        self.n_events += 1
        if ev.received is not None:
            self.delays.append(ev.received - ev.t)
        if self.store is not None:
            self.store.buffer_event(ev.row(self.session))
        self._drain(eng)

    def on_gap(self, stream: str | None, t: float | None, kind: str, detail: str = "") -> None:
        self.gap_log.append({"stream": stream, "t": t, "kind": kind, "detail": detail})
        if self.store is not None:
            self.store.add_gap(self.session, stream or "", t, kind, detail)
        if stream is not None and kind in ("skipped_trade_ids", "disconnect") and stream in self.engines:
            self.engines[stream].mark_gap(t if t is not None else math.nan, kind)
        if kind == "disconnect":
            self.log(f"[live] {kind} {stream or ''} {detail}")

    def _drain(self, eng: StreamEngine) -> None:
        for kind, payload in eng.drain():
            if self.store is not None:
                if kind == "params":
                    self.store.add_params(self.session, payload)
                elif kind in ("alert_open", "alert_close"):
                    self.store.upsert_alert(self.session, payload)
                elif kind == "score":
                    self.store.add_score(self.session, payload)
                elif kind == "fit_failed":
                    self.store.add_gap(self.session, eng.stream, payload.get("at"), "fit_failed", payload["error"])
            if kind == "params":
                self.log(f"[live] {eng.stream}: parameters v{payload['version']} fitted on "
                         f"{payload['n_events']} events: alpha {payload['alpha']:.3f}, mean lag "
                         f"{payload['mean_lag_s'] * 1000:.2f} ms, rate {payload['mean_rate']:.3f}/s "
                         f"({payload['seconds']:.1f} s)")
            elif kind == "alert_open":
                self.log(f"[live] {eng.stream}: ALERT ratio {payload['peak_ratio']:.2f}")

    # ------------------------------------------------------------------------------------- refits
    def _fit_due(self, eng: StreamEngine, t0: float, t1: float) -> None:
        times = eng.window_times(t0, t1)
        version = eng.next_version()
        if self.deterministic:
            eng.offer(*self._fit(eng.stream, times, t0, t1, version))
        else:
            task = asyncio.get_running_loop().create_task(self._fit_async(eng, times, t0, t1, version))
            self._fit_tasks.add(task)
            task.add_done_callback(self._fit_tasks.discard)

    def _fit(self, stream, times, t0, t1, version):
        try:
            return fit_window(stream, times, t0, t1, version, self.ccfg), None
        except InsufficientData as e:
            return None, f"skipped: {e}"
        except Exception as e:  # noqa: BLE001  (a failed refit must not stop the feed; it is logged and stored)
            return None, f"{type(e).__name__}: {e}"

    async def _fit_async(self, eng, times, t0, t1, version):
        ps, err = await asyncio.to_thread(self._fit, eng.stream, times, t0, t1, version)
        eng.offer(ps, err)
        self._drain(eng)

    # ---------------------------------------------------------------------------------- background
    def _clock_target(self, stream: str | None = None) -> float | None:
        """Stream time up to which an engine may safely process ticks."""
        src = self.stream_source.get(stream) if stream is not None else None
        c = src.clock() if src is not None else None
        if c is not None:                       # paced replay or simulation: the source knows its own clock
            return c - self.lag
        if not self.delays:
            return None
        return time.time() - statistics.median(self.delays) - self.lag

    async def _clock(self, stop):
        while not stop.is_set():
            try:
                await asyncio.wait_for(stop.wait(), timeout=self.ecfg.tick)
            except asyncio.TimeoutError:
                pass
            for eng in list(self.engines.values()):
                target = self._clock_target(eng.stream)
                if target is not None:
                    eng.advance_to(target)
                    self._drain(eng)

    async def _housekeeping(self, stop):
        last_snap = 0.0
        while not stop.is_set():
            try:
                await asyncio.wait_for(stop.wait(), timeout=1.0)
            except asyncio.TimeoutError:
                pass
            if self.store is not None:
                self.store.flush()
            msg = self.status()
            for q in list(self.subscribers):
                if q.full():
                    try:
                        q.get_nowait()
                    except asyncio.QueueEmpty:
                        pass
                q.put_nowait(msg)
            if self.snapshot_path is not None and time.monotonic() - last_snap >= self.snapshot_every:
                self.write_snapshot()
                last_snap = time.monotonic()

    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=10)
        self.subscribers.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self.subscribers.discard(q)

    def stop(self) -> None:
        if self._stop is not None:
            self._stop.set()

    # ------------------------------------------------------------------------------------------ run
    async def run(self) -> dict:
        stop = asyncio.Event()
        self._stop = stop
        self.started_utc = utc_now()
        self.running = True
        if self.store is not None:
            self.store.open_session(self.session, self.mode, [s.info() for s in self.sources], self.config(),
                                    self.started_utc, MODEL_VERSION)
        self.log(f"[live] session {self.session} ({self.mode}) started")
        src_tasks = [asyncio.create_task(s.run(self._emitter(s), stop, self.on_gap)) for s in self.sources]
        aux = [] if self.deterministic else [asyncio.create_task(self._clock(stop))]
        aux.append(asyncio.create_task(self._housekeeping(stop)))
        timer = asyncio.create_task(asyncio.sleep(self.duration)) if self.duration else None
        error = None
        try:
            pending = set(src_tasks)
            while pending:
                done, _ = await asyncio.wait(pending | ({timer} if timer else set()),
                                             return_when=asyncio.FIRST_COMPLETED)
                if timer is not None and timer in done:
                    break
                for t in done:
                    if t.exception() is not None:
                        error = t.exception()
                pending -= done
                if error is not None:
                    break
        except asyncio.CancelledError:
            error = None
        finally:
            stop.set()
            if timer is not None:
                timer.cancel()
            for t in src_tasks:
                if not t.done():
                    try:
                        await asyncio.wait_for(t, timeout=10)
                    except (asyncio.TimeoutError, asyncio.CancelledError, Exception):  # noqa: BLE001
                        pass
            if self._fit_tasks:
                await asyncio.wait(list(self._fit_tasks), timeout=120)
            for t in aux:
                t.cancel()
            self._finish()
        if error is not None:
            raise error
        return self.snapshot()

    def _finish(self) -> None:
        for eng in self.engines.values():
            src = self.stream_source.get(eng.stream)
            if src is not None and src.end_time is not None and src.finished:
                t_end = src.end_time               # a replay or simulation that ran to its end
            elif self.deterministic:
                t_end = None                       # stopped early: nothing after the last event is processed
            else:
                t_end = self._clock_target(eng.stream)
            eng.finish(t_end)
            self._drain(eng)
        self.running = False
        self.ended_utc = utc_now()
        if self.store is not None:
            self.store.close_session(self.session, self.ended_utc)
        if self.snapshot_path is not None:
            self.write_snapshot()
        self.log(f"[live] session {self.session} ended: {self.n_events} events")

    # ------------------------------------------------------------------------------------ reporting
    def status(self) -> dict:
        return _clean({"session": self.session, "mode": self.mode, "running": self.running,
                       "generated_utc": utc_now(), "n_events": self.n_events,
                       "median_arrival_delay_s": statistics.median(self.delays) if self.delays else None,
                       "streams": [e.status() for e in self.engines.values()]})

    def snapshot(self) -> dict:
        t_unit = self.t_unit
        streams = []
        for e in self.engines.values():
            s = e.snapshot()
            if t_unit == "epoch_s":
                s["first_event_utc"] = iso_utc(s["first_event"])
                s["last_event_utc"] = iso_utc(s["last_event"])
            streams.append(s)
        label_note = {"live": "Live data recorded from a public exchange feed during this session (not a backtest).",
                      "replay": "Replay of recorded historical events through the live engine (historical data, "
                                "not live).",
                      "synthetic": "Simulated events with known parameters (synthetic, not market data)."}[self.mode]
        return _clean({"schema": SNAPSHOT_SCHEMA, "generated_utc": utc_now(), "session": self.session,
                       "mode": self.mode, "label_note": label_note, "t_unit": t_unit,
                       "package_version": __version__, "model_version": MODEL_VERSION,
                       "started_utc": self.started_utc, "ended_utc": self.ended_utc, "running": self.running,
                       "config": self.config(), "sources": [s.info() for s in self.sources],
                       "n_events": self.n_events, "data_quality": {"gaps": list(self.gap_log)[-50:],
                                                                   "n_gap_records": len(self.gap_log)},
                       "streams": streams})

    def write_snapshot(self, path: str | Path | None = None) -> Path:
        p = Path(path) if path else self.snapshot_path
        write_json_atomic(p, self.snapshot())
        return p
