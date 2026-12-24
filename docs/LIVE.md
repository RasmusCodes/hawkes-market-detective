# Live data: architecture, operations and the recorded session

The live layer runs the Hawkes engine forward in time on event streams as they arrive: it keeps the conditional
intensity up to date event by event, refits the model on a trailing window, scores every five-minute block out of
sample against a Poisson model, and raises intensity alerts. The mathematics is in
[tutorial chapter 10](tutorial/10_live.md); this page covers the architecture, the data-integrity rules, how to run
it, and what one recorded session showed.

Every event, stored row and snapshot carries one of three labels, and the terminal shows it:

| Label | Source | Meaning |
|---|---|---|
| `live` | Coinbase and Kraken public trade feeds, or a JSON-lines file written by another program | recorded from a feed while it happened (not a backtest) |
| `replay` | Nasdaq ITCH sample days | historical events replayed through the live engine |
| `synthetic` | exact simulation with known parameters | not market data |

## Architecture

```text
sources                 fill merger          per-stream engine                     outputs
-------                 -----------          -----------------                     -------
Coinbase WebSocket  --\                      * O(K) online intensity  ---------->  SQLite store (WAL):
Kraken WebSocket    ----> fills -> trades -> * alert rule (hysteresis)              sessions, events, parameters,
JSON-lines file     --/   gap and duplicate  * prequential score vs Poisson         alerts, scores, gaps
ITCH replay         --/   checks             * 5-s intensity trace    ---------->  JSON snapshot (aggregates only)
simulation          --/                                                 ---------->  HTTP API + server-sent events
                                             rolling calibrator (worker thread):
                                             refit on the trailing hour every 15 min,
                                             adopted at the next 5-min block boundary
```

| Module (`src/hawkes_detective/live/`) | Role |
|---|---|
| `events.py` | `LiveEvent` (stream, exchange time, sequence number, label, receive time) and the fill-merging rule |
| `online.py` | O(K)-per-event intensity, compensator and log-likelihood; exact Dassios-Zhao sampler |
| `alerts.py` | alert rule with hysteresis and cooldown |
| `calibrate.py` | rolling maximum-likelihood refits on a trailing window (`ParamSet` records) |
| `engine.py` | per-stream state machine: clock ticks, scoring blocks, alerts, traces, parameter adoption |
| `store.py` | SQLite store in WAL mode with idempotent writes |
| `sources.py` | Coinbase and Kraken feeds, JSON-lines file, ITCH replay, simulation |
| `service.py` | asyncio orchestrator: clocks, refit threads, snapshot writer, publish/subscribe for the API |
| `daily.py` | end-of-day burst alerts from fresh daily prices with the model frozen by the research |
| `scripts/live_report.py` | turns a finished live session into the experiment record `HMD-L1-LIVE-CRYPTO` |

## Sources

| Source | Feed | Merge rule | Notes |
|---|---|---|---|
| `CoinbaseSource` | `wss://ws-feed.exchange.coinbase.com`, `matches` and `heartbeat` channels, no API key | fills of one taker order become one trade | a match reports the maker's side; the trade gets the taker's |
| `KrakenSource` | `wss://ws.kraken.com/v2`, `trade` channel, no API key | consecutive fills with the same timestamp and taker side (the ITCH rule) | the subscription snapshot is used only as the reference trade id |
| `JsonlTailSource` | a JSON-lines file another program appends to | none (one line = one event) | the integration point for feeds this project does not implement, such as a broker gateway: `{"stream": "ibkr:NVDA", "t": 1765000000.123, "seq": 17}` per line |
| `ReplaySource` | `data/processed/itch_days/*.parquet` (local build of the ITCH sample days) | executions already merged by timestamp and aggressor side (`scripts/build_data.py itch-days`) | clock: seconds since 09:30 ET; full speed or paced |
| `SyntheticSource` | exact simulation of an exponential Hawkes process | none | known parameters, full speed or real time |

## Clocks

Exchange timestamps are the event times; they drive every computation. The engine also needs clock ticks between
events (for the alert rule and the block boundaries), and there are two ways to produce them:

* **Deterministic** (replays and simulations at full speed): event time alone advances the engines, and refits run
  inline. A run is exactly reproducible (`test_service_synthetic_run_is_prequential_and_reproducible` runs one twice
  and compares every block score).
* **Wall clock** (live feeds and real-time replays): a one-second timer advances every engine to
  `now - median arrival delay - 2 s`, so ticks continue while a market is quiet. The arrival delay (local receive
  time minus exchange time, median over the last 500 events) absorbs network latency and the offset between the two
  clocks. Refits run in a worker thread and never block the feed.

