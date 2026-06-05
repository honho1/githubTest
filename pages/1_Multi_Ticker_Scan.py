"""Multi-ticker scan page: rank a watchlist by composite signal."""

from __future__ import annotations

import streamlit as st

from stockval.datasource import CSVSource, check_connectivity
from stockval.screener import scan

st.set_page_config(page_title="Multi-Ticker Scan", layout="wide")
st.title("🔎 Multi-Ticker Scan")
st.caption("Rank a watchlist by the composite momentum + trend signal.")

with st.sidebar:
    st.header("Scan settings")
    source_label = st.radio("Data source", ["Local CSV (offline)", "Live (yfinance)"])
    if source_label.startswith("Local"):
        source = "csv"
        available = CSVSource().available_tickers()
        tickers = st.multiselect("Tickers", available, default=available)
        period = "max"
    else:
        source = "yfinance"
        ok, _ = check_connectivity("yfinance")
        st.caption("✓ host reachable" if ok else "⚠ host blocked here")
        raw = st.text_input("Tickers (comma-separated)", "AAPL, MSFT, NVDA, TSLA, AMD")
        tickers = [t.strip().upper() for t in raw.split(",") if t.strip()]
        period = st.selectbox("Period", ["3mo", "6mo", "1y", "2y"], index=1)
    only = st.selectbox("Show", ["All", "BUY only", "SELL only"])
    run = st.button("Run scan", type="primary")

if not run:
    st.info("Pick your tickers in the sidebar, then **Run scan**.")
    st.stop()

if not tickers:
    st.warning("No tickers selected.")
    st.stop()

with st.spinner(f"Scanning {len(tickers)} tickers…"):
    df = scan(tickers, source=source, period=period)

if only == "BUY only":
    df = df[df["Signal"] == "BUY"].reset_index(drop=True)
elif only == "SELL only":
    df = df[df["Signal"] == "SELL"].reset_index(drop=True)

# ---- Summary tiles ----------------------------------------------------------
c1, c2, c3, c4 = st.columns(4)
c1.metric("Scanned", len(df))
c2.metric("BUY", int((df["Signal"] == "BUY").sum()))
c3.metric("SELL", int((df["Signal"] == "SELL").sum()))
c4.metric("Errors", int((df["Signal"] == "ERROR").sum()))

# ---- Ranked table (color-coded by signal) -----------------------------------
def _color_signal(val):
    return {
        "BUY": "background-color: #16a34a; color: white",
        "SELL": "background-color: #dc2626; color: white",
        "HOLD": "background-color: #6b7280; color: white",
        "ERROR": "background-color: #f59e0b; color: black",
    }.get(val, "")

styled = (
    df.style
    .map(_color_signal, subset=["Signal"])
    .background_gradient(cmap="RdYlGn", subset=["Score"], vmin=-1, vmax=1)
    .format({"Close": "{:.2f}", "Score": "{:+.2f}",
             "RSI": "{:+.2f}", "Stochastic": "{:+.2f}", "Trend": "{:+.2f}"},
            na_rep="—")
)
st.dataframe(styled, use_container_width=True, hide_index=True)

# ---- Score bar chart --------------------------------------------------------
chart_df = df.dropna(subset=["Score"]).set_index("Ticker")[["Score"]]
if not chart_df.empty:
    st.bar_chart(chart_df, horizontal=True)
