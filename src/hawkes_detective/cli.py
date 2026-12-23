"""Command line: simulate, fit, list results, serve the API and terminal, run live streams.

    hawkes-detective simulate --mu 0.5 --alpha 0.6 --beta 2 --T 1000 --seed 1 --out events.csv
    hawkes-detective fit events.csv --T 1000 [--family exponential|power_law|poisson] [--bins 1]
    hawkes-detective results
    hawkes-detective serve [--port 8823]
    hawkes-detective live run [--coinbase BTC-USD,ETH-USD] [--kraken BTC/USD] [--jsonl FILE] [--duration 3600] [--serve]
    hawkes-detective live replay --day 20191230 --symbols NVDA,AMD [--speed 0]
    hawkes-detective live synthetic --mu 0.5 --alpha 0.6 --beta 2 [--T 3600] [--speed 0]
    hawkes-detective live daily [--log logs/live_daily.log]
    hawkes-detective live status
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]


def _live_args(p, db: str, snapshot: str):
    p.add_argument("--duration", type=float, default=None, help="stop after this many wall-clock seconds")
    p.add_argument("--db", default=db, help="SQLite store (default %(default)s)")
    p.add_argument("--snapshot", default=snapshot, help="JSON snapshot written every few seconds (default %(default)s)")
    p.add_argument("--serve", action="store_true", help="also serve the API and terminal with live endpoints")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8823)
    p.add_argument("--tick", type=float, default=1.0, help="alert evaluation grid (s)")
    p.add_argument("--block", type=float, default=300.0, help="prequential scoring block (s)")
    p.add_argument("--window", type=float, default=3600.0, help="refit window (s)")
    p.add_argument("--every", type=float, default=900.0, help="refit interval (s)")
    p.add_argument("--warmup", type=float, default=600.0, help="first refit after this much data (s)")
    p.add_argument("--min-events", type=int, default=200)
    p.add_argument("--enter", type=float, default=3.0, help="alert opens at lambda / mean rate >= this")
    p.add_argument("--exit", type=float, default=1.5, help="alert closes at lambda / mean rate <= this")
    p.add_argument("--cooldown", type=float, default=60.0)


def _run_service(svc, a):
    import asyncio

    async def both():
        import uvicorn
        from .api import create_app
        server = uvicorn.Server(uvicorn.Config(create_app(live=svc), host=a.host, port=a.port, log_level="warning"))
        srv = asyncio.create_task(server.serve())
        print(f"[live] API and terminal on http://{a.host}:{a.port}/ (live endpoints under /api/live/)")
        try:
            return await svc.run()
        finally:
            server.should_exit = True
            await srv

    try:
        snap = asyncio.run(both() if a.serve else svc.run())
    except KeyboardInterrupt:
        print("[live] stopped")
        return
    for s in snap["streams"]:
        p = s["params"] or {}
        pq = s["prequential"]
        print(f"  {s['stream']}: {s['n_events']} events, {s['n_fits']} fits, alpha "
              f"{p.get('alpha', float('nan')):.3f}, {s['n_alerts']} alerts, {pq['blocks']} scored blocks, "
              f"Hawkes - Poisson log-lik {pq['gain_total']:.1f} (NW t {pq['nw_t']})")
    if svc.snapshot_path:
        print(f"  snapshot -> {svc.snapshot_path}")


def _live(a):
    from .live import sources as LS
    from .live.alerts import AlertConfig
    from .live.calibrate import CalibConfig
    from .live.engine import EngineConfig
    from .live.service import LiveService

    if a.live_cmd == "daily":
        from .live.daily import run_logged
        code = run_logged(a.log, start=a.start)
        if code:
            raise SystemExit(code)
        return
    if a.live_cmd == "status":
        from .live.store import LiveStore
        st = LiveStore(a.db)
        for row in st.rows("SELECT session, mode, started_utc, ended_utc FROM sessions ORDER BY started_utc"):
            n = st.rows("SELECT COUNT(*) FROM events WHERE session = ?", (row[0],))[0][0]
            print(f"{row[0]:40s} {row[1]:9s} {row[2]} -> {row[3] or 'running/aborted'}  {n} events")
        print({t: st.count(t) for t in ("events", "params", "alerts", "scores", "gaps")})
        st.close()
        return
    ecfg = EngineConfig(tick=a.tick, block=a.block, history=max(4500.0, a.window + 900.0))
    acfg = AlertConfig(a.enter, a.exit, a.cooldown)
    ccfg = CalibConfig(window=a.window, every=a.every, warmup=a.warmup, min_events=a.min_events)
    t_unit = None
    if a.live_cmd == "run":
        sources = []
        if a.coinbase:
            sources.append(LS.CoinbaseSource([p.strip() for p in a.coinbase.split(",") if p.strip()]))
        if a.kraken:
            sources.append(LS.KrakenSource([p.strip() for p in a.kraken.split(",") if p.strip()]))
        if a.jsonl:
            sources.append(LS.JsonlTailSource(a.jsonl))
        if not sources:
            raise SystemExit("no source: give --coinbase, --kraken or --jsonl")
        mode, det = "live", False
    elif a.live_cmd == "replay":
        sources = [LS.ReplaySource.from_itch(a.day, [s.strip() for s in a.symbols.split(",")], a.venue, a.kind,
                                             a.speed)]
        mode, det, t_unit = "replay", a.speed == 0, "s_since_0930_et"
    else:
        sources = [LS.SyntheticSource(a.mu, a.alpha, a.beta, a.seed, a.T, a.speed)]
        mode, det = "synthetic", a.speed == 0
        t_unit = "s" if det else "epoch_s"
    svc = LiveService(sources, mode, store_path=a.db, snapshot_path=a.snapshot, ecfg=ecfg, acfg=acfg, ccfg=ccfg,
                      duration=a.duration, deterministic=det, t_unit=t_unit)
    _run_service(svc, a)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="hawkes-detective")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("simulate")
    s.add_argument("--mu", type=float, default=0.5)
    s.add_argument("--alpha", type=float, default=0.6)
    s.add_argument("--beta", type=float, default=2.0)
    s.add_argument("--T", type=float, default=1000.0)
    s.add_argument("--seed", type=int, default=1)
    s.add_argument("--out", default="-")
    f = sub.add_parser("fit")
    f.add_argument("events")
    f.add_argument("--T", type=float, required=True)
    f.add_argument("--family", default="exponential", choices=["exponential", "power_law", "poisson"])
    f.add_argument("--bins", type=int, default=1)
    sub.add_parser("results")
    v = sub.add_parser("serve")
    v.add_argument("--port", type=int, default=8823)
    v.add_argument("--host", default="127.0.0.1")
    lv = sub.add_parser("live", help="live event streams (docs/LIVE.md)")
    lsub = lv.add_subparsers(dest="live_cmd", required=True)
    lr = lsub.add_parser("run", help="public exchange feeds and/or a JSON-lines file")
    lr.add_argument("--coinbase", default="BTC-USD,ETH-USD", help="Coinbase products ('' for none)")
    lr.add_argument("--kraken", default="", help="Kraken symbols, e.g. BTC/USD")
    lr.add_argument("--jsonl", default=None, help="follow a JSON-lines event file")
    _live_args(lr, "data/live/live.sqlite", "data/live/snapshot_live.json")
    lp = lsub.add_parser("replay", help="replay recorded ITCH trades through the live engine")
    lp.add_argument("--day", default="20191230")
    lp.add_argument("--symbols", default="NVDA,AMD,SMH,QQQ")
    lp.add_argument("--venue", default="nasdaq", choices=["nasdaq", "bx"])
    lp.add_argument("--kind", default="trades", choices=["trades", "mid"])
    lp.add_argument("--speed", type=float, default=0.0, help="stream seconds per wall second (0 = full speed)")
    _live_args(lp, "data/live/replay.sqlite", "data/live/snapshot_replay.json")
    ls = lsub.add_parser("synthetic", help="simulated Hawkes stream with known parameters")
    ls.add_argument("--mu", type=float, default=0.5)
    ls.add_argument("--alpha", type=float, default=0.6)
    ls.add_argument("--beta", type=float, default=2.0)
    ls.add_argument("--seed", type=int, default=1)
    ls.add_argument("--T", type=float, default=3600.0, help="simulated seconds")
    ls.add_argument("--speed", type=float, default=0.0, help="simulated seconds per wall second (0 = full speed)")
    _live_args(ls, "data/live/synthetic.sqlite", "data/live/snapshot_synthetic.json")
    ld = lsub.add_parser("daily", help="end-of-day burst alerts from fresh Yahoo prices (frozen research model)")
    ld.add_argument("--start", default="2010-01-01")
    ld.add_argument("--log", default=None, help="append timestamped progress and any error to this file")
    lst = lsub.add_parser("status", help="sessions and row counts in a live store")
    lst.add_argument("--db", default="data/live/live.sqlite")
    a = ap.parse_args(argv)

    if a.cmd == "simulate":
        from .kernels import ExpKernel
        from .simulate import simulate_hawkes_branching
        t = simulate_hawkes_branching(a.mu, ExpKernel(a.alpha, a.beta), a.T, np.random.default_rng(a.seed), burn_in=100).times
        text = "t\n" + "\n".join(f"{x:.9f}" for x in t) + "\n"
        if a.out == "-":
            sys.stdout.write(text)
        else:
            Path(a.out).write_text(text, encoding="utf-8")
            print(f"{t.size} events -> {a.out}")
    elif a.cmd == "fit":
        from . import univariate as U
        from .baseline import ConstantBaseline, PiecewiseBaseline
        t = np.loadtxt(a.events, delimiter=",", skiprows=1, ndmin=1)
        base = ConstantBaseline() if a.bins == 1 else PiecewiseBaseline(np.linspace(0, a.T, a.bins + 1))
        from .export import _clean
        fit = U.fit_poisson(t, a.T, baseline=base) if a.family == "poisson" else U.fit_hawkes(t, a.T, family=a.family, baseline=base)
        print(json.dumps(_clean(fit.summary()), indent=1))      # undefined values (e.g. SEs on a bound) -> null
    elif a.cmd == "results":
        idx = ROOT / "results" / "index.json"
        for e in json.loads(idx.read_text(encoding="utf-8"))["experiments"]:
            print(f"{e['experiment_id']:24s} {e['verdict']}")
    elif a.cmd == "serve":
        import uvicorn
        from .api import create_app
        uvicorn.run(create_app(), host=a.host, port=a.port)
    elif a.cmd == "live":
        _live(a)


if __name__ == "__main__":
    main()
