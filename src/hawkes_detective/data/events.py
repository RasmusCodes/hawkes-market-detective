"""Turn raw market data into event series.

Intraday (ITCH):
  * trade events: executions with the same nanosecond timestamp and aggressor side are one aggressive order
    sweeping several resting orders, so they are merged into one trade (otherwise a single market order
    would look like a burst of "self-excited" events at lag 0);
  * mid-price events: changes of the Nasdaq best bid/ask midpoint, split into up and down moves.
Times are seconds since 09:30:00 ET on the trading day; the continuous session is [0, 23400).

Daily:
  * large-move events: |r_t| > k * sigma_{t-1}, with sigma from an exponentially weighted moving average of
    squared returns that uses returns up to t-1 only (no look-ahead), and a burn-in before the first event;
  * raw-threshold events: |r_t| > q, q fixed from the training window only.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

OPEN_NS = 34_200 * 10 ** 9     # 09:30:00
CLOSE_NS = 57_600 * 10 ** 9    # 16:00:00
SESSION_SECONDS = 23_400.0


def load_itch_trades(folder: str | Path, symbol: str) -> pd.DataFrame:
    z = np.load(Path(folder) / f"{symbol}_trades.npz")
    df = pd.DataFrame({k: z[k] for k in z.files})
    df = df[(df.ts >= OPEN_NS) & (df.ts < CLOSE_NS)]
    g = df.groupby(["ts", "aggressor"], sort=True).agg(shares=("shares", "sum"), price_first=("price", "first"),
                                                       price_last=("price", "last"), n_fills=("price", "size"))
    g = g.reset_index()
    g["t"] = (g.ts - OPEN_NS) / 1e9
    return g


def load_itch_mid_changes(folder: str | Path, symbol: str) -> pd.DataFrame:
    z = np.load(Path(folder) / f"{symbol}_quotes.npz")
    q = pd.DataFrame({k: z[k] for k in z.files})
    q = q[(q.bid > 0) & (q.ask > 0) & (q.bid < q.ask)]
    q["mid2"] = q.bid + q.ask                        # twice the mid, integer (price * 1e4 * 2)
    # state at the open: last valid quote before 09:30; then every change during the session
    before = q[q.ts < OPEN_NS]
    sess = q[(q.ts >= OPEN_NS) & (q.ts < CLOSE_NS)]
    start = before.mid2.iloc[-1] if len(before) else (sess.mid2.iloc[0] if len(sess) else np.nan)
    m = sess.mid2.to_numpy()
    prev = np.concatenate([[start], m[:-1]])
    chg = m != prev
    out = sess.loc[chg, ["ts", "bid", "ask", "mid2"]].copy()
    out["direction"] = np.sign(m[chg] - prev[chg]).astype(int)
    out["spread"] = out.ask - out.bid
    # several book updates can share one timestamp: keep the last state per nanosecond
    out = out.groupby("ts").agg(bid=("bid", "last"), ask=("ask", "last"), mid2=("mid2", "last"),
                                spread=("spread", "last")).reset_index()
    prev_mid = np.concatenate([[start], out.mid2.to_numpy()[:-1]])
    out["direction"] = np.sign(out.mid2.to_numpy() - prev_mid).astype(int)
    out = out[out.direction != 0]
    out["t"] = (out.ts - OPEN_NS) / 1e9
    return out.reset_index(drop=True)


def ewma_sigma(returns: pd.Series, lam: float = 0.94, burn: int = 60) -> pd.Series:
    """sigma_t from returns up to and including t (shift by one before using it at t+1).

    The recursion starts at the series' first valid return (a stock that lists in 2009 has no volatility
    history before that), days without a return leave the variance unchanged, and sigma is reported only
    after `burn` valid returns. The starting variance is the mean square of those first `burn` returns,
    which are all in the past by the time sigma is first used.
    """
    r = returns.to_numpy(dtype=float)
    out = np.full(r.size, np.nan)
    ok = np.flatnonzero(np.isfinite(r))
    if ok.size < burn:
        return pd.Series(out, index=returns.index)
    v = float(np.mean(r[ok[:burn]] ** 2))
    count = 0
    for i in range(ok[0], r.size):
        x = r[i]
        if np.isfinite(x):
            v = lam * v + (1 - lam) * x * x
            count += 1
        if count >= burn:
            out[i] = np.sqrt(v)
    return pd.Series(out, index=returns.index)


def large_move_events(returns: pd.DataFrame, k: float = 3.0, lam: float = 0.94, burn: int = 60) -> pd.DataFrame:
    """Boolean frame: |r_t| > k * sigma_{t-1} (sigma from data up to t-1 only); NaN returns are no event."""
    out = {}
    for c in returns.columns:
        r = returns[c]
        sig_prev = ewma_sigma(r, lam, burn).shift(1)
        out[c] = (r.abs() > k * sig_prev) & r.notna() & sig_prev.notna()
    return pd.DataFrame(out, index=returns.index)


def signed_large_moves(returns: pd.DataFrame, k: float = 3.0, lam: float = 0.94, burn: int = 60) -> tuple:
    ev = large_move_events(returns, k, lam, burn)
    return ev & (returns > 0), ev & (returns < 0)
