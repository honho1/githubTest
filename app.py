"""Streamlit dashboard for technical stock valuation.

Run with:
    streamlit run app.py

Data source is selectable in the sidebar:
- "Local CSV (offline)" works everywhere, including sandboxed environments.
- "Live (yfinance)" works where the network policy allows Yahoo Finance.
"""

from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from stockval.datasource import CSVSource, get_source
from stockval.indicators import add_indicators
from stockval.valuation import evaluate

st.set_page_config(page_title="Technical Stock Valuation", layout="wide")
st.title("📈 Technical Stock Valuation")
st.caption("Momentum (RSI + Stochastic) with a composite buy/hold/sell signal.")

# ---- Sidebar controls -------------------------------------------------------
with st.sidebar:
    st.header("Settings")
    source_label = st.radio(
        "Data source",
        ["Local CSV (offline)", "Live (yfinance)"],
        help="Yahoo Finance may be blocked by your environment's network policy.",
    )
    source_name = "csv" if source_label.startswith("Local") else "yfinance"

    if source_name == "csv":
        available = CSVSource().available_tickers()
        ticker = st.selectbox("Ticker", available or ["(no CSVs found)"])
        period = "max"
    else:
        ticker = st.text_input("Ticker", value="AAPL").upper().strip()
        period = st.selectbox("Period", ["3mo", "6mo", "1y", "2y"], index=2)

    rsi_period = st.slider("RSI period", 5, 30, 14)
    k_period = st.slider("Stochastic %K period", 5, 30, 14)
    d_period = st.slider("Stochastic %D period", 2, 10, 3)

# ---- Load data --------------------------------------------------------------
try:
    source = get_source(source_name)
    raw = source.get_history(ticker, period=period)
    df = add_indicators(raw, rsi_period=rsi_period, k_period=k_period, d_period=d_period)
except Exception as exc:  # noqa: BLE001 - surface any data error to the user
    st.error(f"Could not load data for '{ticker}': {exc}")
    st.stop()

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
    rows=3,
    cols=1,
    shared_xaxes=True,
    row_heights=[0.5, 0.25, 0.25],
    vertical_spacing=0.04,
    subplot_titles=("Price", "RSI", "Stochastic"),
)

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

fig.add_trace(go.Scatter(x=df.index, y=df["RSI"], name="RSI"), row=2, col=1)
fig.add_hline(y=70, line_dash="dash", line_color="red", row=2, col=1)
fig.add_hline(y=30, line_dash="dash", line_color="green", row=2, col=1)

fig.add_trace(go.Scatter(x=df.index, y=df["%K"], name="%K"), row=3, col=1)
fig.add_trace(go.Scatter(x=df.index, y=df["%D"], name="%D"), row=3, col=1)
fig.add_hline(y=80, line_dash="dash", line_color="red", row=3, col=1)
fig.add_hline(y=20, line_dash="dash", line_color="green", row=3, col=1)

fig.update_layout(height=750, xaxis_rangeslider_visible=False, showlegend=True)
st.plotly_chart(fig, use_container_width=True)

with st.expander("Raw data (last 20 rows)"):
    st.dataframe(df.tail(20))
