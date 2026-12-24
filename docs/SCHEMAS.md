# Output schemas

All outputs are plain JSON and CSV, readable without this package.

## `results/experiments/<ID>/result.json` (schema `hmd-result-1.0`, `schemas/experiment.schema.json`)

| Field | Meaning |
|---|---|
| `experiment_id` | `HMD-<question>-<dataset>`, e.g. `HMD-Q1-ITCH-TRADES` |
| `question` | Q1-Q5 pre-registered questions, X1-X4 pre-specified analyses, M1-M7 addendum-1 questions, S1-S3 synthetic validation, L1 the live session |
| `result_kind` | `synthetic`, `historical` (in-sample description), `out_of_sample`, `backtest` (trading rule with costs), `live` (recorded from a live feed during a session) |
| `oos` | whether the headline metrics are out of sample |
| `costs` | trading costs applied, or "not applicable" |
| `period` | sample period of the headline numbers |
| `created_utc`, `package_version`, `model_version`, `git_commit` | when and with which code the record was produced |
| `data` | provenance of every dataset: name, file, SHA-256, rows, source, licence class, build time |
| `parameters` | the protocol: windows, models, thresholds |
| `metrics` | flat headline numbers (also mirrored in the index) |
| `verdict` | one-sentence result, generated from the metrics |
| `notes` | optional: caveats and data-quality remarks |
| `tables` | CSV files next to the record (per symbol, per window, per day, matrices, test lists) |

Licence classes in `data[].licence`:

| Class | Meaning |
|---|---|
| `open` | public data that may be redistributed (SEC EDGAR) |
| `exchange_sample` | free exchange sample file (Nasdaq ITCH); redistribution not permitted, derived statistics only |
| `exchange_feed` | public exchange feed read without a key (Coinbase, Kraken); raw trades stay local, derived statistics only |
| `vendor` | licensed or terms-restricted vendor data (CRSP via WRDS, Yahoo Finance); derived statistics only |
| `synthetic` | simulated by this repository, reproducible from the seed |

For the live record the `data` entry's SHA-256 is computed over the session's event rows in (stream, seq) order,
not over the store file, so it changes only if the session's data change.

## `results/index.json`

One entry per experiment: id, title, question, kind, oos flag, verdict, metrics, path. Rewritten only when an entry
changes.

## `results/terminal_experiments.json`

The same experiments in the format of the quant terminal SDK, so the terminal reads the out-of-sample and cost
status as stated rather than inferring it. `quant-terminal.yaml` at the repository root is the terminal's project manifest; it
sets `experiments: "sdk_only"`, so the terminal uses these entries instead of guessing experiments from the prose of
the documents. `project.json` is the richer machine-readable description (entry points, outputs, datasets with
licence classes, research questions).

| Field | Meaning |
|---|---|
| `name` | `<experiment id>: <title>` |
| `metrics` | the record's numeric metrics plus headline aliases in the terminal's vocabulary (below) |
| `oos` | as in the record |
| `costs` | `stated` when the record applies trading costs, otherwise `not applicable`; the record's text is in `costs_detail` |
| `result_kind` | `statistical_study` (record kinds `historical`, `out_of_sample`), `historical_backtest` (`backtest`), `live`, `synthetic_demo` (`synthetic`) |
| `period`, `hypothesis`, `verdict`, `dataset`, `logged` | sample period, question id, verdict, dataset part of the id, record creation time |

Headline aliases (`t_stat`, `p_value`, `auc`, `hit_rate` in percent) are added only where an experiment has one
headline test (`export.TERMINAL_HEADLINE`). For experiments judged series by series the alias is the weakest series: the
largest Holm-adjusted p-value and the smallest t-statistic (on the six new days for the addendum records).
Experiments judged by counts or shares carry no alias.

## Live snapshot (`hmd-live-1.0`)

Written by the live service (`data/live/snapshot_*.json`, atomically every 10 seconds and at the end of a session);
`scripts/live_report.py` copies a finished session's snapshot to `results/live/session_snapshot.json`. Aggregates
only: no prices, sizes or trade ids. Non-finite numbers are written as `null`.

| Field | Meaning |
|---|---|
| `schema`, `generated_utc`, `session`, `mode`, `label_note` | `hmd-live-1.0`; session id; `live`, `replay` or `synthetic`, with a sentence saying what that means |
| `t_unit` | `epoch_s` (live feeds), `s_since_0930_et` (ITCH replays) or `s` (full-speed simulations) |
| `package_version`, `model_version`, `started_utc`, `ended_utc`, `running` | code versions and session times |
| `config` | tick, block, trace step, horizon, alert thresholds and cooldown, fit window, interval, warm-up, minimum events, history, clock mode, lag, duration |
| `sources[]` | name, label, description, streams, counters (messages, events, connects, disconnects, parse errors, duplicates, gaps) |
| `n_events`, `data_quality` | total events; the last 50 gap records and their count |
| `streams[]` | one object per stream (below) |

