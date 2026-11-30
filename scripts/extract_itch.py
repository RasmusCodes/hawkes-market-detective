"""Extract trades and Nasdaq top-of-book for the study symbols from a Nasdaq TotalView-ITCH 5.0 file.

Usage:
    python scripts/extract_itch.py --file <path to decompressed .NASDAQ_ITCH50 or .BX_ITCH_50> --out data/processed/itch/<name>

The decompressed sample files come from https://emi.nasdaq.com/ITCH/ (free, but redistribution is not
permitted, so neither the raw files nor the extracted event times are committed).
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from hawkes_detective.data.itch import extract  # noqa: E402

SYMBOLS = ["NVDA", "AMD", "INTC", "MU", "AVGO", "QCOM", "TXN", "AMAT", "LRCX", "KLAC", "ADI", "MCHP", "NXPI",
           "MRVL", "XLNX", "TSM", "ASML", "SMH", "SOXX", "QQQ", "SPY", "AAPL", "MSFT"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--symbols", default=",".join(SYMBOLS))
    a = ap.parse_args()
    t0 = time.time()
    man = extract(a.file, a.symbols.split(","), a.out, log=lambda s: print(s, flush=True))
    print("done in", round(time.time() - t0), "s; counts", man["counts"], flush=True)
    for s, v in man["symbols"].items():
        print(f"  {s:6s} executions {v['executions']:>8d}  quote changes {v['quote_changes']:>8d}", flush=True)


if __name__ == "__main__":
    main()
