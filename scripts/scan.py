"""Scan multiple tickers and print a ranked valuation table.

Usage:
    python -m scripts.scan AAPL MSFT TSLA          # explicit tickers (CSV source)
    python -m scripts.scan --source yfinance NVDA AMD
    python -m scripts.scan --period 1y --only BUY  # CSV: scans all local tickers

With no tickers and the CSV source, every ticker under data/ is scanned.
"""

from __future__ import annotations

import argparse

from stockval.datasource import CSVSource
from stockval.screener import scan, top_signals


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Multi-ticker technical screener.")
    p.add_argument("tickers", nargs="*", help="Ticker symbols (default: all local CSVs).")
    p.add_argument("--source", default="csv",
                   help="Data source: csv, yfinance, stooq, alphavantage, tiingo.")
    p.add_argument("--period", default="6mo", help="History window (e.g. 3mo, 6mo, 1y).")
    p.add_argument("--only", choices=["BUY", "HOLD", "SELL"],
                   help="Show only rows with this signal.")
    args = p.parse_args(argv)

    tickers = args.tickers
    if not tickers:
        if args.source == "csv":
            tickers = CSVSource().available_tickers()
        if not tickers:
            p.error("No tickers given and none found locally. Pass tickers explicitly.")

    df = scan(tickers, source=args.source, period=args.period)
    if args.only:
        df = top_signals(df, args.only)

    if df.empty:
        print("No results.")
        return 0

    # Compact console view (drop the long Reasons column).
    view = df.drop(columns=["Reasons"])
    print(view.to_string(index=False))
    n_buy = (df["Signal"] == "BUY").sum()
    n_sell = (df["Signal"] == "SELL").sum()
    n_err = (df["Signal"] == "ERROR").sum()
    print(f"\n{len(df)} scanned · {n_buy} BUY · {n_sell} SELL"
          + (f" · {n_err} errored" if n_err else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
