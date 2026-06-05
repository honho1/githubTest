"""Tests for indicators, valuation, and the data layer."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from stockval.datasource import (
    CSVSource,
    StooqSource,
    YFinanceSource,
    get_source,
)
from stockval.indicators import add_indicators, rsi, stochastic
from stockval.sample_data import generate_ohlcv
from stockval.valuation import evaluate


@pytest.fixture
def prices():
    return generate_ohlcv("TEST", days=200, start_price=100.0, seed=42)


def test_rsi_bounds(prices):
    r = rsi(prices["Close"], period=14).dropna()
    assert len(r) > 0
    assert (r >= 0).all() and (r <= 100).all()


def test_rsi_monotonic_rising_series():
    # A strictly increasing series has no losses -> RSI should be 100.
    close = pd.Series(np.arange(1, 50, dtype=float))
    r = rsi(close, period=14).dropna()
    assert (r > 99).all()


def test_rsi_monotonic_falling_series():
    close = pd.Series(np.arange(50, 1, -1, dtype=float))
    r = rsi(close, period=14).dropna()
    assert (r < 1).all()


def test_stochastic_bounds(prices):
    stoch = stochastic(prices["High"], prices["Low"], prices["Close"])
    k = stoch["%K"].dropna()
    assert (k >= 0).all() and (k <= 100).all()


def test_add_indicators_columns(prices):
    out = add_indicators(prices)
    for col in ["RSI", "%K", "%D"]:
        assert col in out.columns


def test_evaluate_signal_values(prices):
    val = evaluate(prices)
    assert val.signal in {"BUY", "HOLD", "SELL"}
    assert -1.0 <= val.score <= 1.0
    assert set(val.components) == {"RSI", "Stochastic"}


def test_evaluate_oversold_is_bullish():
    # Build a sharply falling series -> oversold -> should not say SELL.
    n = 60
    idx = pd.bdate_range(end=pd.Timestamp.today(), periods=n)
    close = np.linspace(200, 100, n)
    df = pd.DataFrame(
        {
            "Open": close,
            "High": close + 1,
            "Low": close - 1,
            "Close": close,
            "Volume": 1_000_000,
        },
        index=idx,
    )
    val = evaluate(df)
    assert val.score > 0  # oversold momentum reads bullish
    assert val.signal in {"BUY", "HOLD"}


def test_get_source_registry():
    assert isinstance(get_source("yfinance"), YFinanceSource)
    assert isinstance(get_source("yahoo"), YFinanceSource)
    assert isinstance(get_source("stooq"), StooqSource)
    assert isinstance(get_source("csv"), CSVSource)
    with pytest.raises(ValueError):
        get_source("bogus")
