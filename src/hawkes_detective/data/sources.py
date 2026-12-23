"""Daily prices (CRSP via the statarb project's WRDS pull; Yahoo Finance for 2025-2026) and SEC EDGAR events.

Paths are configured with environment variables so nothing user-specific lives in the code:
    HMD_CRSP_DIR        processed CRSP panel folder (default: ../statarb/data/processed_crsp)
    HMD_FUNDALPHA_DB    earnings-engine SQLite database with SEC filings (default: ../earnings-engine/data/fundalpha.db)
    SEC_USER_AGENT      contact string SEC requires from automated clients (read at run time, never stored)
"""
from __future__ import annotations

import json
import os
import sqlite3
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]

SEMI_TICKERS = ["NVDA", "AMD", "AVGO", "MU", "INTC", "QCOM", "TXN", "AMAT", "LRCX", "KLAC", "ADI", "MCHP"]
# survivorship-free sector index: also includes semiconductor firms that later left the market
SECTOR_EXTRA = ["XLNX", "ALTR", "LLTC", "MXIM", "BRCM", "NSM", "LSI", "NXPI", "ON", "MPWR", "TER", "SWKS", "QRVO"]
YAHOO_EXTRA = ["TSM", "ASML", "SMH", "SOXX", "QQQ", "SPY"]


def crsp_dir() -> Path:
    return Path(os.environ.get("HMD_CRSP_DIR", ROOT.parent / "statarb" / "data" / "processed_crsp"))


def fundalpha_db() -> Path:
    return Path(os.environ.get("HMD_FUNDALPHA_DB", ROOT.parent / "earnings-engine" / "data" / "fundalpha.db"))


def load_crsp_field(tickers: list[str], panel: str = "panel_tr", start="1990-01-01", end="2024-12-31") -> pd.DataFrame:
    """One daily CRSP panel (panel_tr = total return, panel_volume = shares traded, ...) for tickers matched by
    S&P 500 member ticker in the statarb build."""
    base = crsp_dir()
    sec = pd.read_parquet(base / "securities.parquet")
    cols, names = [], []
    for t in tickers:
        m = sec[sec.member_tickers.fillna("").str.contains(rf"\b{t}\b", regex=True)]
        if len(m) != 1:
            raise ValueError(f"ticker {t}: {len(m)} CRSP matches")
        cols.append(str(int(m.permno.iloc[0])))
        names.append(t)
    df = pd.read_parquet(base / f"{panel}.parquet", columns=cols)
    df.columns = names
    return df.loc[start:end]


def load_crsp_returns(tickers: list[str], start="1990-01-01", end="2024-12-31") -> pd.DataFrame:
    """Daily total returns (delisting returns included by the statarb build) for tickers matched by member ticker."""
    return load_crsp_field(tickers, "panel_tr", start, end)


def load_crsp_pit_members(as_of: str = "2012-12-31", start="1990-01-01", end="2024-12-31") -> tuple[pd.DataFrame, pd.DataFrame]:
    """Point-in-time universe: every S&P 500 member on ``as_of`` (CRSP constituent history), whatever happened to
    it later. Returns (daily total returns with one column per PERMNO, one row per member with its descriptors)."""
    base = crsp_dir()
    pm = pd.read_parquet(base / "panel_member.parquet")
    pm.index = pd.to_datetime(pm.index)
    on = pm.loc[:as_of].iloc[-1].fillna(0).astype(bool)
    members = [c for c in pm.columns if on[c]]
    sec = pd.read_parquet(base / "securities.parquet")
    sec.index = sec.permno.astype(int).astype(str)
    info = sec.loc[members, ["name", "member_tickers", "sic", "ff48", "ff48_name"]].copy()
    info.insert(0, "permno", members)
    info["as_of"] = str(pm.loc[:as_of].index[-1].date())
    ret = pd.read_parquet(base / "panel_tr.parquet", columns=members)
    ret.index = pd.to_datetime(ret.index)
    return ret.loc[start:end], info.reset_index(drop=True)


def load_crsp_market(start="1990-01-01", end="2024-12-31") -> pd.Series:
    b = pd.read_parquet(crsp_dir() / "benchmarks_daily.parquet", columns=["SP500_VW_CRSP"])
    return b["SP500_VW_CRSP"].loc[start:end].rename("MKT")


def fetch_yahoo_daily(ticker: str, cache_dir: str | Path, start="2000-01-01", end="2026-12-31", sleep: float = 0.6) -> pd.DataFrame:
    """Daily OHLCV + adjusted close from Yahoo's public chart API, cached as raw JSON (not redistributed)."""
    import requests

    cache = Path(cache_dir) / f"{ticker}.json"
    if not cache.exists():
        p1 = int(pd.Timestamp(start, tz="UTC").timestamp())
        p2 = int(pd.Timestamp(end, tz="UTC").timestamp())
        r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}",
                         params={"period1": p1, "period2": p2, "interval": "1d", "includeAdjustedClose": "true",
                                 "events": "div,splits"},
                         headers={"User-Agent": "Mozilla/5.0 (hawkes-market-detective research)"}, timeout=60)
        r.raise_for_status()
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(r.text, encoding="utf-8")
        time.sleep(sleep)
    js = json.loads(cache.read_text(encoding="utf-8"))["chart"]["result"][0]
    ts = pd.to_datetime(js["timestamp"], unit="s", utc=True).tz_convert("America/New_York").normalize().tz_localize(None)
    q = js["indicators"]["quote"][0]
    adj = js["indicators"].get("adjclose", [{}])[0].get("adjclose")
    df = pd.DataFrame({"open": q["open"], "high": q["high"], "low": q["low"], "close": q["close"],
                       "volume": q["volume"], "adjclose": adj if adj is not None else q["close"]}, index=ts)
    df.index.name = "date"
    df = df[~df.index.duplicated(keep="last")]
    # Yahoo can leave the latest session's adjclose empty: fall back to the close for that row only
    df["adjclose"] = df["adjclose"].fillna(df["close"])
    return df


