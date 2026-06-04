"""Momentum technical indicators: RSI and the Stochastic oscillator.

All functions are pure: they take pandas Series/DataFrames and return new
ones, leaving the input untouched.
"""

from __future__ import annotations

import pandas as pd


def rsi(close: pd.Series, period: int = 14) -> pd.Series:
    """Relative Strength Index using Wilder's smoothing.

    Returns values in [0, 100]. >70 is conventionally overbought,
    <30 oversold. The first ``period`` values are NaN.
    """
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)

    # Wilder's smoothing == EWM with alpha = 1/period.
    avg_gain = gain.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()

    rs = avg_gain / avg_loss
    out = 100.0 - (100.0 / (1.0 + rs))
    # When there are no losses, RS is +inf -> RSI = 100 (handled by formula),
    # but a flat series gives 0/0 -> NaN; treat that neutral middle as 50.
    out = out.where(~((avg_gain == 0) & (avg_loss == 0)), 50.0)
    return out.rename("RSI")


def stochastic(
    high: pd.Series,
    low: pd.Series,
    close: pd.Series,
    k_period: int = 14,
    d_period: int = 3,
) -> pd.DataFrame:
    """Stochastic oscillator (%K and %D).

    %K = 100 * (close - lowest_low) / (highest_high - lowest_low)
    %D = ``d_period`` simple moving average of %K.

    >80 is conventionally overbought, <20 oversold.
    Returns a DataFrame with columns ["%K", "%D"].
    """
    lowest_low = low.rolling(window=k_period, min_periods=k_period).min()
    highest_high = high.rolling(window=k_period, min_periods=k_period).max()

    rng = highest_high - lowest_low
    percent_k = 100.0 * (close - lowest_low) / rng
    # Flat range over the window -> divide-by-zero; mid value (50) is neutral.
    percent_k = percent_k.where(rng != 0, 50.0)
    percent_d = percent_k.rolling(window=d_period, min_periods=d_period).mean()

    return pd.DataFrame({"%K": percent_k, "%D": percent_d})


def add_indicators(
    df: pd.DataFrame,
    rsi_period: int = 14,
    k_period: int = 14,
    d_period: int = 3,
) -> pd.DataFrame:
    """Return a copy of ``df`` with RSI, %K and %D columns appended."""
    out = df.copy()
    out["RSI"] = rsi(out["Close"], period=rsi_period)
    stoch = stochastic(out["High"], out["Low"], out["Close"], k_period, d_period)
    out["%K"] = stoch["%K"]
    out["%D"] = stoch["%D"]
    return out
