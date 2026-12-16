"""Event sources. Each one runs as an asyncio task and hands events to the service through ``emit``.

    CoinbaseSource   Coinbase Exchange public WebSocket, "matches" channel (no key)       label "live"
    KrakenSource     Kraken WebSocket v2, "trade" channel (no key)                         label "live"
    JsonlTailSource  follows a JSON-lines file another program appends to (an IBKR         label "live" by default
                     gateway, a broker API, a recorder): the integration point for feeds
                     this project does not implement
    ReplaySource     recorded event times replayed in order, optionally at a fixed speed    label "replay"
    SyntheticSource  exact simulation of an exponential Hawkes process (known parameters)  label "synthetic"

The exchange parsers are plain classes (``feed(message, received) -> (events, gaps)``), so they are tested on
fixture messages without a network. Fills are merged into trades (events.FillMerger); trade ids are checked for
jumps, which are reported as gaps; duplicates (ids already seen) are dropped. The trade sent on subscription
(Coinbase ``last_match``, the Kraken snapshot) happened before the session and is used only as the reference id
for gap checks. On a dropped connection the source reconnects with exponential backoff (1 s doubling to 60 s)
and reports a gap for each of its streams.
"""
from __future__ import annotations

import asyncio
import json
import math
import os
import time
from pathlib import Path

import numpy as np

from .events import FillMerger, LiveEvent, parse_iso_utc
from .online import OnlineHawkes, next_event_time

__all__ = ["SourceError", "Source", "CoinbaseParser", "KrakenParser", "CoinbaseSource", "KrakenSource",
           "JsonlTailSource", "ReplaySource", "SyntheticSource", "COINBASE_URL", "KRAKEN_URL"]

COINBASE_URL = "wss://ws-feed.exchange.coinbase.com"
KRAKEN_URL = "wss://ws.kraken.com/v2"


class SourceError(RuntimeError):
    """The venue rejected the request (bad product, unavailable channel): reconnecting would not help."""


class Source:
    label = "live"
    name = "source"
    description = ""

    def __init__(self):
        self.stats = {"messages": 0, "events": 0, "connects": 0, "disconnects": 0, "parse_errors": 0,
                      "duplicates": 0, "gaps": 0, "last_error": None}
        self.streams: list[str] = []
        self.end_time: float | None = None      # replays and simulations: the clock at which the stream ends
        self.finished = False                   # ran to its natural end (not stopped)
        self._pace0: tuple[float, float, float] | None = None    # (stream t0, monotonic t0, speed) when paced

    async def run(self, emit, stop: asyncio.Event, on_gap) -> None:
        raise NotImplementedError

    def clock(self) -> float | None:
        """Current stream time for paced replays and simulations; None for live feeds (wall clock applies)."""
        if self._pace0 is None:
            return None
        t0, w0, speed = self._pace0
        return t0 + speed * (time.monotonic() - w0)

    def info(self) -> dict:
        return {"name": self.name, "label": self.label, "description": self.description, "streams": self.streams,
                "stats": dict(self.stats)}


# ------------------------------------------------------------------------------------------ parsers
class CoinbaseParser:
    """Coinbase Exchange ``matches`` channel -> merged trades.

    A match reports one fill: trade_id (consecutive per product), maker_order_id, taker_order_id, side (the
    MAKER's side), size, price, time. Fills of one taker order are merged into one trade whose side is the taker's.
    """

    def __init__(self, label: str = "live"):
        self.merger = FillMerger(label)
        self.last_id: dict[str, int] = {}
        self.n_fills = 0
        self.n_duplicates = 0

    @staticmethod
    def stream(product: str) -> str:
        return f"coinbase:{product}"

    @staticmethod
    def subscribe_messages(products: list[str]) -> list[dict]:
        return [{"type": "subscribe", "product_ids": list(products), "channels": ["matches", "heartbeat"]}]

    def feed(self, msg: dict, received: float | None) -> tuple[list[LiveEvent], list[dict]]:
        events: list[LiveEvent] = []
        gaps: list[dict] = []
        typ = msg.get("type")
        if typ in ("match", "last_match"):
            product = msg["product_id"]
            s = self.stream(product)
            tid = int(msg["trade_id"])
            last = self.last_id.get(product)
            if last is not None and tid <= last:
                self.n_duplicates += 1
                return events, gaps
            self.last_id[product] = tid
            if typ == "last_match":
                return events, gaps
            t = parse_iso_utc(msg["time"])
            if last is not None and tid > last + 1:
                gaps.append({"stream": s, "t": t, "kind": "skipped_trade_ids", "detail": f"{last + 1}..{tid - 1}"})
            self.n_fills += 1
            taker = {"buy": "sell", "sell": "buy"}.get(msg.get("side", ""), "")
            key = (msg.get("taker_order_id") or msg["time"], taker)
            events += self.merger.add(s, key, tid, t, float(msg["price"]), float(msg["size"]), taker, received)
        elif typ == "heartbeat":
            if msg.get("product_id"):
                events += self.merger.flush(self.stream(msg["product_id"]))
        elif typ == "error":
            raise SourceError(f"coinbase: {msg.get('message', '')} {msg.get('reason', '')}".strip())
        return events, gaps

    def flush(self, now: float | None = None, min_age: float = 0.0) -> list[LiveEvent]:
        return self.merger.flush(now=now, min_age=min_age)


