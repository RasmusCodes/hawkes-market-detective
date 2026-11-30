# Hawkes Market Detective

Point-process statistics for financial events, built from scratch: Poisson and Hawkes processes, maximum
likelihood, simulation, goodness-of-fit diagnostics, contagion networks, and tests of whether event clustering
forecasts anything out of sample.

**Status: under construction.** The research questions, datasets, splits and decision rules were fixed in
[docs/PREREGISTRATION.md](docs/PREREGISTRATION.md) before any model was fitted to real data; this commit timestamps
that document. The engine (`src/hawkes_detective`) and its tests are in place; results, the tutorial and the
research terminal follow.

```bash
python -m venv .venv
.venv/bin/pip install -e ".[research,dev]"      # Windows: .venv\Scripts\pip install -e ".[research,dev]"
pytest
```
