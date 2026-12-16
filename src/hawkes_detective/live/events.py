"""Live events and the rule that merges exchange fills into trades.

One aggressive order that fills against several resting orders is reported by an exchange as several fills with
the same timestamp. Counted separately they would look like a burst of self-excited events at lag zero, so they
are merged into one trade, exactly as the ITCH executions are merged by timestamp and aggressor side
(data/events.py). The merge key is chosen per venue: Coinbase reports the taker's order id, Kraken reports the
timestamp and the taker's side.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timezone

LABELS = ("live", "replay", "synthetic")


@dataclass
class LiveEvent:
    """One event of one stream.

    stream   e.g. "coinbase:BTC-USD", "replay:itch-nasdaq-20191230:NVDA", "synthetic:demo"
    t        event time in seconds (epoch seconds for live feeds; the replayed clock for replays)
    seq      source sequence number used to de-duplicate (first trade id of a merged trade)
    label    "live", "replay" or "synthetic": where the event comes from, kept on every stored row
    received local wall-clock time of arrival (epoch seconds); None for replays and simulations
    """
    stream: str
    t: float
    seq: int
    label: str
    price: float = math.nan
    size: float = math.nan
    side: str = ""
    n_fills: int = 1
    received: float | None = None

    def __post_init__(self):
        if self.label not in LABELS:
            raise ValueError(f"label must be one of {LABELS}")

    def row(self, session: str) -> tuple:
        return (self.stream, int(self.seq), float(self.t), _num(self.price), _num(self.size), self.side,
                int(self.n_fills), self.label, self.received, session)


def _num(x):
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else float(x)


@dataclass
class _Pending:
    key: tuple
    stream: str
    seq: int
    t: float
    price: float
    size: float
    side: str
    label: str
    received: float | None
    n_fills: int = 1
    notional: float = field(default=0.0)

    def add(self, price: float, size: float, received: float | None):
        self.n_fills += 1
        self.size += size
        self.notional += price * size
        self.price = price                      # last fill price
        if received is not None:
            self.received = received

    def event(self) -> LiveEvent:
        return LiveEvent(self.stream, self.t, self.seq, self.label, self.price, self.size, self.side, self.n_fills,
                         self.received)


class FillMerger:
    """Merges consecutive fills with the same key into one trade per stream.

    A merged trade is released when a fill with a different key arrives on the same stream, or by ``flush``
    (called on heartbeats and when the feed has been quiet for a moment), so no trade is held back for long.
    """

    def __init__(self, label: str = "live"):
        self.label = label
        self.pending: dict[str, _Pending] = {}

    def add(self, stream: str, key: tuple, seq: int, t: float, price: float, size: float, side: str,
            received: float | None) -> list[LiveEvent]:
        out = []
        p = self.pending.get(stream)
        if p is not None and p.key != key:
            out.append(p.event())
            p = None
        if p is None:
            self.pending[stream] = _Pending(key, stream, seq, t, price, size, side, self.label, received,
                                            notional=price * size)
        else:
            p.add(price, size, received)
        return out

    def flush(self, stream: str | None = None, now: float | None = None, min_age: float = 0.0) -> list[LiveEvent]:
        """Release pending trades (of one stream, or all); with ``now``, only those last touched >= min_age ago."""
        out = []
        for s in list(self.pending):
            if stream is not None and s != stream:
                continue
            p = self.pending[s]
            if now is not None and p.received is not None and now - p.received < min_age:
                continue
            out.append(p.event())
            del self.pending[s]
        return out


def parse_iso_utc(s: str) -> float:
    """'2026-12-14T15:04:05.123456Z' (or ...+00:00) -> epoch seconds, keeping every fractional digit.

    Written out by hand because datetime.fromisoformat only accepts 'Z' from Python 3.11 and rounds beyond
    microseconds."""
    s = s.strip()
    if s.endswith("Z"):
        s = s[:-1]
    elif s.endswith("+00:00"):
        s = s[:-6]
    if "." in s:
        main, frac = s.split(".", 1)
    else:
        main, frac = s, ""
    dt = datetime.strptime(main, "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    return dt.timestamp() + (float("0." + frac) if frac else 0.0)


def iso_utc(t: float | None) -> str | None:
    if t is None or not math.isfinite(t):
        return None
    return datetime.fromtimestamp(t, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
