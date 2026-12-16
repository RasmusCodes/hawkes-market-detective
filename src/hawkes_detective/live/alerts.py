"""Alert rule with hysteresis for a live intensity ratio.

The ratio r(t) = lambda(t-) / lambda_bar compares the model intensity with the stream's mean event rate over the
calibration window (lambda_bar = events / window length). It is evaluated on a fixed clock grid (1 s by default),
as in the out-of-sample alert studies (HMD-X3-ALERTS-ITCH and HMD-X3-ALERTS-DAYS: alert when r >= 3 on a 1-s grid).

A live rule needs two things a backtest of single grid points does not:
  * hysteresis: an episode opens when r >= enter and closes only when r <= exit (exit < enter), so a ratio that
    hovers around the threshold does not open and close an alert every second;
  * a cooldown: after an episode closes, no new one opens for ``cooldown`` seconds.
Each episode records its start, end, peak ratio and the number of events inside it. What an alert is worth is an
empirical question: on the ITCH sample days the next five minutes after r >= 3 were busier than other moments on
70% of new symbol-days, short of the pre-registered 80% (HMD-X3-ALERTS-DAYS).
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass

__all__ = ["AlertConfig", "Episode", "AlertMachine"]


@dataclass(frozen=True)
class AlertConfig:
    enter: float = 3.0
    exit: float = 1.5
    cooldown: float = 60.0

    def __post_init__(self):
        if not (self.enter > self.exit > 0):
            raise ValueError("need enter > exit > 0")
        if self.cooldown < 0:
            raise ValueError("cooldown must be >= 0")


@dataclass
class Episode:
    stream: str
    start: float
    peak_ratio: float
    peak_time: float
    params_version: int
    end: float | None = None
    n_events: int = 0
    truncated: bool = False          # still open when the session stopped

    @property
    def duration(self) -> float:
        return math.nan if self.end is None else self.end - self.start

    def to_dict(self) -> dict:
        d = asdict(self)
        d["duration"] = self.duration
        return d


class AlertMachine:
    """State machine fed one ratio per clock tick and one call per event."""

    def __init__(self, stream: str, cfg: AlertConfig | None = None, keep: int = 500):
        self.stream = stream
        self.cfg = cfg or AlertConfig()
        self.active: Episode | None = None
        self.closed: list[Episode] = []
        self.keep = keep
        self.cooldown_until = -math.inf
        self.n_opened = 0

    def on_tick(self, t: float, ratio: float, params_version: int) -> tuple[str | None, Episode | None]:
        """Returns ("open", episode), ("close", episode) or (None, None)."""
        if not math.isfinite(ratio):
            return None, None
        ep = self.active
        if ep is None:
            if t >= self.cooldown_until and ratio >= self.cfg.enter:
                self.active = Episode(self.stream, t, ratio, t, params_version)
                self.n_opened += 1
                return "open", self.active
            return None, None
        if ratio > ep.peak_ratio:
            ep.peak_ratio, ep.peak_time = ratio, t
        if ratio <= self.cfg.exit:
            return "close", self._close(t)
        return None, None

    def on_event(self) -> None:
        if self.active is not None:
            self.active.n_events += 1

    def _close(self, t: float, truncated: bool = False) -> Episode:
        ep = self.active
        ep.end = t
        ep.truncated = truncated
        self.active = None
        self.cooldown_until = t + self.cfg.cooldown
        self.closed.append(ep)
        if len(self.closed) > self.keep:
            del self.closed[: len(self.closed) - self.keep]
        return ep

    def stop(self, t: float) -> Episode | None:
        """Close an open episode at the end of a session (marked truncated)."""
        return self._close(t, truncated=True) if self.active is not None else None
