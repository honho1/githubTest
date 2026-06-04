"""Pluggable data layer.

Every source returns a tidy OHLCV DataFrame:
    index: DatetimeIndex (name="Date")
    columns: Open, High, Low, Close, Volume

- YFinanceSource: live data from Yahoo. Works on your machine or any
  environment whose network policy allowlists query*.finance.yahoo.com.
- CSVSource: reads data/<TICKER>.csv. Works everywhere, including
  sandboxed environments where Yahoo is blocked.

Pick a source via get_source("yfinance" | "csv"), so the rest of the
app never changes when you swap backends.
"""

from __future__ import annotations

import os
from abc import ABC, abstractmethod

import pandas as pd

OHLCV_COLUMNS = ["Open", "High", "Low", "Close", "Volume"]

# Default location for CSV-backed data, resolved relative to repo root.
DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")


class DataSource(ABC):
    """Abstract price-history provider."""

    @abstractmethod
    def get_history(
        self, ticker: str, period: str = "6mo", interval: str = "1d"
    ) -> pd.DataFrame:
        """Return an OHLCV DataFrame for ``ticker``."""

    @staticmethod
    def _normalize(df: pd.DataFrame) -> pd.DataFrame:
        """Coerce arbitrary input into the canonical OHLCV shape."""
        if df is None or len(df) == 0:
            raise ValueError("No data returned for the requested ticker/range.")

        # yfinance can hand back a MultiIndex on columns (one level per ticker).
        if isinstance(df.columns, pd.MultiIndex):
            df = df.copy()
            df.columns = df.columns.get_level_values(0)

        missing = [c for c in OHLCV_COLUMNS if c not in df.columns]
        if missing:
            raise ValueError(f"Data is missing required columns: {missing}")

        out = df[OHLCV_COLUMNS].copy()
        out.index = pd.to_datetime(out.index)
        out.index.name = "Date"
        return out.dropna(how="all")


class YFinanceSource(DataSource):
    """Live OHLCV from Yahoo Finance via the yfinance package."""

    def get_history(
        self, ticker: str, period: str = "6mo", interval: str = "1d"
    ) -> pd.DataFrame:
        import yfinance as yf

        df = yf.download(
            ticker,
            period=period,
            interval=interval,
            progress=False,
            auto_adjust=True,
        )
        return self._normalize(df)


class CSVSource(DataSource):
    """OHLCV from local CSV files (``data/<TICKER>.csv``)."""

    def __init__(self, data_dir: str = DATA_DIR):
        self.data_dir = data_dir

    def get_history(
        self, ticker: str, period: str = "6mo", interval: str = "1d"
    ) -> pd.DataFrame:
        path = os.path.join(self.data_dir, f"{ticker.upper()}.csv")
        if not os.path.exists(path):
            available = self.available_tickers()
            raise FileNotFoundError(
                f"No local CSV for '{ticker}' at {path}. "
                f"Available: {', '.join(available) or '(none)'}"
            )
        df = pd.read_csv(path, parse_dates=["Date"], index_col="Date")
        return self._normalize(df)

    def available_tickers(self) -> list[str]:
        if not os.path.isdir(self.data_dir):
            return []
        return sorted(
            f[:-4] for f in os.listdir(self.data_dir) if f.lower().endswith(".csv")
        )


def get_source(name: str = "csv") -> DataSource:
    """Factory: return a DataSource by name ("yfinance" or "csv")."""
    name = (name or "").lower()
    if name in ("yfinance", "yahoo", "live"):
        return YFinanceSource()
    if name in ("csv", "local", "file"):
        return CSVSource()
    raise ValueError(f"Unknown data source: {name!r}. Use 'yfinance' or 'csv'.")
