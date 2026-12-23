"""Build every processed dataset used by the research (data/ is git-ignored; see docs/DATA.md).

    python scripts/build_data.py itch       # needs data/processed/itch/<day>/ from scripts/extract_itch.py
    python scripts/build_data.py itch-days  # every extracted day (scripts/extract_itch_days.py), addendum 1
    python scripts/build_data.py crsp       # needs the statarb CRSP panel (HMD_CRSP_DIR)
    python scripts/build_data.py crsp-extra # daily volume + the point-in-time S&P 500 universe (robustness studies)
    python scripts/build_data.py yahoo      # downloads daily bars (cached under data/raw/yahoo)
    python scripts/build_data.py edgar      # earnings-engine SEC database + EDGAR full-text search (SEC_USER_AGENT)
    python scripts/build_data.py all
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hawkes_detective.data import events as E  # noqa: E402
from hawkes_detective.data import provenance as P  # noqa: E402
from hawkes_detective.data import sources as S  # noqa: E402

PROC = ROOT / "data" / "processed"
RAW = ROOT / "data" / "raw"
MANIFEST = ROOT / "data" / "manifest.json"
ITCH_SYMBOLS = ["NVDA", "AMD", "INTC", "MU", "AVGO", "QCOM", "TXN", "AMAT", "LRCX", "KLAC", "ADI", "MCHP", "NXPI",
                "MRVL", "XLNX", "TSM", "ASML", "SMH", "SOXX", "QQQ", "SPY", "AAPL", "MSFT"]


def build_itch():
    for venue, folder, src in [("nasdaq", "20191230-nasdaq", "12302019.NASDAQ_ITCH50 (emi.nasdaq.com/ITCH/)"),
                               ("bx", "20191230-bx", "20191230.BX_ITCH_50 (emi.nasdaq.com/ITCH/)")]:
        d = PROC / "itch" / folder
        if not (d / "manifest.json").exists():
            print("missing", d, "- run scripts/extract_itch.py first")
            continue
        trades, mids = [], []
        for s in ITCH_SYMBOLS:
            if not (d / f"{s}_trades.npz").exists():
                continue
            tr = E.load_itch_trades(d, s)
            tr.insert(0, "symbol", s)
            trades.append(tr[["symbol", "t", "aggressor", "shares", "n_fills", "price_first", "price_last"]])
            mid = E.load_itch_mid_changes(d, s)
            mid.insert(0, "symbol", s)
            mids.append(mid[["symbol", "t", "direction", "spread", "mid2"]])
        T = pd.concat(trades, ignore_index=True)
        Mi = pd.concat(mids, ignore_index=True)
        pt = PROC / f"itch_{venue}_trades.parquet"
        pm = PROC / f"itch_{venue}_mid.parquet"
        T.to_parquet(pt, index=False)
        Mi.to_parquet(pm, index=False)
        P.update_manifest(MANIFEST, P.record(f"itch_{venue}_trades", pt, src, "exchange_sample", len(T),
                                             "trades = executions merged by (ns timestamp, aggressor); 09:30-16:00 ET, 2019-12-30"))
        P.update_manifest(MANIFEST, P.record(f"itch_{venue}_mid", pm, src, "exchange_sample", len(Mi),
                                             "Nasdaq-book best bid/ask midpoint changes (not NBBO)"))
        print(venue, "trades", len(T), "mid changes", len(Mi))
        print(T.groupby("symbol").size().to_string())


def build_itch_days():
    """Per-day event files for the multi-day study (pre-registration addendum 1): every extracted day and venue.

    data/processed/itch_days/<YYYYMMDD>_<venue>_trades.parquet and _mid.parquet, same event definitions as
    build_itch(). A day whose extraction reported unknown order references, wrong message lengths or a cut final
    message is refused (the addendum's exclusion rule).
    """
    out_dir = PROC / "itch_days"
    out_dir.mkdir(parents=True, exist_ok=True)
    for d in sorted((PROC / "itch").iterdir()):
        man_path = d / "manifest.json"
        if not d.is_dir() or not man_path.exists():
            continue
        day, venue = d.name.split("-")
        man = json.loads(man_path.read_text(encoding="utf-8"))
        c = man["counts"]
        if c["length_mismatch"] or c["unknown_ref"] or c.get("trailing_bytes", 0):
            print("REFUSED", d.name, c)
            continue
        trades, mids = [], []
        for s in ITCH_SYMBOLS:
            if not (d / f"{s}_trades.npz").exists():
                continue
            tr = E.load_itch_trades(d, s)
            tr.insert(0, "symbol", s)
            trades.append(tr[["symbol", "t", "aggressor", "shares", "n_fills", "price_first", "price_last"]])
            mid = E.load_itch_mid_changes(d, s)
            mid.insert(0, "symbol", s)
            mids.append(mid[["symbol", "t", "direction", "spread", "mid2"]])
        T = pd.concat(trades, ignore_index=True)
        Mi = pd.concat(mids, ignore_index=True)
        pt, pm = out_dir / f"{day}_{venue}_trades.parquet", out_dir / f"{day}_{venue}_mid.parquet"
        T.to_parquet(pt, index=False)
        Mi.to_parquet(pm, index=False)
        src = f"{man['source_file']} (emi.nasdaq.com/ITCH/)"
        iso = f"{day[:4]}-{day[4:6]}-{day[6:]}"
        crc = " gzip CRC-32 verified;" if man.get("gzip_crc32_verified") else ""
        P.update_manifest(MANIFEST, P.record(f"itch_{day}_{venue}_trades", pt, src, "exchange_sample", len(T),
                                             f"trades = executions merged by (ns timestamp, aggressor); 09:30-16:00 ET, "
                                             f"{iso};{crc} 0 unknown refs / length mismatches"))
        P.update_manifest(MANIFEST, P.record(f"itch_{day}_{venue}_mid", pm, src, "exchange_sample", len(Mi),
                                             f"Nasdaq-book best bid/ask midpoint changes (not NBBO), {iso}"))
        print(day, venue, "trades", len(T), "mid changes", len(Mi), flush=True)


def build_crsp():
    tick = S.SEMI_TICKERS + S.SECTOR_EXTRA
    r = S.load_crsp_returns(tick, "1990-01-01", "2024-12-31")
    r["MKT"] = S.load_crsp_market("1990-01-01", "2024-12-31")
    p = PROC / "crsp_daily_returns.parquet"
    r.to_parquet(p)
    P.update_manifest(MANIFEST, P.record("crsp_daily_returns", p, "CRSP daily stock file via WRDS (statarb build)",
                                         "vendor", len(r), "total returns incl. delisting; MKT = CRSP S&P 500 VW"))
    print("crsp", r.shape, r.notna().sum().to_dict())


def build_crsp_extra():
    """Inputs of the 2026-12-22 robustness studies; the files above are left untouched (their hashes are in the
    published records)."""
    v = S.load_crsp_field(S.SEMI_TICKERS, "panel_volume", "1990-01-01", "2024-12-31")
    p = PROC / "crsp_daily_volume.parquet"
    v.to_parquet(p)
    P.update_manifest(MANIFEST, P.record("crsp_daily_volume", p, "CRSP daily stock file via WRDS (statarb build)",
                                         "vendor", len(v), "shares traded per day, 12 named semiconductor stocks"))
    r, info = S.load_crsp_pit_members("2012-12-31")
    p = PROC / "crsp_pit_sp500_2012.parquet"
    r.to_parquet(p)
    q = PROC / "crsp_pit_sp500_2012_members.parquet"
    info.to_parquet(q, index=False)
    P.update_manifest(MANIFEST, P.record("crsp_pit_sp500_2012", p, "CRSP daily stock file via WRDS (statarb build)",
                                         "vendor", len(r), f"total returns incl. delisting of all {len(info)} S&P 500 "
                                         f"members on {info.as_of.iloc[0]} (CRSP constituent history); members table "
                                         f"in {q.name}"))
    print("crsp volume", v.shape, "pit universe", r.shape, "members", len(info))


def build_yahoo():
    tick = S.SEMI_TICKERS + S.YAHOO_EXTRA
    closes = {}
    for t in tick:
        df = S.fetch_yahoo_daily(t, RAW / "yahoo")
        closes[t] = df["adjclose"]
    px = pd.DataFrame(closes).sort_index()
    ret = px.pct_change(fill_method=None)
    p = PROC / "yahoo_daily_returns.parquet"
    ret.to_parquet(p)
    P.update_manifest(MANIFEST, P.record("yahoo_daily_returns", p, "Yahoo Finance chart API (adjusted close)",
                                         "vendor", len(ret), f"{ret.index.min().date()} to {ret.index.max().date()}"))
    print("yahoo", ret.shape, ret.index.min(), ret.index.max())


def build_edgar():
    er = S.load_earnings_releases()
    p = PROC / "edgar_earnings_releases.parquet"
    er.to_parquet(p, index=False)
    P.update_manifest(MANIFEST, P.record("edgar_earnings_releases", p, "SEC EDGAR 8-K Item 2.02 (earnings-engine build)",
                                         "open", len(er), "release time = EDGAR acceptance time (UTC)"))
    k8 = S.load_8k_filings()
    p = PROC / "edgar_8k_filings.parquet"
    k8.to_parquet(p, index=False)
    P.update_manifest(MANIFEST, P.record("edgar_8k_filings", p, "SEC EDGAR submissions (earnings-engine build)",
                                         "open", len(k8), "all 8-K and 8-K/A of ~50 semiconductor issuers"))
    bk = S.fetch_bankruptcy_8k(RAW / "edgar_fts", log=lambda s: print(s, flush=True))
    bk["division"] = bk.sic.map(S.sic_division)
    p = PROC / "edgar_bankruptcy_8k.parquet"
    bk.to_parquet(p, index=False)
    P.update_manifest(MANIFEST, P.record("edgar_bankruptcy_8k", p, "SEC EDGAR full-text search: 8-K Item 1.03",
                                         "open", len(bk), "first filing per accession; daily resolution"))
    print("earnings", len(er), "8-K", len(k8), "bankruptcy 8-K", len(bk))
    print(bk.groupby(bk.file_date.dt.year).size().to_string())


def main():
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    PROC.mkdir(parents=True, exist_ok=True)
    steps = {"itch": build_itch, "itch-days": build_itch_days, "crsp": build_crsp, "crsp-extra": build_crsp_extra,
             "yahoo": build_yahoo, "edgar": build_edgar}
    for k, f in steps.items():
        if what in (k, "all"):
            print("==", k, flush=True)
            f()


if __name__ == "__main__":
    main()
