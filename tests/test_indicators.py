"""Tests for indicators, valuation, and the data layer."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from stockval.datasource import (
    AlphaVantageSource,
    CSVSource,
    DataSource,
    StooqSource,
    TiingoSource,
    YFinanceSource,
    get_source,
    list_sources,
    register_source,
)
from stockval.indicators import add_indicators, rsi, stochastic
from stockval.sample_data import generate_ohlcv
from stockval.screener import scan
from stockval.trend import add_trend, ema, ma_cross, macd, sma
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
    assert set(val.components) == {"RSI", "Stochastic", "Trend"}


def _falling_df(n=60):
    idx = pd.bdate_range(end=pd.Timestamp.today(), periods=n)
    close = np.linspace(200, 100, n)
    return pd.DataFrame(
        {"Open": close, "High": close + 1, "Low": close - 1,
         "Close": close, "Volume": 1_000_000},
        index=idx,
    )


def test_evaluate_oversold_is_bullish_momentum_only():
    # Isolate momentum (trend_weight=0): a falling series is oversold -> bullish.
    val = evaluate(_falling_df(), trend_weight=0)
    assert val.score > 0
    assert val.signal in {"BUY", "HOLD"}


def test_evaluate_trend_pulls_falling_series_bearish():
    # With trend included, a sustained downtrend should not read bullish.
    val = evaluate(_falling_df())
    assert val.components["Trend"] < 0
    assert val.score < evaluate(_falling_df(), trend_weight=0).score


# ---- Trend indicators -------------------------------------------------------

def test_sma_ema_basic():
    close = pd.Series(np.arange(1, 101, dtype=float))
    assert sma(close, 10).dropna().iloc[-1] == pytest.approx(95.5)
    assert not ema(close, 10).dropna().empty


def test_macd_columns_and_sign(prices):
    m = macd(prices["Close"])
    assert list(m.columns) == ["MACD", "Signal", "Hist"]
    # Hist == MACD - Signal by construction.
    diff = (m["MACD"] - m["Signal"] - m["Hist"]).dropna().abs().max()
    assert diff < 1e-9


def test_ma_cross_values():
    rising = pd.Series(np.arange(1, 60, dtype=float))
    cross = ma_cross(rising, fast=5, slow=20).dropna()
    assert set(cross.unique()).issubset({-1.0, 0.0, 1.0})
    assert cross.iloc[-1] == 1.0  # rising -> fast above slow -> golden regime


def test_add_trend_columns(prices):
    out = add_trend(prices, fast_ma=20, slow_ma=50)
    for col in ["SMA_fast", "SMA_slow", "EMA", "MACD", "MACD_Signal",
                "MACD_Hist", "MA_Cross"]:
        assert col in out.columns


# ---- Data source registry ---------------------------------------------------

def test_get_source_registry():
    assert isinstance(get_source("yfinance"), YFinanceSource)
    assert isinstance(get_source("yahoo"), YFinanceSource)
    assert isinstance(get_source("stooq"), StooqSource)
    assert isinstance(get_source("alphavantage"), AlphaVantageSource)
    assert isinstance(get_source("tiingo"), TiingoSource)
    assert isinstance(get_source("csv"), CSVSource)
    with pytest.raises(ValueError):
        get_source("bogus")


# ---- Screener ---------------------------------------------------------------

def test_scan_ranks_and_handles_errors(tmp_path):
    # Build an isolated CSV data dir (no pollution of the repo's data/).
    from stockval.datasource import CSVSource

    for tkr, price in {"AAA": 100.0, "BBB": 50.0}.items():
        generate_ohlcv(tkr, days=260, start_price=price).to_csv(tmp_path / f"{tkr}.csv")

    src = CSVSource(data_dir=str(tmp_path))
    df = scan(["AAA", "BBB", "ZZZ_MISSING"], source=src)
    assert list(df.columns) == [
        "Ticker", "Close", "Score", "Signal",
        "RSI", "Stochastic", "Trend", "Reasons",
    ]
    # Scores are sorted descending, NaN (error row) last.
    assert df.iloc[-1]["Signal"] == "ERROR"
    valid = df[df["Signal"] != "ERROR"]["Score"].tolist()
    assert valid == sorted(valid, reverse=True)
    assert {"AAA", "BBB", "ZZZ_MISSING"} == set(df["Ticker"])


def test_register_custom_source():
    class DummySource(DataSource):
        name = "dummy"

        def get_history(self, ticker, period="6mo", interval="1d"):
            raise NotImplementedError

    register_source("dummy", DummySource)
    assert "dummy" in list_sources()
    assert isinstance(get_source("dummy"), DummySource)
    with pytest.raises(TypeError):
        register_source("bad", str)
