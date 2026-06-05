"""Pluggable data layer.

Every source returns a tidy OHLCV DataFrame:
    index: DatetimeIndex (name="Date")
    columns: Open, High, Low, Close, Volume

Sources:
- YFinanceSource: live data from Yahoo (query*.finance.yahoo.com).
- StooqSource:    live data from Stooq (stooq.com) -- no API key, a handy
                  fallback when Yahoo is unreachable.
- CSVSource:      reads data/<TICKER>.csv. Works everywhere, including
                  sandboxed environments where outbound finance hosts are
                  blocked by the network policy.

Pick a source via get_source("yfinance" | "stooq" | "csv"), so the rest of
the app never changes when you swap backends.

NOTE ON SANDBOXES: managed/web environments often enforce a strict outbound
allowlist. If the host a live source needs isn't allowlisted, you'll get an
HTTP 403 ("Host not in allowlist"). That's surfaced here as a
DataSourceUnavailable with a clear, actionable message -- it is NOT a bug in
this code. Allowlist the host on the environment, or use CSVSource offline.
See https://code.claude.com/docs/en/claude-code-on-the-web
"""

from __future__ import annotations

import os
from abc import ABC, abstractmethod
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import pandas as pd

OHLCV_COLUMNS = ["Open", "High", "Low", "Close", "Volume"]

# Default location for CSV-backed data, resolved relative to repo root.
DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")

# Hosts each live source needs to reach. Used by the connectivity preflight
# and to produce actionable allowlist guidance.
LIVE_HOSTS = {
    "yfinance": ["query1.finance.yahoo.com", "query2.finance.yahoo.com"],
    "stooq": ["stooq.com"],
    "alphavantage": ["www.alphavantage.co"],
    "tiingo": ["api.tiingo.com"],
}


class DataSourceUnavailable(RuntimeError):
    """Raised when a live source cannot reach its data host.

    Typically an outbound-allowlist block (HTTP 403) in a sandboxed
    environment, or a plain network outage.
    """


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
        return out.dropna(how="all").sort_index()


def _blocked_message(source: str, detail: str) -> str:
    hosts = ", ".join(LIVE_HOSTS.get(source, [])) or "the data host"
    return (
        f"Live source '{source}' could not reach {hosts} ({detail}).\n"
        f"This is usually an outbound-allowlist block in a sandboxed "
        f"environment. To fix: allowlist {hosts} on the environment's "
        f"network policy, run where the host is reachable (e.g. your laptop), "
        f"or use the offline CSV source.\n"
        f"Docs: https://code.claude.com/docs/en/claude-code-on-the-web"
    )


def check_connectivity(source: str, timeout: float = 8.0) -> tuple[bool, str]:
    """Preflight: can ``source``'s host(s) be reached?

    Returns (ok, message). Does not fetch real data -- just probes the host.
    """
    hosts = LIVE_HOSTS.get(source.lower())
    if not hosts:
        return True, f"'{source}' needs no network (offline source)."
    last_err = "unknown error"
    for host in hosts:
        try:
            req = Request(f"https://{host}/", headers={"User-Agent": "stockval/0.1"})
            with urlopen(req, timeout=timeout) as resp:  # noqa: S310 - fixed https host
                if resp.status < 500:
                    return True, f"{host} reachable (HTTP {resp.status})."
                last_err = f"HTTP {resp.status}"
        except HTTPError as exc:
            # A 4xx other than 403 still means we reached the host.
            if exc.code == 403:
                last_err = "HTTP 403 (host not in allowlist?)"
                continue
            return True, f"{host} reachable (HTTP {exc.code})."
        except (URLError, OSError) as exc:
            last_err = str(getattr(exc, "reason", exc))
    return False, _blocked_message(source, last_err)


class YFinanceSource(DataSource):
    """Live OHLCV from Yahoo Finance via the yfinance package."""

    name = "yfinance"

    def get_history(
        self, ticker: str, period: str = "6mo", interval: str = "1d"
    ) -> pd.DataFrame:
        import yfinance as yf

        try:
            df = yf.download(
                ticker,
                period=period,
                interval=interval,
                progress=False,
                auto_adjust=True,
                threads=False,
            )
        except Exception as exc:  # noqa: BLE001 - normalize to our error type
            raise DataSourceUnavailable(_blocked_message(self.name, str(exc))) from exc

        # yfinance swallows network errors and returns an empty frame, so an
        # empty result here most often means the host was blocked.
        if df is None or len(df) == 0:
            ok, msg = check_connectivity(self.name)
            if not ok:
                raise DataSourceUnavailable(msg)
            raise ValueError(
                f"No data returned for '{ticker}'. Check the ticker symbol "
                f"and that the period/interval are valid."
            )
        return self._normalize(df)


