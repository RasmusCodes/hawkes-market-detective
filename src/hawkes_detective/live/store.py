"""SQLite store for live sessions (WAL journal, idempotent writes).

Tables
    sessions  one row per run: id, mode, sources, configuration, start and end
    events    one row per merged trade; primary key (stream, seq), so a trade received twice (reconnect overlap,
              two sessions on the same feed) is stored once and counted as a duplicate
    params    every fitted parameter set (session, stream, version)
    alerts    alert episodes; the row is written when an episode opens and completed when it closes
    scores    prequential scoring blocks (Hawkes vs Poisson log-likelihood)
    gaps      data-quality log: reconnects, skipped trade ids, parse errors

Writes are buffered and committed in one transaction per flush. The store is only touched from the event-loop
thread (refits run in worker threads and never see the connection). Raw events stay in this local file and are
never exported: the published snapshot holds aggregates only.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

SCHEMA_VERSION = "hmd-live-store-1"

_DDL = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS sessions (session TEXT PRIMARY KEY, mode TEXT, sources TEXT, config TEXT,
    started_utc TEXT, ended_utc TEXT, model_version TEXT);
CREATE TABLE IF NOT EXISTS events (stream TEXT NOT NULL, seq INTEGER NOT NULL, t REAL NOT NULL, price REAL,
    size REAL, side TEXT, n_fills INTEGER, label TEXT NOT NULL, received REAL, session TEXT,
    PRIMARY KEY (stream, seq)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS events_by_time ON events (stream, t);
CREATE TABLE IF NOT EXISTS params (session TEXT, stream TEXT, version INTEGER, payload TEXT,
    PRIMARY KEY (session, stream, version));
CREATE TABLE IF NOT EXISTS alerts (session TEXT, stream TEXT, start REAL, end_t REAL, peak_ratio REAL,
    n_events INTEGER, params_version INTEGER, truncated INTEGER, payload TEXT, PRIMARY KEY (session, stream, start));
CREATE TABLE IF NOT EXISTS scores (session TEXT, stream TEXT, block_start REAL, block_end REAL,
    params_version INTEGER, n_events INTEGER, ll_hawkes REAL, ll_poisson REAL, gap INTEGER,
    PRIMARY KEY (session, stream, block_start));
CREATE TABLE IF NOT EXISTS gaps (session TEXT, stream TEXT, t REAL, kind TEXT, detail TEXT);
"""


class LiveStore:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.con = sqlite3.connect(str(self.path))
        self.con.execute("PRAGMA journal_mode=WAL")
        self.con.execute("PRAGMA synchronous=NORMAL")
        self.con.executescript(_DDL)
        self.con.execute("INSERT OR REPLACE INTO meta VALUES ('schema', ?)", (SCHEMA_VERSION,))
        self.con.commit()
        self._events: list[tuple] = []
        self.n_inserted = 0
        self.n_duplicates = 0

    @property
    def journal_mode(self) -> str:
        return self.con.execute("PRAGMA journal_mode").fetchone()[0]

    # --------------------------------------------------------------------------------------- sessions
    def open_session(self, session: str, mode: str, sources: list, config: dict, started_utc: str,
                     model_version: str) -> None:
        self.con.execute("INSERT OR REPLACE INTO sessions VALUES (?, ?, ?, ?, ?, NULL, ?)",
                         (session, mode, json.dumps(sources), json.dumps(config), started_utc, model_version))
        self.con.commit()

    def close_session(self, session: str, ended_utc: str) -> None:
        self.flush()
        self.con.execute("UPDATE sessions SET ended_utc = ? WHERE session = ?", (ended_utc, session))
        self.con.commit()

    # ----------------------------------------------------------------------------------------- events
    def buffer_event(self, row: tuple) -> None:
        self._events.append(row)

    def flush(self) -> tuple[int, int]:
        """Write buffered events in one transaction; returns (inserted, duplicates)."""
        if not self._events:
            self.con.commit()
            return 0, 0
        rows, self._events = self._events, []
        before = self.con.total_changes
        self.con.executemany("INSERT OR IGNORE INTO events VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
        self.con.commit()
        ins = self.con.total_changes - before
        self.n_inserted += ins
        self.n_duplicates += len(rows) - ins
        return ins, len(rows) - ins

    def event_times(self, stream: str, t0: float = float("-inf"), t1: float = float("inf")):
        import numpy as np
        cur = self.con.execute("SELECT t FROM events WHERE stream = ? AND t >= ? AND t < ? ORDER BY t", (stream, t0, t1))
        return np.array([r[0] for r in cur], dtype=float)

    def count(self, table: str, session: str | None = None) -> int:
        if table not in ("events", "params", "alerts", "scores", "gaps", "sessions"):
            raise ValueError(table)
        if session is None:
            return int(self.con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
        return int(self.con.execute(f"SELECT COUNT(*) FROM {table} WHERE session = ?", (session,)).fetchone()[0])

    # --------------------------------------------------------------------------- model and alert output
    def add_params(self, session: str, p: dict) -> None:
        self.con.execute("INSERT OR REPLACE INTO params VALUES (?, ?, ?, ?)",
                         (session, p["stream"], int(p["version"]), json.dumps(p)))

    def upsert_alert(self, session: str, ep: dict) -> None:
        self.con.execute("INSERT OR REPLACE INTO alerts VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                         (session, ep["stream"], ep["start"], ep.get("end"), ep["peak_ratio"], ep["n_events"],
                          ep["params_version"], int(bool(ep.get("truncated"))), json.dumps(ep)))

    def add_score(self, session: str, s: dict) -> None:
        self.con.execute("INSERT OR REPLACE INTO scores VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                         (session, s["stream"], s["block_start"], s["block_end"], s["params_version"], s["n_events"],
                          s["ll_hawkes"], s["ll_poisson"], int(bool(s["gap"]))))

    def add_gap(self, session: str, stream: str, t: float | None, kind: str, detail: str = "") -> None:
        self.con.execute("INSERT INTO gaps VALUES (?, ?, ?, ?, ?)", (session, stream, t, kind, detail))

    def rows(self, sql: str, args: tuple = ()) -> list[tuple]:
        return self.con.execute(sql, args).fetchall()

    def close(self) -> None:
        self.flush()
        self.con.close()
