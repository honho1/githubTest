"""Multi-ticker screener.

Evaluate a list of tickers and return a ranked table (best composite score
first). Errors on individual tickers are captured per-row, not fatal, so one
bad symbol never sinks the whole scan.
"""

from __future__ import annotations

import pandas as pd

from .datasource import DataSource, get_source
from .indicators import add_indicators
from .trend import add_trend
from .valuation import evaluate


def _resolve(source: str | DataSource) -> DataSource:
    """Accept either a source name or a ready DataSource instance."""
    return source if isinstance(source, DataSource) else get_source(source)

# Column order of the ranked result.
COLUMNS = [
    "Ticker", "Close", "Score", "Signal",
    "RSI", "Stochastic", "Trend", "Reasons",
]


def evaluate_ticker(
    ticker: str, source: str | DataSource = "csv", period: str = "6mo", **eval_kwargs
) -> dict:
    """Evaluate one ticker; return a row dict (never raises).

    ``source`` may be a name ("csv", "yfinance", …) or a DataSource instance.
    On failure, Signal is "ERROR" and Reasons holds the message.
    """
    try:
        df = _resolve(source).get_history(ticker, period=period)
        df = add_trend(add_indicators(df))
        val = evaluate(df, **eval_kwargs)
        return {
            "Ticker": ticker.upper(),
            "Close": round(float(df["Close"].iloc[-1]), 2),
            "Score": val.score,
            "Signal": val.signal,
            "RSI": val.components["RSI"],
            "Stochastic": val.components["Stochastic"],
            "Trend": val.components["Trend"],
            "Reasons": " | ".join(val.reasons),
        }
    except Exception as exc:  # noqa: BLE001 - capture per-row, keep scanning
        msg = str(exc).splitlines()[0] if str(exc) else exc.__class__.__name__
        return {
            "Ticker": ticker.upper(), "Close": None, "Score": None,
            "Signal": "ERROR", "RSI": None, "Stochastic": None,
            "Trend": None, "Reasons": msg,
        }


def scan(
    tickers: list[str],
    source: str | DataSource = "csv",
    period: str = "6mo",
    **eval_kwargs,
) -> pd.DataFrame:
    """Scan ``tickers`` and return a DataFrame ranked by Score (desc).

    ``source`` may be a name or a DataSource instance. Rows that failed
    (Signal == "ERROR") sort to the bottom.
    """
    resolved = _resolve(source)  # resolve once, reuse across tickers
    rows = [evaluate_ticker(t, source=resolved, period=period, **eval_kwargs) for t in tickers]
    df = pd.DataFrame(rows, columns=COLUMNS)
    return df.sort_values(
        "Score", ascending=False, na_position="last"
    ).reset_index(drop=True)


def top_signals(df: pd.DataFrame, signal: str = "BUY") -> pd.DataFrame:
    """Filter a scan result to a single signal, keeping rank order."""
    return df[df["Signal"] == signal].reset_index(drop=True)