# ---------------------------------------------------------------------------------------------- EDGAR
def load_earnings_releases() -> pd.DataFrame:
    """8-K Item 2.02 earnings releases of ~50 US semiconductor companies (earnings-engine build, SEC EDGAR)."""
    con = sqlite3.connect(f"file:{fundalpha_db()}?mode=ro", uri=True)
    df = pd.read_sql("select ticker, period_end, release_et, release_utc, session, release_source from earnings_events",
                     con)
    con.close()
    df["release_utc"] = pd.to_datetime(df.release_utc, utc=True, format="mixed")
    return df.dropna(subset=["release_utc"]).sort_values("release_utc").reset_index(drop=True)


def load_8k_filings() -> pd.DataFrame:
    con = sqlite3.connect(f"file:{fundalpha_db()}?mode=ro", uri=True)
    df = pd.read_sql("select ticker, cik, accn, form, filing_date, items, acceptance_utc from filings "
                     "where form in ('8-K', '8-K/A')", con)
    con.close()
    df["acceptance_utc"] = pd.to_datetime(df.acceptance_utc, utc=True, format="mixed")
    return df.dropna(subset=["acceptance_utc"]).sort_values("acceptance_utc").reset_index(drop=True)


def fetch_bankruptcy_8k(cache_dir: str | Path, first_year: int = 2004, last_year: int = 2026, sleep: float = 0.25,
                        log=print) -> pd.DataFrame:
    """Every 8-K reporting Item 1.03 (Bankruptcy or Receivership) via EDGAR full-text search, deduplicated by
    accession number. Queried by quarter to stay below the search API's 10,000-hit window."""
    import requests

    ua = os.environ.get("SEC_USER_AGENT")
    if not ua:
        raise RuntimeError("set SEC_USER_AGENT (SEC asks automated clients for a contact string)")
    cache = Path(cache_dir)
    cache.mkdir(parents=True, exist_ok=True)
    rows = []
    for year in range(first_year, last_year + 1):
        for qtr, (a, b) in enumerate([("01-01", "03-31"), ("04-01", "06-30"), ("07-01", "09-30"), ("10-01", "12-31")], 1):
            f = cache / f"fts_{year}Q{qtr}.json"
            if not f.exists():
                hits, start = [], 0
                while True:
                    r = requests.get("https://efts.sec.gov/LATEST/search-index",
                                     params={"q": '"Item 1.03"', "forms": "8-K", "dateRange": "custom",
                                             "startdt": f"{year}-{a}", "enddt": f"{year}-{b}", "from": start},
                                     headers={"User-Agent": ua}, timeout=60)
                    r.raise_for_status()
                    js = r.json()["hits"]
                    hits.extend(h["_source"] | {"_id": h["_id"]} for h in js["hits"])
                    total = js["total"]["value"]
                    start += 100
                    time.sleep(sleep)
                    if start >= min(total, 10000) or not js["hits"]:
                        break
                f.write_text(json.dumps(hits), encoding="utf-8")
                log(f"  {year}Q{qtr}: {len(hits)} hits")
            for h in json.loads(f.read_text(encoding="utf-8")):
                if "1.03" not in (h.get("items") or []):
                    continue
                if h.get("form") != "8-K":
                    continue
                rows.append({"adsh": h["adsh"], "file_date": h["file_date"], "cik": (h.get("ciks") or [None])[0],
                             "name": (h.get("display_names") or [None])[0], "sic": (h.get("sics") or [None])[0],
                             "state": (h.get("biz_states") or [None])[0]})
    df = pd.DataFrame(rows).drop_duplicates("adsh")
    df["file_date"] = pd.to_datetime(df.file_date)
    return df.sort_values("file_date").reset_index(drop=True)


SIC_DIVISIONS = [  # SEC/OSHA SIC divisions by first two digits
    ((1, 9), "Agriculture"), ((10, 14), "Mining & energy"), ((15, 17), "Construction"), ((20, 39), "Manufacturing"),
    ((40, 49), "Transport & utilities"), ((50, 51), "Wholesale"), ((52, 59), "Retail"), ((60, 67), "Finance & real estate"),
    ((70, 89), "Services"), ((90, 99), "Public & other"),
]


def sic_division(sic) -> str:
    try:
        two = int(f"{int(sic):04d}"[:2])          # SIC codes are 4 digits; 0100-0999 = agriculture
    except (TypeError, ValueError):
        return "Unknown"
    for (lo, hi), name in SIC_DIVISIONS:
        if lo <= two <= hi:
            return name
    return "Unknown"