## Data integrity

| Problem | Rule |
|---|---|
| One aggressive order filling several resting orders arrives as several fills with the same timestamp; counted separately they would look like self-excitation at lag zero | fills are merged into trades (rules above); a merged trade is released when a fill with a different key arrives, on a heartbeat, or once no fill has joined it for about a quarter of a second |
| Lost messages | trade ids are consecutive per product; a jump is stored as a `skipped_trade_ids` gap with the missing range |
| Duplicates (resent ids) | dropped, counted |
| The trade sent on subscription happened before the session | used only as the reference id for the gap check |
| Dropped connection | reconnect with exponential backoff (1 s doubling to 60 s); a `disconnect` gap for each of the source's streams |
| A gap in a stream | the open scoring block is flagged and left out of the summary; the fit window restarts after the gap, so no fit spans one |
| An event delivered after the engine's clock has passed its timestamp | folded into the state exactly (its excitation and compensator), counted per block as late, and not scored (tutorial 10.1) |
| The venue rejects the request (unknown product, rejected subscription) | the session stops with an error; reconnecting would not help |
| Re-feeding stored rows | the store's primary keys make every write idempotent (`test_store_is_idempotent`) |

## Estimation, scoring and alerts

| Setting | Default | CLI flag |
|---|---|---|
| alert evaluation grid | 1 s | `--tick` |
| scoring block | 300 s | `--block` |
| refit window / interval / first fit after | 3600 s / 900 s / 600 s | `--window`, `--every`, `--warmup` |
| history carried into a fit window | 600 s | (fixed) |
| minimum events for a fit | 200 | `--min-events` |
| alert opens / closes / cooldown | ratio 3 / 1.5 / 60 s | `--enter`, `--exit`, `--cooldown` |
| intensity trace | every 5 s, last hour kept; expected trades in the next 60 s | (fixed) |

* **Model:** exponential kernel, constant baseline, profile maximum likelihood (`univariate.fit_hawkes`) on the
  window; Poisson rate = events / window length.
* **No look-ahead:** a refit's parameters are adopted at the first block boundary after the fit has finished, so
  every block is scored with parameters estimated before it began. The service test checks
  `fit window end <= adoption time <= block start` for every scored block.
* **Score:** per block, Hawkes log-likelihood minus Poisson log-likelihood on the same events; summed, and tested
  with a Newey-West t over blocks.
* **Alert ratio:** intensity divided by the window's mean event rate.

## Storage

`data/live/*.sqlite` (git-ignored, never published), WAL journal:

| Table | Key | Content |
|---|---|---|
| `sessions` | session id | mode, sources, configuration, start and end (UTC), model version |
| `events` | (stream, seq) | exchange time, price, size, taker side, fills merged, label, receive time, session |
| `params` | (session, stream, version) | every fitted parameter set (JSON) |
| `alerts` | (session, stream, start) | end, peak ratio, events inside, parameter version, truncated flag |
| `scores` | (session, stream, block start) | block end, parameter version, events, Hawkes and Poisson log-likelihoods, gap flag |
| `gaps` | | stream, time, kind (`skipped_trade_ids`, `disconnect`, `parse_error`, `fit_failed`, ...), detail |

## Snapshot and publication