class KrakenParser:
    """Kraken WebSocket v2 ``trade`` channel -> merged trades.

    Each element of ``data`` is one fill: symbol, side (the TAKER's side), price, qty, ord_type, trade_id
    (consecutive per symbol), timestamp. Fills with the same timestamp and side are merged (the ITCH rule).
    """

    def __init__(self, label: str = "live"):
        self.merger = FillMerger(label)
        self.last_id: dict[str, int] = {}
        self.n_fills = 0
        self.n_duplicates = 0

    @staticmethod
    def stream(symbol: str) -> str:
        return "kraken:" + symbol.replace("/", "-")

    @staticmethod
    def subscribe_messages(symbols: list[str]) -> list[dict]:
        return [{"method": "subscribe", "params": {"channel": "trade", "symbol": list(symbols), "snapshot": True}}]

    def feed(self, msg: dict, received: float | None) -> tuple[list[LiveEvent], list[dict]]:
        events: list[LiveEvent] = []
        gaps: list[dict] = []
        ch = msg.get("channel")
        if ch == "trade":
            snap = msg.get("type") == "snapshot"
            for d in msg.get("data", []):
                sym = d["symbol"]
                s = self.stream(sym)
                tid = int(d["trade_id"])
                last = self.last_id.get(sym)
                if last is not None and tid <= last:
                    self.n_duplicates += 1
                    continue
                self.last_id[sym] = tid
                if snap:
                    continue
                t = parse_iso_utc(d["timestamp"])
                if last is not None and tid > last + 1:
                    gaps.append({"stream": s, "t": t, "kind": "skipped_trade_ids", "detail": f"{last + 1}..{tid - 1}"})
                self.n_fills += 1
                side = d.get("side", "")
                events += self.merger.add(s, (d["timestamp"], side), tid, t, float(d["price"]), float(d["qty"]),
                                          side, received)
        elif ch == "heartbeat":
            events += self.merger.flush()
        elif msg.get("method") == "subscribe" and msg.get("success") is False:
            raise SourceError(f"kraken: {msg.get('error', 'subscription rejected')}")
        return events, gaps

    def flush(self, now: float | None = None, min_age: float = 0.0) -> list[LiveEvent]:
        return self.merger.flush(now=now, min_age=min_age)


# --------------------------------------------------------------------------------- WebSocket sources
class _WebSocketSource(Source):
    url = ""

    def __init__(self, parser, subscribe: list[dict], streams: list[str]):
        super().__init__()
        self.parser = parser
        self.subscribe = subscribe
        self.streams = streams

    async def run(self, emit, stop: asyncio.Event, on_gap) -> None:
        import websockets
        from websockets.asyncio.client import connect

        def out(evs):
            for ev in evs:
                self.stats["events"] += 1
                emit(ev)

        backoff = 1.0
        while not stop.is_set():
            try:
                async with connect(self.url, ping_interval=20, ping_timeout=20, open_timeout=20, close_timeout=5,
                                   max_size=2 ** 23) as ws:
                    for m in self.subscribe:
                        await ws.send(json.dumps(m))
                    self.stats["connects"] += 1
                    backoff = 1.0
                    while not stop.is_set():
                        try:
                            raw = await asyncio.wait_for(ws.recv(), timeout=0.25)
                        except asyncio.TimeoutError:
                            out(self.parser.flush(time.time(), 0.2))
                            continue
                        now = time.time()
                        self.stats["messages"] += 1
                        try:
                            msg = json.loads(raw)
                        except ValueError:
                            self.stats["parse_errors"] += 1
                            continue
                        if not isinstance(msg, dict):
                            continue
                        try:
                            evs, gaps = self.parser.feed(msg, now)
                        except SourceError:
                            raise
                        except (KeyError, TypeError, ValueError) as e:
                            self.stats["parse_errors"] += 1
                            on_gap(None, now, "parse_error", repr(e)[:200])
                            continue
                        for g in gaps:
                            self.stats["gaps"] += 1
                            on_gap(g["stream"], g["t"], g["kind"], g["detail"])
                        out(evs)
                        out(self.parser.flush(now, 0.25))
            except SourceError:
                raise
            except (OSError, asyncio.TimeoutError, websockets.exceptions.WebSocketException) as e:
                self.stats["disconnects"] += 1
                self.stats["last_error"] = repr(e)[:300]
                out(self.parser.flush())
                for s in self.streams:
                    self.stats["gaps"] += 1
                    on_gap(s, time.time(), "disconnect", repr(e)[:200])
                try:
                    await asyncio.wait_for(stop.wait(), timeout=backoff)
                except asyncio.TimeoutError:
                    pass
                backoff = min(backoff * 2.0, 60.0)
        out(self.parser.flush())
        self.stats["duplicates"] = self.parser.n_duplicates