class StooqSource(DataSource):
    """Live OHLCV from Stooq (stooq.com) -- no API key required.

    Stooq serves a daily CSV per symbol. US tickers use the ``.us`` suffix
    (added automatically when the symbol has no market suffix).
    """

    name = "stooq"
    BASE = "https://stooq.com/q/d/l/"

    def get_history(
        self, ticker: str, period: str = "6mo", interval: str = "1d"
    ) -> pd.DataFrame:
        symbol = ticker.lower()
        if "." not in symbol:
            symbol += ".us"
        url = f"{self.BASE}?s={symbol}&i=d"
        try:
            req = Request(url, headers={"User-Agent": "stockval/0.1"})
            with urlopen(req, timeout=15) as resp:  # noqa: S310 - fixed https host
                df = pd.read_csv(resp)
        except HTTPError as exc:
            detail = "HTTP 403 (host not in allowlist?)" if exc.code == 403 else f"HTTP {exc.code}"
            raise DataSourceUnavailable(_blocked_message(self.name, detail)) from exc
        except (URLError, OSError) as exc:
            raise DataSourceUnavailable(
                _blocked_message(self.name, str(getattr(exc, "reason", exc)))
            ) from exc

        if df.empty or "Date" not in df.columns:
            raise ValueError(
                f"Stooq returned no usable data for '{ticker}'. "
                f"Check the symbol (US tickers look like 'AAPL')."
            )
        df = df.set_index("Date")
        return self._normalize(df)


class AlphaVantageSource(DataSource):
    """Live OHLCV from Alpha Vantage. Requires a free API key.

    Set the key via the ALPHAVANTAGE_API_KEY env var (or pass api_key=...).
    Get one at https://www.alphavantage.co/support/#api-key
    """

    name = "alphavantage"
    BASE = "https://www.alphavantage.co/query"

    def __init__(self, api_key: str | None = None):
        self.api_key = api_key or os.environ.get("ALPHAVANTAGE_API_KEY")

    def get_history(
        self, ticker: str, period: str = "6mo", interval: str = "1d"
    ) -> pd.DataFrame:
        if not self.api_key:
            raise ValueError(
                "Alpha Vantage needs an API key. Set ALPHAVANTAGE_API_KEY or "
                "pass api_key=... (free key: alphavantage.co/support/#api-key)."
            )
        outputsize = "full" if period in ("2y", "5y", "10y", "max") else "compact"
        url = (
            f"{self.BASE}?function=TIME_SERIES_DAILY&symbol={ticker.upper()}"
            f"&outputsize={outputsize}&datatype=csv&apikey={self.api_key}"
        )
        try:
            req = Request(url, headers={"User-Agent": "stockval/0.1"})
            with urlopen(req, timeout=20) as resp:  # noqa: S310 - fixed https host
                df = pd.read_csv(resp)
        except HTTPError as exc:
            detail = "HTTP 403 (host not in allowlist?)" if exc.code == 403 else f"HTTP {exc.code}"
            raise DataSourceUnavailable(_blocked_message(self.name, detail)) from exc
        except (URLError, OSError) as exc:
            raise DataSourceUnavailable(
                _blocked_message(self.name, str(getattr(exc, "reason", exc)))
            ) from exc

        # CSV cols: timestamp,open,high,low,close,volume -- or a JSON-ish error note.
        if "timestamp" not in df.columns:
            raise ValueError(
                f"Alpha Vantage returned no data for '{ticker}' "
                f"(rate limit or bad symbol). Response: {df.head(1).to_dict()}"
            )
        df = df.rename(
            columns={
                "timestamp": "Date",
                "open": "Open",
                "high": "High",
                "low": "Low",
                "close": "Close",
                "volume": "Volume",
            }
        ).set_index("Date")
        return self._normalize(df)