The service writes a JSON snapshot (schema `hmd-live-1.0`, [SCHEMAS.md](SCHEMAS.md#live-snapshot-hmd-live-10))
atomically every 10 seconds and at the end. It holds aggregates only: per-stream counts, the current and past
parameter sets, alert episodes, block scores, the prequential summary and the intensity trace. Prices, sizes and
trade ids stay in the local store. `scripts/live_report.py` copies a finished session's snapshot to
`results/live/session_snapshot.json`, and `scripts/export_web.py` publishes it to the terminal as
`web/data/live.json` together with the session record and the daily alerts; both assert that no price or size field
is present. The published page therefore shows a recorded session, not a running feed.

## Running it

```bash
pip install -e ".[live,api]"
hawkes-detective live synthetic --mu 0.5 --alpha 0.6 --beta 2 --T 3600     # known parameters, full speed
hawkes-detective live replay --day 20191230 --symbols NVDA,AMD,SMH,QQQ      # needs the local ITCH extraction
hawkes-detective live run --coinbase BTC-USD,ETH-USD --kraken BTC/USD --duration 7200 --serve
hawkes-detective live status                                                # sessions and row counts in the store
python scripts/live_report.py                                               # latest finished session -> HMD-L1-LIVE-CRYPTO
hawkes-detective live daily                                                 # end-of-day burst alerts
```

With `--serve`, the API and the terminal run on `http://127.0.0.1:8823/`. The terminal's Live tab then connects to
the running session (it probes `/api/live/status` on localhost, subscribes to `/api/live/stream` and reloads the
snapshot every 15 seconds); elsewhere it shows the published session.

| Endpoint | Result |
|---|---|
| `GET /api/live/status` | session status: per-stream rate in the last minute, current intensity and ratio, alert state, parameters, prequential summary (or a summary of the saved snapshot when no session runs in the process) |
| `GET /api/live/snapshot` | the full snapshot |
| `GET /api/live/stream` | server-sent events, one status message per second (503 when no session runs in the process) |
| `GET /api/live/daily` | `results/live/daily_alerts.json` |

## The recorded session (`HMD-L1-LIVE-CRYPTO`)

Label `live`; exploratory, not pre-registered. Session `live-20261215T192753Z-d7e603`, 2026-12-15 19:27:54 to
21:27:54 UTC, default settings, no trade-id gaps and no disconnects.

| Stream | Trades (fills) | Rate /s | Fits | Branching ratio, median (range) | Mean lag, median | Blocks Hawkes better | Gain (nats) | NW t | Alerts | Alert duration, median (max) | Activity after onsets (p) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Coinbase BTC-USD | 63,210 (130,275) | 8.76 | 8 | 0.386 (0.331-0.395) | 5.3 ms | 21 / 21 | 37,375 | 13.5 | 84 | 1 s (3 s) | 1.003 (0.60) |
| Coinbase ETH-USD | 13,053 (17,933) | 1.81 | 8 | 0.208 (0.157-0.305) | 5.5 ms | 21 / 21 | 3,873 | 4.6 | 48 | 1 s (2 s) | 1.034 (0.075) |
| Kraken BTC/USD | 6,653 (14,483) | 0.92 | 8 | 0.171 (0.127-0.189) | 4.1 ms | 21 / 21 | 2,559 | 11.1 | 36 | 1 s (2 s) | 1.015 (0.38) |

*Activity after onsets:* trades in the 5 minutes after each alert onset per second, divided by the session's mean
rate (79, 46 and 32 onsets; onsets in the last 5 minutes are left out). The reference distribution shifts all onsets
of a stream together by a random amount, circularly within the session (2,000 shifts, seed 20261215), and
p = (1 + number of shifts at least as large) / 2,001.

**What it shows.** Clustering is strong and holds out of sample in every block of every stream. Alerts carry no
information about the next five minutes: the fitted kernels forget within milliseconds, so an alert is over within
one tick of the one-second grid (tutorial 10.5), and the activity after alert onsets is indistinguishable from
activity after shifted onsets. This matches the ITCH alert studies, where the 5-minute rule fell short of its
pre-registered bar.

**Caveats.**

* One two-hour session on three streams on one afternoon; nothing here is a trading result.
* The single exponential kernel fails the time-rescaling KS test in sample (median p-values per stream from 1e-28 to
  3e-6). It still wins out of sample by a wide margin; a richer kernel would fit better.
* Arrival delay: median 0.43 s on Coinbase and 0.48 s on Kraken. Coinbase delivered the matches of the ~19 seconds
  before the subscription took effect with a delay at connect (their exchange timestamps are used, and trade ids are
  contiguous from the first trade received). Later it delivered the trades stamped 19:45:35 to 19:45:55 UTC
  together, up to 20 seconds late: 94 BTC-USD and 17 ETH-USD trades in the 19:45-19:50 block reached the engine after
  its clock had passed them and were left out of that block's score (both models lose those events' log-intensity
  terms). The block is still counted; it was better for the Hawkes model on both streams.

## The daily job

`hawkes-detective live daily` produces next-day burst probabilities for the 12 semiconductor stocks of the daily
studies, with every number frozen by the research on 2000-2012 (`results/live/daily_alert_model.json`, from
`HMD-X3-ALERTS-DAILY`): the burst threshold (the training 97.5% quantile of |return|), the discrete-time Hawkes
filter, the alert threshold (training 90th percentile of the probability) and the comparator (EWMA volatility with
Student-t tails at the same training alert rate). It downloads adjusted closes from Yahoo's public chart API, drops
today's bar until 16:30 New York time so an unfinished session never enters, and writes:

* `results/live/daily_alerts.json` (schema `hmd-daily-alerts-1.0`): the latest probabilities and alerts;
* `results/live/daily_track.csv`: one row per stock and as-of date, each written once. The first forecast recorded
  for a stock and date is kept, so its `run_utc` shows it was made before the session it forecasts; the outcome is
  filled in once the next session's return exists and is then kept too. Re-running on the same day changes nothing,
  and the alerts file then shows the forecasts already recorded, with their `run_utc`.

The first run (as of 2026-12-15) raised 5 Hawkes alerts (AMD, AVGO, MU, INTC, AMAT), and the comparator raised
alerts on the same five stocks; outcomes are filled into `results/live/daily_track.csv` as the sessions pass. In the
research, this rule's precision was barely different from the comparator's; the track record is there to keep
checking that, not because an edge was shown.

**Price cache.** Downloads are cached under `data/live/yahoo/<New York date>-before-close/` or `-close/` (git-ignored,
about 5.5 MB per run). The folder name changes at the 16:30 cut-off, so a run after the close never reuses prices
fetched before it, not even those of a run that a sleeping machine delayed into the previous evening. After each run
only the five newest folders are kept.

**Faulty downloads.** Every stock must have a price on each of the last 10 sessions of a download. A session that
the download returns without prices, or leaves out while the stock's newest earlier download has it, is filled from
the newest earlier download in the cache that agrees with this one (to a relative 1e-6) on the five sessions before
the gap. A dividend between two downloads rescales every earlier adjusted close, so a download that disagrees is never
used, and a download made before the close never supplies the bar for its own date. A stock with a gap that no
download fills is left out of that run, and so is a stock whose prices end before its last recorded as-of date; if no
stock is left, the run fails (exit code 1) and writes nothing. The log names every price taken from an earlier
download and every stock left out.

**2026-12-23: a download without the 12-22 prices.** The scheduled run of 2026-12-23 (22:00 UTC) received a bar for
2026-12-22 with every field empty, for all 12 stocks. The returns of 12-22 and 12-23 became gaps, the forecast fell
back to as of 2026-12-21, and the job as it then was replaced the 12 rows already recorded for that date: their
outcomes were emptied, their `run_utc` became 2026-12-23T22:00:20, after the session they forecast, and AVGO's EWMA-t
probability moved from 0.1098605 to 0.1102679 because its dividend (ex-date 2026-12-21) had since been worked into the
adjusted closes. On 2026-12-24 the job was changed as described above and the 12 rows were restored:

* probabilities and alerts recomputed from the download that the 2026-12-21 run used, which was still in the cache,
  with the forecast code unchanged since 2026-12-17; the alert counts match that run's log line (6 Hawkes, 5 EWMA-t);
* `run_utc` 2026-12-21T22:00:15, reconstructed from that run's log and the time its first price file was written
  (in the other runs that file follows `run_utc` by 1.3 to 1.7 s), so it is accurate to about a second;
* outcomes left for the next run, which ran at 07:47 UTC on 2026-12-24, before that day's open, filled them and
  recorded the forecasts as of 2026-12-23 (Yahoo's new download had the 12-22 prices again).

Replaying the faulty download through the changed job fills 2026-12-22 for all 12 stocks from the 12-22 download
and gives the as-of 2026-12-23 forecasts to within 1.5e-5 of those recorded. Copies of the three downloads and of the
track before the repair are kept locally in `data/live/incident-2026-12-23/` (git-ignored, like all price data).
Rows written before the change follow the old rule, under which a re-run replaced the rows of its as-of date: the run
of Sunday 2026-12-20 rewrote Friday's rows (as of 2026-12-18), so their `run_utc` is Sunday's, still before the next
session; their probabilities equal Friday's run to within 1.2e-9, with the same alerts.

**Unattended runs.** `--log FILE` appends timestamped progress to a file and records any failure with its traceback
(exit code 1), so a run started without a console still leaves a record. To run it every weekday after the close with
Windows Task Scheduler (local time: choose a start after 16:30 New York time; `pythonw` opens no window, and a run
missed while the machine sleeps starts when it wakes, which the cut-off keeps correct). Task Scheduler reads a weekly
trigger's days in local time, so the weekday example below suits a machine on New York time only. In Helsinki, Monday
to Friday at 00:00 is Sunday to Thursday in New York, so Friday's close would wait until Sunday evening; moving the
days to Tuesday to Saturday would skip Monday's close as soon as the machine is back on New York time.

```powershell
$repo = "<repo>"
Register-ScheduledTask -TaskName "hawkes-detective daily" `
  -Action (New-ScheduledTaskAction -Execute "$repo\.venv\Scripts\pythonw.exe" -Argument "-m hawkes_detective.cli live daily --log logs\live_daily.log" -WorkingDirectory $repo) `
  -Trigger (New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday,Tuesday,Wednesday,Thursday,Friday -At "17:00") `
  -Settings (New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 30) -MultipleInstances IgnoreNew)
```

On a machine in any other time zone, or one that travels, use a daily trigger at 22:00 UTC instead (17:00 in New
York in winter, 18:00 in summer). A start time given in UTC stays fixed in UTC, so the job runs after every New York
close wherever the machine is; a weekend run only repeats Friday's date, which adds nothing to the track record:

```powershell
  -Trigger (New-ScheduledTaskTrigger -Daily -At ([DateTime]"2027-01-04T22:00:00Z")) `
```

or with cron: `CRON_TZ=America/New_York` and
`45 16 * * 1-5 cd <repo> && .venv/bin/hawkes-detective live daily --log logs/live_daily.log`.

The job updates `results/live/` in the working tree and does not commit, push or publish anything; the terminal's
Live tab shows these files as of the last `scripts/export_web.py` run.

## Tests

`tests/test_live.py` (offline: fixture messages, temporary SQLite files, deterministic replays and simulations):

| Test | What it checks |
|---|---|
| `test_online_state_equals_batch_intensity_compensator_and_loglik` | online intensity (at events and between them), compensator and log-likelihood equal the batch code, ties included, for one and two exponentials |
| `test_online_with_history_matches_batch_window_loglik` | a state started with history equals the batch window likelihood |
| `test_late_event_is_folded_in_exactly` | a late event leaves later intensities and the compensator exact |
| `test_exact_simulator_passes_time_rescaling_under_the_true_model`, `test_next_event_time_without_excitation_is_exponential` | exact sampler: event counts, KS test of rescaled gaps, parameter recovery |
| `test_alert_machine_hysteresis_cooldown_and_counts` | open, close, cooldown, peak and event counts |
| `test_engine_blocks_equal_batch_block_loglik`, `test_engine_config_validation` | engine block scores equal batch block likelihoods; invalid settings refused |
| `test_fit_window_recovers_parameters_and_refuses_thin_windows` | rolling fit recovers known parameters; thin windows refused |
| `test_service_synthetic_run_is_prequential_and_reproducible` | no look-ahead for every block; identical scores on a second run; store contents |
| `test_replay_source_runs_through_the_engine_to_the_end` | replay to the end; on Poisson data no fit looks significant and Hawkes does not beat Poisson |
| `test_store_is_idempotent` | idempotent writes, WAL mode, label validation |
| `test_coinbase_parser_merges_fills_detects_gaps_and_duplicates`, `test_kraken_parser_snapshot_merge_and_gap` | fill merging, taker side, gap ranges, duplicates, venue errors |
| `test_jsonl_tail_source_follows_appended_lines`, `test_iso_parse_keeps_fractions` | file tailing with a partial line and a bad line; timestamp parsing |
| `test_daily_forecast_uses_the_frozen_filter_exactly`, `test_daily_job_ignores_an_unfinished_session` | the daily filter equals its closed form; track record idempotent; unfinished session dropped |
| `test_daily_price_cache_never_reused_across_the_close`, `test_daily_logged_run_records_progress_and_failures` | cache folders change at the 16:30 cut-off and old ones are pruned; `--log` records progress, failures and the exit code |
| `test_daily_gap_is_filled_from_an_earlier_download_that_agrees`, `test_daily_stock_with_an_unfillable_gap_is_left_out` | the 2026-12-23 case on made-up prices: an empty or missing session is filled from an earlier download that agrees, and the forecast keeps its date; with no such download, one that disagrees, or only a before-close bar, the stock is left out |
| `test_daily_first_forecast_and_outcome_are_kept`, `test_daily_stale_prices_never_replace_a_newer_record` | the first forecast and outcome of a row survive later downloads that differ, and the alerts file shows them; prices that end early leave a stock out, and with no stock left nothing is written |
| `test_cli_synthetic_session`, `test_api_live_endpoints_from_saved_snapshot` | command line and HTTP endpoints; no price in the trace |

## Limitations

* One recorded session, exploratory. A longer record would need the service to run unattended (for example as a
  scheduled task with `--duration`), which is not set up.
* Only public crypto feeds are implemented. Equity trade feeds need credentials; the JSON-lines source is the
  integration point for one.
* Exponential kernel with a constant baseline per window; intraday seasonality enters only through the refits.
* The wall-clock engine trails real time by the median delay plus 2 s; late events are not scored and cannot raise
  an alert after the fact.
* Alerts are research signals: nothing places orders.
