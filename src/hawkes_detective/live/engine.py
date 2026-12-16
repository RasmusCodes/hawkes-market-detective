"""Per-stream live engine: clock ticks, alert rule, prequential scoring blocks, traces and parameter adoption.

Event time drives everything. ``on_event(t)`` first processes every clock tick at or before t, then the event.
At a tick g (a multiple of ``tick`` seconds):
  1. the online state moves to g, and its compensator grows by Lambda(previous clock, g);
  2. at a block boundary (a multiple of ``block``) the open scoring block is closed and scored, parameters fitted
     earlier are adopted, and a new block opens. A block is therefore always scored by parameters estimated
     before it began;
  3. the alert rule sees r(g) = lambda(g-) / lambda_bar;
  4. at a trace boundary a trace point is kept (intensity, ratio, events in the step, expected events in the
     next ``horizon`` seconds from forecast.expected_count_exp);
  5. if a refit is due, the engine asks for one through a callback; the result comes back through ``offer``.
Live feeds also call ``advance_to(now)`` from a wall clock, so ticks keep coming while a market is quiet.

Prequential score of a block [a, b): Hawkes sum_{a <= t_i < b} log lambda(t_i-) - Lambda(a, b), Poisson
n log r - r (b - a) with r the event rate of the same calibration window. Their difference, summed over blocks,
is the out-of-sample comparison of Q1 run on the live stream (Newey-West t over blocks). Blocks that contain a
feed gap are kept in the store but left out of the summary.
"""
from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass

import numpy as np
from scipy import stats

from .. import diagnostics as Dg
from ..forecast import expected_count_exp
from .alerts import AlertConfig, AlertMachine
from .calibrate import CalibConfig, ParamSet
from .online import OnlineHawkes

__all__ = ["EngineConfig", "StreamEngine"]


def _is_multiple(a: float, b: float) -> bool:
    r = a / b
    return abs(r - round(r)) < 1e-9 and round(r) >= 1


@dataclass(frozen=True)
class EngineConfig:
    tick: float = 1.0            # alert evaluation grid (s)
    block: float = 300.0         # scoring block (s); 5-minute blocks as in the research
    trace_step: float = 5.0      # trace resolution (s)
    trace_len: int = 720         # trace points kept (one hour at 5 s)
    history: float = 4500.0      # seconds of event times kept in memory (refits and state rebuilds)
    horizon: float = 60.0        # expected-count horizon shown in the trace (s)

    def __post_init__(self):
        if self.tick <= 0 or not _is_multiple(self.block, self.tick) or not _is_multiple(self.trace_step, self.tick):
            raise ValueError("block and trace_step must be whole multiples of tick")