class CoinbaseSource(_WebSocketSource):
    url = COINBASE_URL
    name = "coinbase"

    def __init__(self, products: list[str]):
        super().__init__(CoinbaseParser("live"), CoinbaseParser.subscribe_messages(products),
                         [CoinbaseParser.stream(p) for p in products])
        self.description = f"Coinbase Exchange public WebSocket ({COINBASE_URL}), matches channel, no API key: " + \
                           ", ".join(products)


class KrakenSource(_WebSocketSource):
    url = KRAKEN_URL
    name = "kraken"

    def __init__(self, symbols: list[str]):
        super().__init__(KrakenParser("live"), KrakenParser.subscribe_messages(symbols),
                         [KrakenParser.stream(s) for s in symbols])
        self.description = f"Kraken public WebSocket v2 ({KRAKEN_URL}), trade channel, no API key: " + ", ".join(symbols)


# ------------------------------------------------------------------------------------- file source
class JsonlTailSource(Source):
    """Follows a JSON-lines file: one event per line,
    {"stream": "ibkr:NVDA", "t": 1765000000.123, "seq": 17, "price": 181.2, "size": 100, "side": "buy"}.
    ``t`` is epoch seconds and ``seq`` a per-stream sequence number (without it, the microsecond timestamp is used
    as the de-duplication key). Lines may carry "label"; otherwise the source's label applies."""
    name = "jsonl"

    def __init__(self, path: str | Path, label: str = "live", poll: float = 0.2, from_start: bool = False):
        super().__init__()
        self.path = Path(path)
        self.label = label
        self.poll = poll
        self.from_start = from_start
        self.description = f"JSON-lines file {self.path.name} (events appended by another program)"

    def parse_line(self, line: bytes, received: float) -> LiveEvent:
        d = json.loads(line)
        t = float(d["t"])
        seq = int(d["seq"]) if "seq" in d else int(round(t * 1e6))
        return LiveEvent(str(d["stream"]), t, seq, d.get("label", self.label), float(d.get("price", math.nan)),
                         float(d.get("size", math.nan)), str(d.get("side", "")), int(d.get("n_fills", 1)), received)

    async def run(self, emit, stop: asyncio.Event, on_gap) -> None:
        pos = 0
        if not self.from_start and self.path.exists():
            pos = self.path.stat().st_size
        buf = b""
        while not stop.is_set():
            try:
                size = self.path.stat().st_size
            except FileNotFoundError:
                size = None
            if size is not None:
                if size < pos:                      # truncated or replaced: start again from the top
                    pos, buf = 0, b""
                    on_gap(None, time.time(), "file_truncated", str(self.path.name))
                if size > pos:
                    with open(self.path, "rb") as f:
                        f.seek(pos)
                        chunk = f.read(size - pos)
                    pos += len(chunk)
                    buf += chunk
                    *lines, buf = buf.split(b"\n")
                    now = time.time()
                    for line in lines:
                        if not line.strip():
                            continue
                        self.stats["messages"] += 1
                        try:
                            ev = self.parse_line(line, now)
                        except (ValueError, KeyError, TypeError) as e:
                            self.stats["parse_errors"] += 1
                            on_gap(None, now, "parse_error", repr(e)[:200])
                            continue
                        if ev.stream not in self.streams:
                            self.streams.append(ev.stream)
                        self.stats["events"] += 1
                        emit(ev)
            try:
                await asyncio.wait_for(stop.wait(), timeout=self.poll)
            except asyncio.TimeoutError:
                pass


# ------------------------------------------------------------------------------ replay and simulation
async def _pace(speed: float, t: float, t0: float, wall0: float, j: int) -> None:
    if speed > 0:
        due = (t - t0) / speed - (time.monotonic() - wall0)
        if due > 0:
            await asyncio.sleep(due)
    elif j % 2000 == 0:
        await asyncio.sleep(0)


