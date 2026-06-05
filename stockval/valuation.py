"""Composite technical valuation.

Blends momentum (RSI, Stochastic) and trend (MACD, moving-average regime)
indicators into a single score in [-1, 1] and maps it to a BUY / HOLD / SELL
signal. Positive = bullish, negative = bearish.

The score is intentionally simple and transparent so you can see exactly
why a signal fired -- each component contributes a sub-score and a reason.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from .indicators import add_indicators
from .trend import add_trend


@dataclass
class Valuation:
    score: float                     # composite, in [-1, 1]
    signal: str                      # "BUY" | "HOLD" | "SELL"
    components: dict = field(default_factory=dict)  # name -> sub-score
    reasons: list = field(default_factory=list)     # human-readable notes


def _rsi_subscore(value: float) -> tuple[float, str]:
    """Map RSI to [-1, 1]; oversold is bullish (+), overbought bearish (-)."""
    if pd.isna(value):
        return 0.0, "RSI: n/a"
    # Linear: RSI 30 -> +1 (oversold/bullish), 70 -> -1 (overbought/bearish),
    # 50 -> 0 (neutral). Clamped outside [30, 70].
    sub = max(-1.0, min(1.0, (50.0 - value) / 20.0))
    if value < 30:
        note = f"RSI {value:.1f} oversold (bullish)"
    elif value > 70:
        note = f"RSI {value:.1f} overbought (bearish)"
    else:
        note = f"RSI {value:.1f} neutral"
    return sub, note


def _stoch_subscore(k: float, d: float) -> tuple[float, str]:
    """Map Stochastic %K/%D to [-1, 1]; <20 bullish, >80 bearish."""
    if pd.isna(k) or pd.isna(d):
        return 0.0, "Stochastic: n/a"
    avg = (k + d) / 2.0
    # 20 -> +1, 80 -> -1, 50 -> 0.
    sub = max(-1.0, min(1.0, (50.0 - avg) / 30.0))
    if avg < 20:
        note = f"Stochastic {avg:.1f} oversold (bullish)"
    elif avg > 80:
        note = f"Stochastic {avg:.1f} overbought (bearish)"
    else:
        note = f"Stochastic {avg:.1f} neutral"
    return sub, note


def _trend_subscore(
    close: float, sma_long: float, macd_hist: float, ma_cross: float
) -> tuple[float, str]:
    """Map trend signals to [-1, 1]: uptrend bullish (+), downtrend bearish (-).

    Blends three views: price vs its long SMA, MACD histogram sign, and the
    moving-average cross regime (golden vs death).
    """
    parts, notes = [], []

    if not pd.isna(sma_long) and sma_long != 0:
        rel = (close - sma_long) / sma_long          # e.g. +0.05 = 5% above
        s = max(-1.0, min(1.0, rel / 0.10))          # +/-10% saturates
        parts.append(s)
        side = "above" if close >= sma_long else "below"
        notes.append(f"price {abs(rel) * 100:.1f}% {side} long SMA")

    if not pd.isna(macd_hist):
        parts.append(1.0 if macd_hist > 0 else -1.0 if macd_hist < 0 else 0.0)
        notes.append("MACD bullish" if macd_hist > 0 else "MACD bearish")

    if not pd.isna(ma_cross) and ma_cross != 0:
        parts.append(1.0 if ma_cross > 0 else -1.0)
        notes.append("golden-cross regime" if ma_cross > 0 else "death-cross regime")

    if not parts:
        return 0.0, "Trend: n/a"
    sub = sum(parts) / len(parts)
    return sub, "Trend: " + ", ".join(notes)


def evaluate(
    df: pd.DataFrame,
    rsi_weight: float = 0.3,
    stoch_weight: float = 0.3,
    trend_weight: float = 0.4,
    buy_threshold: float = 0.34,
    sell_threshold: float = -0.34,
) -> Valuation:
    """Compute the composite valuation from the latest bar of ``df``.

    ``df`` must contain OHLCV columns; momentum and trend indicators are
    computed if absent. Set ``trend_weight=0`` for a momentum-only read.
    """
    if not {"RSI", "%K", "%D"}.issubset(df.columns):
        df = add_indicators(df)
    if not {"SMA_slow", "MACD_Hist", "MA_Cross"}.issubset(df.columns):
        df = add_trend(df)

    last = df.iloc[-1]
    rsi_sub, rsi_note = _rsi_subscore(last.get("RSI"))
    stoch_sub, stoch_note = _stoch_subscore(last.get("%K"), last.get("%D"))
    trend_sub, trend_note = _trend_subscore(
        last.get("Close"),
        last.get("SMA_slow"),
        last.get("MACD_Hist"),
        last.get("MA_Cross"),
    )

    total_weight = rsi_weight + stoch_weight + trend_weight or 1.0
    score = (
        rsi_sub * rsi_weight
        + stoch_sub * stoch_weight
        + trend_sub * trend_weight
    ) / total_weight

    if score >= buy_threshold:
        signal = "BUY"
    elif score <= sell_threshold:
        signal = "SELL"
    else:
        signal = "HOLD"

    return Valuation(
        score=round(score, 4),
        signal=signal,
        components={
            "RSI": round(rsi_sub, 4),
            "Stochastic": round(stoch_sub, 4),
            "Trend": round(trend_sub, 4),
        },
        reasons=[rsi_note, stoch_note, trend_note],
    )
