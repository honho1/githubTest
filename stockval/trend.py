"""Trend technical indicators: moving averages, MACD, and MA crossovers.

Pure functions over pandas Series/DataFrames, mirroring the style of
``indicators.py`` (momentum). Use :func:`add_trend` to append all trend
columns to an OHLCV frame.
"""

from __future__ import annotations

import pandas as pd


def sma(close: pd.Series, period: int = 50) -> pd.Series:
    """Simple moving average."""
    return close.rolling(window=period, min_periods=period).mean().rename(f"SMA{period}")


def ema(close: pd.Series, period: int = 20) -> pd.Series:
    """Exponential moving average."""
    return (
        close.ewm(span=period, adjust=False, min_periods=period)
        .mean()
        .rename(f"EMA{period}")
    )


def macd(
    close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9
) -> pd.DataFrame:
    """Moving Average Convergence Divergence.

    Returns columns ["MACD", "Signal", "Hist"]. A positive histogram
    (MACD above its signal line) is bullish momentum; negative is bearish.
    """
    fast_ema = close.ewm(span=fast, adjust=False, min_periods=fast).mean()
    slow_ema = close.ewm(span=slow, adjust=False, min_periods=slow).mean()
    macd_line = fast_ema - slow_ema
    signal_line = macd_line.ewm(span=signal, adjust=False, min_periods=signal).mean()
    return pd.DataFrame(
        {"MACD": macd_line, "Signal": signal_line, "Hist": macd_line - signal_line}
    )


def ma_cross(close: pd.Series, fast: int = 50, slow: int = 200) -> pd.Series:
    """Golden/death cross state from two SMAs.

    Returns a Series of {+1, 0, -1}: +1 when the fast SMA is above the slow
    SMA (golden-cross regime, bullish), -1 when below (death-cross regime).
    """
    fast_ma = close.rolling(fast, min_periods=fast).mean()
    slow_ma = close.rolling(slow, min_periods=slow).mean()
    state = (fast_ma > slow_ma).astype("float")
    state[fast_ma < slow_ma] = -1.0
    state[fast_ma == slow_ma] = 0.0
    # Where either MA is undefined, the regime is unknown -> NaN.
    state[fast_ma.isna() | slow_ma.isna()] = float("nan")
    return state.rename("MA_Cross")


def add_trend(
    df: pd.DataFrame,
    fast_ma: int = 50,
    slow_ma: int = 200,
    ema_period: int = 20,
    macd_fast: int = 12,
    macd_slow: int = 26,
    macd_signal: int = 9,
) -> pd.DataFrame:
    """Return a copy of ``df`` with trend columns appended.

    Adds: SMA_fast, SMA_slow, EMA, MACD, MACD_Signal, MACD_Hist, MA_Cross.
    """
    out = df.copy()
    close = out["Close"]
    out["SMA_fast"] = sma(close, fast_ma)
    out["SMA_slow"] = sma(close, slow_ma)
    out["EMA"] = ema(close, ema_period)
    m = macd(close, macd_fast, macd_slow, macd_signal)
    out["MACD"] = m["MACD"]
    out["MACD_Signal"] = m["Signal"]
    out["MACD_Hist"] = m["Hist"]
    out["MA_Cross"] = ma_cross(close, fast_ma, slow_ma)
    return out
