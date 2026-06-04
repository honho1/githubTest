"""Composite technical valuation.

Blends the momentum indicators into a single score in [-1, 1] and maps it
to a BUY / HOLD / SELL signal. Positive = bullish (oversold, room to rise),
negative = bearish (overbought).

The score is intentionally simple and transparent so you can see exactly
why a signal fired -- each component contributes a sub-score and a reason.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from .indicators import add_indicators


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


def evaluate(
    df: pd.DataFrame,
    rsi_weight: float = 0.5,
    stoch_weight: float = 0.5,
    buy_threshold: float = 0.34,
    sell_threshold: float = -0.34,
) -> Valuation:
    """Compute the composite valuation from the latest bar of ``df``.

    ``df`` must contain OHLCV columns; indicators are computed if absent.
    """
    if not {"RSI", "%K", "%D"}.issubset(df.columns):
        df = add_indicators(df)

    last = df.iloc[-1]
    rsi_sub, rsi_note = _rsi_subscore(last.get("RSI"))
    stoch_sub, stoch_note = _stoch_subscore(last.get("%K"), last.get("%D"))

    total_weight = rsi_weight + stoch_weight or 1.0
    score = (rsi_sub * rsi_weight + stoch_sub * stoch_weight) / total_weight

    if score >= buy_threshold:
        signal = "BUY"
    elif score <= sell_threshold:
        signal = "SELL"
    else:
        signal = "HOLD"

    return Valuation(
        score=round(score, 4),
        signal=signal,
        components={"RSI": round(rsi_sub, 4), "Stochastic": round(stoch_sub, 4)},
        reasons=[rsi_note, stoch_note],
    )
