"""Streamlit dashboard for technical stock valuation.

Run with:
    streamlit run app.py

Data source is selectable in the sidebar:
- "Local CSV (offline)" works everywhere, including sandboxed environments.
- "Live (auto)" tries Yahoo then Stooq, wherever a finance host is reachable.
"""

from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from stockval.datasource import (
    CSVSource,
    DataSourceUnavailable,
    check_connectivity,
    get_live_with_fallback,
    get_source,
)
from stockval.indicators import add_indicators
from stockval.trend import add_trend
from stockval.valuation import evaluate


@st.cache_data(ttl=900, show_spinner=False)
def load_csv(ticker: str):
    return get_source("csv").get_history(ticker)


@st.cache_data(ttl=900, show_spinner="Fetching live data…")
def load_live(ticker: str, period: str):
    return get_live_with_fallback(ticker, period=period)  # (df, provider)

st.set_page_config(page_title="Technical Stock Valuation", layout="wide")
st.title("📈 Technical Stock Valuation")
st.caption("Momentum (RSI, Stochastic) + trend (MACD, moving averages) with a "
           "composite buy/hold/sell signal.")

# ---- Sidebar controls -------------------------------------------------------
with st.sidebar:
    st.header("Settings")
    source_label = st.radio(
        "Data source",
        ["Live (auto)", "Local CSV (offline)"],
        help="Live tries Yahoo then Stooq; it may be blocked by your "
        "environment's network policy, in which case use CSV.",
    )
    live = source_label.startswith("Live")

    if live:
        ticker = st.text_input("Ticker", value="AAPL").upper().strip()
        period = st.selectbox("Period", ["3mo", "6mo", "1y", "2y"], index=2)
        ok, msg = check_connectivity("yfinance")
        ok2, _ = check_connectivity("stooq")
        if ok or ok2:
            st.success("Live data host reachable ✓")
        else:
            st.warning("No live finance host reachable from here — see error below.")
    else:
        available = CSVSource().available_tickers()
        ticker = st.selectbox("Ticker", available or ["(no CSVs found)"])
        period = "max"

    rsi_period = st.slider("RSI period", 5, 30, 14)
    k_period = st.slider("Stochastic %K period", 5, 30, 14)
    d_period = st.slider("Stochastic %D period", 2, 10, 3)
    st.divider()
    fast_ma = st.slider("Fast SMA (trend)", 10, 100, 50)
    slow_ma = st.slider("Slow SMA (trend)", 50, 250, 200)

# ---- Load data --------------------------------------------------------------
provider_used = "csv"
try:
    if live:
        raw, provider_used = load_live(ticker, period)
    else:
        raw = load_csv(ticker)
    df = add_indicators(raw, rsi_period=rsi_period, k_period=k_period, d_period=d_period)
    df = add_trend(df, fast_ma=fast_ma, slow_ma=slow_ma)
except DataSourceUnavailable as exc:
    st.error("Live data is unavailable in this environment.")
    st.code(str(exc))
    st.info("Switch to **Local CSV (offline)** in the sidebar to keep working.")
    st.stop()
except Exception as exc:  # noqa: BLE001 - surface any other data error
    st.error(f"Could not load data for '{ticker}': {exc}")
    st.stop()

st.caption(f"Data source: **{provider_used}** · {len(df)} bars")

# ---- Valuation headline -----------------------------------------------------
val = evaluate(df)
color = {"BUY": "green", "HOLD": "gray", "SELL": "red"}[val.signal]

c1, c2, c3 = st.columns(3)
c1.metric("Latest close", f"{df['Close'].iloc[-1]:,.2f}")
c2.metric("Composite score", f"{val.score:+.2f}", help="Range -1 (bearish) to +1 (bullish)")
c3.markdown(f"### Signal: :{color}[{val.signal}]")

with st.expander("Why this signal?", expanded=True):
    for reason in val.reasons:
        st.write("•", reason)
    st.write("Component scores:", val.components)

# ---- Price chart ------------------------------------------------------------
fig = make_subplots(
    rows=4,
    cols=1,
    shared_xaxes=True,
    row_heights=[0.42, 0.20, 0.19, 0.19],
    vertical_spacing=0.035,
    subplot_titles=("Price + Moving Averages", "MACD", "RSI", "Stochastic"),
)

# Row 1: candlesticks with SMA/EMA trend overlays.
fig.add_trace(
    go.Candlestick(
        x=df.index,
        open=df["Open"],
        high=df["High"],
        low=df["Low"],
        close=df["Close"],
        name="Price",
    ),
    row=1,
    col=1,
)
fig.add_trace(go.Scatter(x=df.index, y=df["SMA_fast"], name=f"SMA{fast_ma}",
                         line=dict(color="#1f77b4", width=1)), row=1, col=1)
fig.add_trace(go.Scatter(x=df.index, y=df["SMA_slow"], name=f"SMA{slow_ma}",
                         line=dict(color="#d62728", width=1)), row=1, col=1)
fig.add_trace(go.Scatter(x=df.index, y=df["EMA"], name="EMA20",
                         line=dict(color="#ff7f0e", width=1, dash="dot")), row=1, col=1)

# Row 2: MACD line, signal, and histogram.
fig.add_trace(go.Bar(x=df.index, y=df["MACD_Hist"], name="Hist",
                     marker_color="#9aa0a6"), row=2, col=1)
fig.add_trace(go.Scatter(x=df.index, y=df["MACD"], name="MACD",
                         line=dict(color="#1f77b4")), row=2, col=1)
fig.add_trace(go.Scatter(x=df.index, y=df["MACD_Signal"], name="Signal",
                         line=dict(color="#ff7f0e")), row=2, col=1)

# Row 3: RSI.
fig.add_trace(go.Scatter(x=df.index, y=df["RSI"], name="RSI",
                         line=dict(color="#7b3ff2")), row=3, col=1)
fig.add_hline(y=70, line_dash="dash", line_color="red", row=3, col=1)
fig.add_hline(y=30, line_dash="dash", line_color="green", row=3, col=1)

# Row 4: Stochastic.
fig.add_trace(go.Scatter(x=df.index, y=df["%K"], name="%K"), row=4, col=1)
fig.add_trace(go.Scatter(x=df.index, y=df["%D"], name="%D"), row=4, col=1)
fig.add_hline(y=80, line_dash="dash", line_color="red", row=4, col=1)
fig.add_hline(y=20, line_dash="dash", line_color="green", row=4, col=1)

fig.update_layout(height=900, xaxis_rangeslider_visible=False, showlegend=True)
st.plotly_chart(fig, use_container_width=True)

with st.expander("Raw data (last 20 rows)"):
    st.dataframe(df.tail(20))
