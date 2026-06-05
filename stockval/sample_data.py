"""Generate synthetic OHLCV CSVs for offline development.

Produces a deterministic geometric-random-walk price series so the
dashboard, indicators, and valuation are fully testable in environments
where live data (Yahoo) is blocked by the network policy.

Run as a module to (re)create files under data/:
    python -m stockval.sample_data
"""

from __future__ import annotations

import os

import numpy as np
import pandas as pd

from .datasource import DATA_DIR


def generate_ohlcv(
    ticker: str,
    days: int = 365,
    start_price: float = 100.0,
    annual_vol: float = 0.30,
    annual_drift: float = 0.08,
    seed: int | None = None,
) -> pd.DataFrame:
    """Return a synthetic but realistic OHLCV DataFrame (business days)."""
    if seed is None:
        # Stable per-ticker seed so regenerating gives the same series.
        seed = abs(hash(ticker)) % (2**32)
    rng = np.random.default_rng(seed)

    dates = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=days)
    dt = 1.0 / 252.0
    shocks = rng.normal(
        loc=(annual_drift - 0.5 * annual_vol**2) * dt,
        scale=annual_vol * np.sqrt(dt),
        size=days,
    )
    close = start_price * np.exp(np.cumsum(shocks))

    prev_close = np.empty_like(close)
    prev_close[0] = start_price
    prev_close[1:] = close[:-1]

    open_ = prev_close * (1 + rng.normal(0, 0.003, days))
    intraday = np.abs(rng.normal(0, annual_vol * np.sqrt(dt), days)) * close
    high = np.maximum(open_, close) + intraday
    low = np.minimum(open_, close) - intraday
    low = np.maximum(low, 0.01)  # never negative
    volume = rng.integers(1_000_000, 10_000_000, days)

    return pd.DataFrame(
        {
            "Open": open_,
            "High": high,
            "Low": low,
            "Close": close,
            "Volume": volume,
        },
        index=pd.DatetimeIndex(dates, name="Date"),
    ).round(2)


def write_samples(tickers: dict[str, float] | None = None, days: int = 365) -> list[str]:
    """Write one CSV per ticker into DATA_DIR; return the file paths."""
    tickers = tickers or {
        "AAPL": 180.0, "MSFT": 400.0, "TSLA": 250.0, "NVDA": 120.0,
        "AMD": 140.0, "GOOG": 150.0, "AMZN": 175.0, "META": 480.0,
    }
    os.makedirs(DATA_DIR, exist_ok=True)
    paths = []
    for ticker, price in tickers.items():
        df = generate_ohlcv(ticker, days=days, start_price=price)
        path = os.path.join(DATA_DIR, f"{ticker.upper()}.csv")
        df.to_csv(path)
        paths.append(path)
    return paths


if __name__ == "__main__":
    for p in write_samples():
        print("wrote", p)