Per stream:

| Field | Meaning |
|---|---|
| `stream`, `label`, `t_unit` | e.g. `coinbase:BTC-USD`, `live` |
| `n_events`, `n_late`, `n_gaps`, `first_event`, `last_event`, `clock` | counts and times in the stream's time unit (`first_event_utc`, `last_event_utc` added for epoch time) |
| `rate_last_minute` | events per second over the last minute of the trace |
| `params` | current parameter set: `version`, `fitted_utc`, window `t0`, `t1`, `window_s`, `n_events`, `mu`, `alpha` (= `branching_ratio`), `beta`, `mean_lag_s`, `se_alpha`, `mean_rate`, `loglik`, `loglik_poisson`, `lr_vs_poisson`, in-sample KS p-values `ks_p_hawkes` and `ks_p_poisson`, `converged`, `at_shape_bound`, fit time `seconds`, `model_version` |
| `params_history[]` | the last 50 parameter sets, each with `adopted_at` (always at or after `t1`) |
| `n_fits`, `fit_errors[]` | refits so far; the last 20 failures or skipped fits |
| `alert_active`, `alert`, `alerts[]`, `n_alerts` | open episode and the last 100 closed ones: `start`, `end`, `duration`, `peak_ratio`, `peak_time`, `n_events`, `params_version`, `truncated` |
| `alert_rule` | `enter`, `exit`, `cooldown_s`, `tick_s` |
| `prequential` | `blocks`, `blocks_with_gaps`, `gain_total`, `gain_per_block`, `share_blocks_positive`, `nw_t`, `p_one_sided` (blocks with gaps excluded) |
| `scores[]` | the last 288 blocks: `block_start`, `block_end`, `params_version`, `n_events`, `n_late`, `ll_hawkes`, `ll_poisson`, `gap` |
| `trace` | `step_s`, `horizon_s` and parallel arrays `t`, `intensity`, `ratio` (intensity / window mean rate), `count` (events in the step), `expected_next` (expected events in the next `horizon_s` seconds) |

`web/data/live.json` wraps the published session for the terminal: `{"session": <snapshot>, "l1": {verdict, notes,
period, by_stream}, "daily": <daily_alerts.json>, "daily_track": [rows]}` plus the usual `generated_utc`,
`model_version` and `source_experiments`.

## Daily alerts

`results/live/daily_alerts.json` (schema `hmd-daily-alerts-1.0`, label `live`):

| Field | Meaning |
|---|---|
| `generated_utc`, `model_version`, `model`, `source_experiment`, `data_source` | run time, code version, frozen model file, the experiment it comes from, price source and fetch time |
| `as_of` | last completed session in the data |
| `n_alerts_hawkes`, `n_alerts_ewma_t` | alerts for the next session |
| `stocks[]` | `stock`, `as_of`, `p_hawkes`, `alert_hawkes`, `threshold_hawkes`, `p_ewma_t`, `alert_ewma_t`, `threshold_ewma_t`, `run_utc` (when that forecast was recorded; a re-run for the same as-of date shows the first one) |
| `track_record` | `rows`, `rows_with_outcome`, `first_as_of`, alerts scored and hits for each rule, `bursts` |

`results/live/daily_track.csv`: one row per stock and as-of date with `as_of`, `next_session`, `stock`, `p_hawkes`,
`alert_hawkes`, `p_ewma_t`, `alert_ewma_t`, `burst_next` (1 if the next session's |return| exceeded the frozen
threshold), `abs_return_next_over_q`, `run_utc`. Outcome columns stay empty until the next session's return exists.
Each row is written once: the first forecast for a stock and as-of date is kept, and so is the first outcome recorded.

`results/live/daily_alert_model.json` (schema `hmd-daily-alert-model-1.0`): the frozen numbers per stock (burst
threshold `q_abs_return`, `mu`, `alpha`, `beta`, Student-t degrees of freedom, both alert thresholds), the training
window, the definitions in words, the datasets used and a self-check against the research code.

## `web/data/*.json`

Derived data for the research terminal, each with `generated_utc`, `model_version` and `source_experiments`.
`itch_days.json` holds the seven-day tables of the addendum records; `live.json` is described above.