class StreamEngine:
    def __init__(self, stream: str, label: str, ecfg: EngineConfig | None = None, acfg: AlertConfig | None = None,
                 ccfg: CalibConfig | None = None, on_fit_due=None, t_unit: str = "epoch_s"):
        self.stream = stream
        self.label = label
        self.t_unit = t_unit
        self.ecfg = ecfg or EngineConfig()
        self.ccfg = ccfg or CalibConfig()
        if self.ecfg.history < self.ccfg.window + self.ccfg.history:
            raise ValueError("EngineConfig.history must cover the calibration window plus its history")
        self.alerts = AlertMachine(stream, acfg)
        self.on_fit_due = on_fit_due
        self.spb = int(round(self.ecfg.block / self.ecfg.tick))
        self.spt = int(round(self.ecfg.trace_step / self.ecfg.tick))
        self.recent: deque = deque()
        self.params: ParamSet | None = None
        self.pending: ParamSet | None = None
        self.state: OnlineHawkes | None = None
        self.param_history: list[dict] = []
        self.k: int | None = None              # index of the next tick (time k * tick)
        self.obs_start: float | None = None    # start of the gap-free observation period
        self.next_fit: float | None = None
        self.fit_pending = False
        self.n_fits = 0
        self.fit_errors: list[str] = []
        self.blk: dict | None = None
        self.scores: list[dict] = []
        self.trace: deque = deque(maxlen=self.ecfg.trace_len)
        self.step_count = 0
        self.n_events = 0
        self.n_late = 0
        self.n_gaps = 0
        self.t_first: float | None = None
        self.t_last: float | None = None
        self.clock: float | None = None        # time of the last processed tick
        self.outbox: list[tuple[str, dict]] = []

    # ------------------------------------------------------------------------------------------ events
    def on_event(self, t: float) -> None:
        tick = self.ecfg.tick
        if self.k is None:
            self.k = int(math.ceil(t / tick))
        if self.t_first is None:
            self.t_first = t
        if self.obs_start is None:
            self.obs_start = t
            first = t + self.ccfg.warmup
            self.next_fit = first if self.next_fit is None else max(self.next_fit, first)
        self.advance_to(t)
        if self.t_last is not None and t < self.t_last:
            self.n_late += 1
        self.recent.append(t)
        cutoff = t - self.ecfg.history
        while self.recent and self.recent[0] < cutoff:
            self.recent.popleft()
        self.n_events += 1
        self.step_count += 1
        if self.state is not None:
            lam, _ = self.state.update(t)
            if self.blk is not None:
                if math.isfinite(lam):
                    self.blk["n"] += 1
                    self.blk["sum_log"] += math.log(lam)
                else:
                    self.blk["n_late"] += 1
        self.alerts.on_event()
        self.t_last = t if self.t_last is None else max(self.t_last, t)

    def mark_gap(self, t: float, kind: str = "gap") -> None:
        """The feed lost events (reconnect, skipped trade id): flag the open block, restart the fit window."""
        self.n_gaps += 1
        if self.blk is not None:
            self.blk["gap"] = True
        self.obs_start = None

    # ------------------------------------------------------------------------------------------- clock
    def advance_to(self, t: float) -> None:
        """Process every tick at or before t."""
        if self.k is None:
            return
        tick = self.ecfg.tick
        while self.k * tick <= t:
            self._tick(self.k * tick)
            self.k += 1

    def _tick(self, g: float) -> None:
        self.clock = g
        if self.state is not None:
            self.state.advance(g)
        if self.k % self.spb == 0:
            self._block_boundary(g)
        lam = ratio = math.nan
        if self.state is not None:
            lam = self.state.intensity(g)
            ratio = lam / self.params.mean_rate
            kind, ep = self.alerts.on_tick(g, ratio, self.params.version)
            if kind is not None:
                self.outbox.append(("alert_" + kind, ep.to_dict()))
        if self.k % self.spt == 0:
            nxt = math.nan
            if self.state is not None:
                p = self.params
                nxt = (float(expected_count_exp(lam, p.mu, p.alpha, p.beta, self.ecfg.horizon))
                       if p.alpha < 1 else lam * self.ecfg.horizon)
            self.trace.append((g, lam, ratio, self.step_count, nxt))
            self.step_count = 0
        if (self.on_fit_due is not None and not self.fit_pending and self.next_fit is not None
                and self.obs_start is not None and g >= self.next_fit):
            self.fit_pending = True
            self.next_fit = g + self.ccfg.every
            self.on_fit_due(self, max(g - self.ccfg.window, self.obs_start), g)

    def _block_boundary(self, g: float) -> None:
        b = self.blk
        if b is not None:
            ll_h = b["sum_log"] - (self.state.compensator - b["comp0"])
            r = self.params.mean_rate
            ll_p = b["n"] * math.log(r) - r * (g - b["start"])
            score = {"stream": self.stream, "block_start": b["start"], "block_end": g, "params_version": b["version"],
                     "n_events": b["n"], "n_late": b["n_late"], "ll_hawkes": ll_h, "ll_poisson": ll_p,
                     "gap": b["gap"]}
            self.scores.append(score)
            self.outbox.append(("score", score))
            self.blk = None
        if self.pending is not None:
            self._adopt(self.pending, g)
            self.pending = None
        if self.params is not None:
            self.blk = {"start": g, "n": 0, "n_late": 0, "sum_log": 0.0, "comp0": self.state.compensator,
                        "version": self.params.version, "gap": False}

    def _adopt(self, ps: ParamSet, g: float) -> None:
        hist = np.fromiter(self.recent, dtype=float, count=len(self.recent))
        self.state = OnlineHawkes(ps.mu, [ps.alpha], [ps.beta]).start_at(g, hist[hist <= g])
        self.params = ps
        rec = ps.to_dict() | {"adopted_at": g}
        self.param_history.append(rec)
        self.outbox.append(("adopt", {"stream": self.stream, "version": ps.version, "adopted_at": g}))

    # ---------------------------------------------------------------------------------- calibration
    def window_times(self, t0: float, t1: float) -> np.ndarray:
        """Event times in [t0 - calibration history, t1) for a refit."""
        a = np.fromiter(self.recent, dtype=float, count=len(self.recent))
        return np.sort(a[(a >= t0 - self.ccfg.history) & (a < t1)])

    def next_version(self) -> int:
        self.n_fits += 1
        return self.n_fits

    def offer(self, ps: ParamSet | None, error: str | None = None) -> None:
        """Result of a requested refit: adopted at the next block boundary."""
        self.fit_pending = False
        if ps is None:
            self.fit_errors.append(error or "fit failed")
            self.fit_errors = self.fit_errors[-20:]
            self.outbox.append(("fit_failed", {"stream": self.stream, "error": error or "fit failed",
                                               "at": self.clock}))
            return
        self.pending = ps
        self.outbox.append(("params", ps.to_dict()))

    # --------------------------------------------------------------------------------------- finish
    def finish(self, t_end: float | None = None) -> None:
        """End of a session: process ticks up to t_end and close an open alert (the open block is not scored)."""
        if t_end is not None:
            self.advance_to(t_end)
        ep = self.alerts.stop(self.clock if self.clock is not None else (self.t_last or 0.0))
        if ep is not None:
            self.outbox.append(("alert_close", ep.to_dict()))

    def drain(self) -> list[tuple[str, dict]]:
        out, self.outbox = self.outbox, []
        return out

    # ------------------------------------------------------------------------------------- reporting
    def prequential(self) -> dict:
        ok = [s for s in self.scores if not s["gap"]]
        d = np.array([s["ll_hawkes"] - s["ll_poisson"] for s in ok])
        out = {"blocks": len(ok), "blocks_with_gaps": len(self.scores) - len(ok),
               "gain_total": float(d.sum()) if d.size else 0.0,
               "gain_per_block": float(d.mean()) if d.size else math.nan,
               "share_blocks_positive": float((d > 0).mean()) if d.size else math.nan,
               "nw_t": math.nan, "p_one_sided": math.nan}
        if d.size >= 3:
            nw = Dg.newey_west_tstat(d)
            out["nw_t"] = nw["t"]
            out["p_one_sided"] = float(stats.norm.sf(nw["t"])) if math.isfinite(nw["t"]) else math.nan
        return out

    def _rate_last(self, seconds: float = 60.0) -> float:
        if not self.trace:
            return math.nan
        n = max(1, int(round(seconds / self.ecfg.trace_step)))
        pts = list(self.trace)[-n:]
        return sum(p[3] for p in pts) / (len(pts) * self.ecfg.trace_step)

    def status(self) -> dict:
        last = self.trace[-1] if self.trace else None
        p = self.params
        pq = self.prequential()
        return {"stream": self.stream, "label": self.label, "n_events": self.n_events, "clock": self.clock,
                "rate_last_minute": self._rate_last(), "intensity_now": None if last is None else last[1],
                "ratio_now": None if last is None else last[2], "alert_active": self.alerts.active is not None,
                "n_alerts": self.alerts.n_opened, "params_version": None if p is None else p.version,
                "branching_ratio": None if p is None else p.alpha, "mean_lag_s": None if p is None else p.mean_lag,
                "blocks": pq["blocks"], "gain_total": pq["gain_total"], "nw_t": pq["nw_t"]}

    def snapshot(self, max_scores: int = 288, max_alerts: int = 100) -> dict:
        tr = list(self.trace)
        cols = list(zip(*tr)) if tr else [[], [], [], [], []]
        act = self.alerts.active
        return {"stream": self.stream, "label": self.label, "t_unit": self.t_unit, "n_events": self.n_events,
                "n_late": self.n_late, "n_gaps": self.n_gaps, "first_event": self.t_first, "last_event": self.t_last,
                "clock": self.clock, "rate_last_minute": self._rate_last(),
                "params": None if self.params is None else self.params.to_dict(),
                "params_history": self.param_history[-50:], "n_fits": self.n_fits, "fit_errors": self.fit_errors,
                "alert_active": act is not None, "alert": None if act is None else act.to_dict(),
                "alerts": [e.to_dict() for e in self.alerts.closed[-max_alerts:]], "n_alerts": self.alerts.n_opened,
                "alert_rule": {"enter": self.alerts.cfg.enter, "exit": self.alerts.cfg.exit,
                               "cooldown_s": self.alerts.cfg.cooldown, "tick_s": self.ecfg.tick},
                "prequential": self.prequential(), "scores": self.scores[-max_scores:],
                "trace": {"step_s": self.ecfg.trace_step, "horizon_s": self.ecfg.horizon, "t": list(cols[0]),
                          "intensity": list(cols[1]), "ratio": list(cols[2]), "count": list(cols[3]),
                          "expected_next": list(cols[4])}}
