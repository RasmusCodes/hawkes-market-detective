"""Live event streams: the Hawkes engine run forward in time on data as it arrives (docs/LIVE.md, tutorial chapter 10).

    sources --> merge fills into trades --> per-stream engine ---------------------> SQLite store (WAL)
    (exchange WebSocket,                    * O(1) online intensity                   events, parameters, alerts,
     replay, simulation,                    * alert rule with hysteresis              scores, data gaps, sessions
     JSON-lines file)                       * prequential scoring vs Poisson    --> JSON snapshot (aggregates only)
                                            * traces for the terminal           --> HTTP API + server-sent events
                         rolling calibrator: refit on a trailing window, new parameters adopted at the next block

Modules
-------
events     LiveEvent and the fill-merging rule
online     O(1)-per-event intensity, compensator and log-likelihood; exact simulation (Dassios-Zhao)
alerts     alert rule with hysteresis and cooldown
calibrate  rolling maximum-likelihood refits on a trailing window
engine     per-stream state machine (ticks, scoring blocks, alerts, traces, parameter adoption)
store      SQLite store with idempotent writes
sources    Coinbase and Kraken public trade feeds, replay, simulation, JSON-lines file
service    asyncio orchestrator, snapshot writer, publish/subscribe for the API
daily      end-of-day burst alerts from fresh daily prices with parameters frozen by the research
"""
