"""Quick connectivity + live-fetch check for the configured data sources.

Usage:
    python -m scripts.live_check            # probe + fetch AAPL from each live source
    python -m scripts.live_check MSFT 3mo   # custom ticker / period

Exit code is 0 if at least one live source returned data, else 1. Handy as a
preflight in CI or when verifying an environment's network allowlist.
"""

from __future__ import annotations

import sys

from stockval.datasource import (
    DataSourceUnavailable,
    check_connectivity,
    get_source,
)

LIVE_SOURCES = ["yfinance", "stooq"]


def main(argv: list[str]) -> int:
    ticker = argv[0] if argv else "AAPL"
    period = argv[1] if len(argv) > 1 else "6mo"

    print(f"Checking live data for {ticker} (period={period})\n")
    any_ok = False

    for name in LIVE_SOURCES:
        ok, msg = check_connectivity(name)
        status = "reachable" if ok else "BLOCKED"
        print(f"[{name}] connectivity: {status}")
        if not ok:
            print(f"    {msg.splitlines()[0]}")
            continue
        try:
            df = get_source(name).get_history(ticker, period=period)
            last = df.iloc[-1]
            print(
                f"    fetched {len(df)} rows; "
                f"last close {last['Close']:.2f} on {df.index[-1].date()}"
            )
            any_ok = True
        except DataSourceUnavailable as exc:
            print(f"    fetch failed: {exc.args[0].splitlines()[0]}")
        except Exception as exc:  # noqa: BLE001
            print(f"    fetch error: {exc}")
        print()

    if any_ok:
        print("RESULT: live data is working. ✅")
        return 0
    print(
        "RESULT: no live source reachable from here. ❌\n"
        "Use the offline CSV source, or allowlist a finance host on the "
        "environment's network policy."
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