class ReplaySource(Source):
    """Recorded event times replayed in time order (ties broken by stream order). speed = stream seconds per
    wall-clock second; 0 replays as fast as possible (deterministic: used by the tests)."""
    label = "replay"
    name = "replay"

    def __init__(self, streams: dict, speed: float = 0.0, end_time: float | None = None, description: str = ""):
        super().__init__()
        self.data = {k: np.sort(np.asarray(v, dtype=float)) for k, v in streams.items()}
        self.streams = list(self.data)
        self.speed = float(speed)
        self.end_time = end_time
        self.description = description or "replay of recorded event times"

    @classmethod
    def from_itch(cls, day: str, symbols: list[str], venue: str = "nasdaq", kind: str = "trades",
                  speed: float = 0.0, root: str | Path | None = None) -> "ReplaySource":
        import pandas as pd
        from ..data.events import SESSION_SECONDS
        base = Path(root) if root else Path(__file__).resolve().parents[3] / "data" / "processed" / "itch_days"
        f = base / f"{day}_{venue}_{'trades' if kind == 'trades' else 'mid'}.parquet"
        df = pd.read_parquet(f, columns=["symbol", "t"])
        streams = {f"replay:itch-{venue}-{day}:{s}": df.loc[df.symbol == s, "t"].to_numpy() for s in symbols}
        missing = [s for s in symbols if not len(streams[f"replay:itch-{venue}-{day}:{s}"])]
        if missing:
            raise ValueError(f"no {kind} for {missing} in {f.name}")
        return cls(streams, speed, SESSION_SECONDS,
                   f"replay of Nasdaq ITCH {kind} ({venue}, {day}; seconds since 09:30 ET)")

    async def run(self, emit, stop: asyncio.Event, on_gap) -> None:
        names = list(self.data)
        if not names:
            return
        T = np.concatenate([self.data[n] for n in names])
        S = np.concatenate([np.full(self.data[n].size, i) for i, n in enumerate(names)])
        Q = np.concatenate([np.arange(self.data[n].size) for n in names])
        order = np.lexsort((S, T))
        if not order.size:
            return
        wall0 = time.monotonic()
        t0 = float(T[order[0]])
        if self.speed > 0:
            self._pace0 = (t0, wall0, self.speed)
        for j, i in enumerate(order):
            if stop.is_set():
                return
            t = float(T[i])
            await _pace(self.speed, t, t0, wall0, j)
            self.stats["events"] += 1
            emit(LiveEvent(names[S[i]], t, int(Q[i]), "replay"))
        self.finished = not stop.is_set()


class SyntheticSource(Source):
    """Exact event-by-event simulation (online.next_event_time) of an exponential Hawkes process.

    With speed > 0 the events are released in real time (speed = simulated seconds per wall second) and t_start
    defaults to the current epoch time, so the stream behaves like a live feed with known parameters."""
    label = "synthetic"
    name = "synthetic"

    def __init__(self, mu: float, alpha: float, beta: float, seed: int = 1, duration: float = 3600.0,
                 speed: float = 0.0, t_start: float | None = None, stream: str | None = None):
        super().__init__()
        if not (mu > 0 and 0 <= alpha < 1 and beta > 0 and duration > 0):
            raise ValueError("need mu > 0, 0 <= alpha < 1, beta > 0, duration > 0")
        self.mu, self.alpha, self.beta = float(mu), float(alpha), float(beta)
        self.seed = int(seed)
        self.duration = float(duration)
        self.speed = float(speed)
        self.t_start = (time.time() if speed > 0 else 0.0) if t_start is None else float(t_start)
        self.stream = stream or f"synthetic:mu{mu:g}-a{alpha:g}-b{beta:g}-s{seed}"
        self.streams = [self.stream]
        self.end_time = self.t_start + self.duration
        self.description = (f"simulated exponential Hawkes process, mu = {mu:g}/s, alpha = {alpha:g}, "
                            f"beta = {beta:g}/s, seed {seed} (exact Dassios-Zhao sampler)")

    async def run(self, emit, stop: asyncio.Event, on_gap) -> None:
        rng = np.random.default_rng(self.seed)
        st = OnlineHawkes(self.mu, [self.alpha], [self.beta]).start_at(self.t_start)
        wall0 = time.monotonic()
        if self.speed > 0:
            self._pace0 = (self.t_start, wall0, self.speed)
        j = 0
        while not stop.is_set():
            t = next_event_time(st, rng)
            if t >= self.end_time:
                break
            st.update(t)
            await _pace(self.speed, t, self.t_start, wall0, j)
            if stop.is_set():
                return
            self.stats["events"] += 1
            emit(LiveEvent(self.stream, t, j, "synthetic"))
            j += 1
        if self.speed > 0 and not stop.is_set():
            # a real-time stream ends at end_time on the wall clock too
            due = (self.end_time - self.t_start) / self.speed - (time.monotonic() - wall0)
            if due > 0:
                try:
                    await asyncio.wait_for(stop.wait(), timeout=due)
                except asyncio.TimeoutError:
                    pass
        self.finished = not stop.is_set()
