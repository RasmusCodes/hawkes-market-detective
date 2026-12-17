# Data

No raw market data is committed. `data/` is git-ignored; the repository holds code, derived results
(`results/`) and the web terminal's derived data (`web/data/`). Every experiment record lists the SHA-256, row count,
source and licence class of each processed dataset it used (`data/manifest.json`, built by `scripts/build_data.py`).

| Dataset | Source | Licence class | How to get it |
|---|---|---|---|
| `itch_nasdaq_trades`, `itch_nasdaq_mid` | Nasdaq TotalView-ITCH 5.0 sample `12302019.NASDAQ_ITCH50.gz` (3.5 GB) | exchange sample: free download, no redistribution; derived statistics only | https://emi.nasdaq.com/ITCH/, decompress, then `python scripts/extract_itch.py --file <file> --out data/processed/itch/20191230-nasdaq` (about 6 minutes for 268.7 million messages) |
| `itch_bx_trades`, `itch_bx_mid` | Nasdaq BX ITCH sample `20191230.BX_ITCH_50.gz` (391 MB) | exchange sample | same page; `--out data/processed/itch/20191230-bx` |
| `itch_<day>_<venue>_trades`, `itch_<day>_<venue>_mid` (addendum 1) | Nasdaq and BX ITCH samples for 2019-01-30, 2019-03-27, 2019-07-30, 2019-08-30, 2019-10-30, 2020-01-30 (12 files, 32 GB compressed; list in [the addendum](PREREGISTRATION_ADDENDUM_1.md)); 2019-12-30 rebuilt from its extraction | exchange sample | `python scripts/download_itch.py` (resumable, sizes checked against the server), `python scripts/extract_itch_days.py` (reads the .gz streams, 4 in parallel), `python scripts/build_data.py itch-days` -> `data/processed/itch_days/` |
| `crypto_session_<session id>` | Coinbase Exchange public WebSocket (`matches`) and Kraken WebSocket v2 (`trade`), no API key | exchange feed: raw trades stay local; aggregates only | `hawkes-detective live run ...` records into `data/live/live.sqlite` ([LIVE.md](LIVE.md)); the experiment record hashes the session's event rows |
| daily job prices | Yahoo Finance chart API, adjusted closes, fetched at each run | vendor: terms-restricted; probabilities and outcomes only | `hawkes-detective live daily` (cached under `data/live/yahoo/<New York date>-before-close` or `-close/`, five newest kept) |
| `crsp_daily_returns` | CRSP daily stock file (WRDS) | vendor: licensed; derived statistics only | a CRSP panel built by the statarb project (`HMD_CRSP_DIR`); any CRSP pull of daily total returns with delisting returns for the listed PERMNOs works |
| `yahoo_daily_returns` | Yahoo Finance chart API, adjusted closes | vendor: terms-restricted; derived statistics only | `python scripts/build_data.py yahoo` (cached under `data/raw/yahoo`) |
| `edgar_earnings_releases`, `edgar_8k_filings` | SEC EDGAR (8-K Item 2.02 and all 8-Ks of ~50 semiconductor issuers) | open | built by the earnings-engine project (`HMD_FUNDALPHA_DB`); its README rebuilds it from EDGAR |
| `edgar_bankruptcy_8k` | SEC EDGAR full-text search, every 8-K reporting Item 1.03 since 2004-08-23 | open | `python scripts/build_data.py edgar` (needs `SEC_USER_AGENT`, a contact string SEC asks automated clients to send; read at run time, never stored) |

## Processing rules

* **ITCH trades:** executions (E, printable C, P) between 09:30:00 and 16:00:00 ET; executions with the same
  nanosecond timestamp and aggressor side are merged into one trade. The extractor rebuilds Nasdaq's book for the 23
  symbols and checks every message length; the main-market day had 0 length mismatches and 0 unknown order references.
* **ITCH integrity (addendum days):** the server's `.md5sum` files answer HTTP 404, so each file is checked by its
  byte count (equal to the server's) and by the gzip CRC-32 and length trailer, verified when the extractor reads the
  stream to its end. A day with unknown order references, wrong message lengths or a cut final message is refused by
  `build_data.py itch-days`. All 12 files passed: 282-423 million messages per Nasdaq day, 29-89 million per BX day,
  0 length mismatches and 0 unknown references. The extractor gives identical arrays from the raw and the compressed
  2019-12-30 file (`scripts/verify_itch_extract.py`), and `tests/test_itch.py` checks it on hand-built files.
* **Live trades:** fills merged into trades (Coinbase: one taker order; Kraken: same timestamp and taker side),
  exchange timestamps as event times, trade-id gaps and disconnects recorded, duplicates dropped; every row is
  labelled `live`, `replay` or `synthetic` ([LIVE.md](LIVE.md)).
* **ITCH mid-price changes:** Nasdaq best bid and offer (Nasdaq's own book, not the NBBO); crossed or locked quotes
  dropped; several updates in one nanosecond collapse to the last state.
* **Daily large moves:** |r_t| > k sigma_{t-1}, EWMA (0.94) volatility started at each series' first valid return,
  defined after 60 returns, never using day t or later. Days without a return are not "at risk".
* **Sector index (SEMI):** equal-weighted mean of the available daily returns of 25 semiconductor stocks, including
  firms later acquired or delisted, so the node has no survivorship bias.
* **2025-2026 extension:** Yahoo adjusted closes for the same 12 stocks; SEMI = their equal-weighted mean; MKT = SPY.
* **EDGAR:** acceptance times converted to US Eastern; weekend filings move to the next business day; bankruptcy
  filings deduplicated by accession number, sectors from SIC divisions.

## What the published results contain

Fitted parameters, likelihoods, test statistics, branching matrices, co-occurrence ratios, counts per year and
synthetic replications. The web terminal ships fitted intensity curves on a coarse grid and aggregated counts, never
event-level vendor or exchange data. EDGAR-derived series (open data) are shipped at daily resolution. The live
snapshot holds trade counts per 5 seconds, model intensities, fitted parameters, block scores and alert episodes,
without prices, sizes or trade ids (the export asserts it); the daily job publishes probabilities, alerts and
whether a burst followed, not prices.