class TiingoSource(DataSource):
    """Live OHLCV from Tiingo. Requires a free API token.

    Set the token via the TIINGO_API_KEY env var (or pass api_key=...).
    Get one at https://www.tiingo.com/
    """

    name = "tiingo"
    BASE = "https://api.tiingo.com/tiingo/daily"

    def __init__(self, api_key: str | None = None):
        self.api_key = api_key or os.environ.get("TIINGO_API_KEY")

    def get_history(
        self, ticker: str, period: str = "6mo", interval: str = "1d"
    ) -> pd.DataFrame:
        if not self.api_key:
            raise ValueError(
                "Tiingo needs an API token. Set TIINGO_API_KEY or pass "
                "api_key=... (free token at tiingo.com)."
            )
        years = {"3mo": 1, "6mo": 1, "1y": 2, "2y": 3}.get(period, 5)
        start = (pd.Timestamp.today() - pd.DateOffset(years=years)).date()
        url = (
            f"{self.BASE}/{ticker.lower()}/prices"
            f"?startDate={start}&format=csv&token={self.api_key}"
        )
        try:
            req = Request(url, headers={"User-Agent": "stockval/0.1"})
            with urlopen(req, timeout=20) as resp:  # noqa: S310 - fixed https host
                df = pd.read_csv(resp)
        except HTTPError as exc:
            detail = "HTTP 403 (host not in allowlist or bad token?)" if exc.code == 403 else f"HTTP {exc.code}"
            raise DataSourceUnavailable(_blocked_message(self.name, detail)) from exc
        except (URLError, OSError) as exc:
            raise DataSourceUnavailable(
                _blocked_message(self.name, str(getattr(exc, "reason", exc)))
            ) from exc

        if "date" not in df.columns:
            raise ValueError(f"Tiingo returned no usable data for '{ticker}'.")
        df = df.rename(
            columns={
                "date": "Date",
                "open": "Open",
                "high": "High",
                "low": "Low",
                "close": "Close",
                "volume": "Volume",
            }
        )
        df["Date"] = pd.to_datetime(df["Date"]).dt.tz_localize(None)
        df = df.set_index("Date")
        return self._normalize(df)


class CSVSource(DataSource):
    """OHLCV from local CSV files (``data/<TICKER>.csv``)."""

    name = "csv"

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


_SOURCES = {
    "yfinance": YFinanceSource,
    "yahoo": YFinanceSource,
    "stooq": StooqSource,
    "alphavantage": AlphaVantageSource,
    "av": AlphaVantageSource,
    "tiingo": TiingoSource,
    "csv": CSVSource,
    "local": CSVSource,
    "file": CSVSource,
}


def register_source(name: str, cls: type[DataSource]) -> None:
    """Register a custom DataSource so get_source("<name>") returns it.

    Example -- connect any provider in a few lines::

        from stockval.datasource import DataSource, register_source

        class MyBroker(DataSource):
            name = "mybroker"
            def get_history(self, ticker, period="6mo", interval="1d"):
                df = ...                      # fetch however you like
                return self._normalize(df)    # -> canonical OHLCV

        register_source("mybroker", MyBroker)
    """
    if not issubclass(cls, DataSource):
        raise TypeError("cls must subclass DataSource")
    _SOURCES[name.lower()] = cls


def list_sources() -> list[str]:
    """Names accepted by get_source()."""
    return sorted(_SOURCES)


def get_source(name: str = "csv") -> DataSource:
    """Factory: return a DataSource by name (see list_sources())."""
    cls = _SOURCES.get((name or "").lower())
    if cls is None:
        raise ValueError(
            f"Unknown data source: {name!r}. Available: {', '.join(list_sources())}."
        )
    return cls()


def get_live_with_fallback(
    ticker: str,
    providers: tuple[str, ...] = ("yfinance", "stooq"),
    period: str = "6mo",
    interval: str = "1d",
) -> tuple[pd.DataFrame, str]:
    """Try each live provider in order; return (data, provider_used).

    Raises DataSourceUnavailable only if *every* provider is unreachable.
    """
    errors = []
    for prov in providers:
        try:
            df = get_source(prov).get_history(ticker, period=period, interval=interval)
            return df, prov
        except DataSourceUnavailable as exc:
            errors.append(f"{prov}: {exc}")
    raise DataSourceUnavailable(
        "All live providers were unreachable.\n\n" + "\n\n".join(errors)
    )
