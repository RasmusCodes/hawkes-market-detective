# Output schemas

All outputs are plain JSON and CSV, readable without this package.

## `results/experiments/<ID>/result.json` (schema `hmd-result-1.0`, `schemas/experiment.schema.json`)

| Field | Meaning |
|---|---|
| `experiment_id` | `HMD-<question>-<dataset>`, e.g. `HMD-Q1-ITCH-TRADES` |
| `question` | Q1-Q5 pre-registered questions, X1-X4 pre-specified analyses, S1-S3 synthetic validation |
| `result_kind` | `synthetic`, `historical` (in-sample description), `out_of_sample`, `backtest` (trading rule with costs) |
| `oos` | whether the headline metrics are out of sample |
| `costs` | trading costs applied, or "not applicable" |
| `period` | sample period of the headline numbers |
| `created_utc`, `package_version`, `model_version`, `git_commit` | when and with which code the record was produced |
| `data` | provenance of every dataset: name, file, SHA-256, rows, source, licence class, build time |
| `parameters` | the protocol: windows, models, thresholds |
| `metrics` | flat headline numbers (also mirrored in the index) |
| `verdict` | one-sentence result, generated from the metrics |
| `tables` | CSV files next to the record (per symbol, per window, matrices, test lists) |

## `results/index.json`

One entry per experiment: id, title, question, kind, oos flag, verdict, metrics, path.

## `results/rts_experiments.json`

The same experiments in the format of the RTS quant terminal SDK (`name`, `metrics`, `oos`, `costs`,
`result_kind`, `period`, `hypothesis`, `verdict`, `dataset`, `logged`), so the terminal reads the out-of-sample and
cost status as stated rather than inferring it. `rts.yaml` at the repository root is the terminal's project manifest;
`project.json` is the richer machine-readable description (entry points, outputs, datasets with licence classes,
research questions).

## `web/data/*.json`

Derived data for the research terminal, each with `generated_utc`, `model_version` and `source_experiments`.
