# githubTest — Technical Stock Valuation

A Python toolkit + Streamlit dashboard that scores stocks using **momentum**
(RSI, Stochastic) and **trend** (moving averages, MACD, golden/death cross)
technical indicators, blending them into a single **composite
BUY / HOLD / SELL signal**.

It uses a **pluggable data layer**, so the same code runs against live market
data *or* local CSV files:

- **Live** — `yfinance` (Yahoo) with an automatic **Stooq** fallback (no API
  key). Works on your machine or any environment whose network policy
  allowlists a finance host.
- **Local CSV** — works everywhere, including sandboxed environments where
  outbound finance hosts are blocked. Sample data is generated for you.

### Live data & network allowlists

Managed/web environments often enforce a strict outbound allowlist. If the
data host isn't allowlisted you'll see `403: Host not in allowlist` — this is
the environment's network policy, **not a bug**. To use live data, allowlist
the relevant host(s) on the environment:

| Source         | Host(s) to allowlist                                   | API key env var        |
|----------------|--------------------------------------------------------|------------------------|
| `yfinance`     | `query1.finance.yahoo.com`, `query2.finance.yahoo.com` | — (none)               |
| `stooq`        | `stooq.com`                                            | — (none)               |
| `alphavantage` | `www.alphavantage.co`                                  | `ALPHAVANTAGE_API_KEY` |
| `tiingo`       | `api.tiingo.com`                                       | `TIINGO_API_KEY`       |

`get_source("yfinance" | "stooq" | "alphavantage" | "tiingo" | "csv")` returns
the matching backend; `get_live_with_fallback()` tries Yahoo then Stooq.

**Connect your own source** in a few lines — subclass `DataSource`, return a
canonical OHLCV frame via `self._normalize(...)`, and register it:

```python
from stockval.datasource import DataSource, register_source

class MyBroker(DataSource):
    name = "mybroker"
    def get_history(self, ticker, period="6mo", interval="1d"):
        df = ...                       # fetch from your broker/DB/API
        return self._normalize(df)     # -> Open/High/Low/Close/Volume

register_source("mybroker", MyBroker)
# now usable everywhere: get_source("mybroker")
```

Verify connectivity at any time:

```bash
python -m scripts.live_check          # probes + fetches AAPL from each live source
python -m scripts.live_check MSFT 3mo # custom ticker / period
```

It exits 0 if at least one live source returns data, else 1. See
https://code.claude.com/docs/en/claude-code-on-the-web for network policy
configuration.

## Quick start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Generate offline sample data (8 sample tickers)
python -m stockval.sample_data

# Launch the dashboard (Home = single ticker, "Multi-Ticker Scan" page = screener)
streamlit run app.py
```

Pick **Local CSV (offline)** in the sidebar to run without network access,
or **Live (yfinance)** where Yahoo is reachable.

## Multi-ticker screener

Rank a whole watchlist by the composite signal — from the **Multi-Ticker
Scan** page in the dashboard, or the CLI:

```bash
python -m scripts.scan AAPL MSFT NVDA TSLA      # explicit tickers
python -m scripts.scan                          # CSV: scan all local tickers
python -m scripts.scan --source yfinance --only BUY NVDA AMD
```

Or in code (accepts a source name or a DataSource instance):

```python
from stockval.screener import scan, top_signals
df = scan(["AAPL", "MSFT", "NVDA"], source="csv")  # ranked DataFrame, best first
buys = top_signals(df, "BUY")
```

A bad symbol never sinks the scan — failures become an `ERROR` row sorted to
the bottom.

## Use it as a library

```python
from stockval.datasource import get_source, get_live_with_fallback
from stockval.indicators import add_indicators
from stockval.valuation import evaluate

# Offline CSV...
df = get_source("csv").get_history("AAPL")
# ...or live, trying Yahoo then Stooq automatically:
# df, provider = get_live_with_fallback("AAPL", period="6mo")

df = add_indicators(df)
result = evaluate(df)
print(result.signal, result.score, result.reasons)
```

## Project layout

```
app.py                     Streamlit dashboard (single-ticker home)
pages/
  1_Multi_Ticker_Scan.py   Dashboard screener page (ranked watchlist)
stockval/
  datasource.py            Pluggable data layer (yfinance, stooq, alphavantage, tiingo, CSV)
  indicators.py            Momentum: RSI, Stochastic oscillator
  trend.py                 Trend: SMA, EMA, MACD, golden/death cross
  valuation.py             Composite score -> BUY/HOLD/SELL
  screener.py              Multi-ticker scan + ranking
  sample_data.py           Synthetic OHLCV generator for offline use
scripts/
  live_check.py            Connectivity + live-fetch preflight
  scan.py                  CLI multi-ticker screener
data/                      Generated sample CSVs (gitignored; regenerate anytime)
tests/                     pytest suite
```

## How the composite score works

Each component produces a sub-score in `[-1, 1]` (bullish positive, bearish
negative):

- **RSI** (momentum): 30 → +1, 50 → 0, 70 → −1 (clamped).
- **Stochastic** (momentum, avg of %K/%D): 20 → +1, 50 → 0, 80 → −1 (clamped).
- **Trend**: average of three views — price vs long SMA (±10% saturates),
  MACD histogram sign, and the moving-average cross regime (golden +1 /
  death −1).

The weighted average is the composite score (default weights RSI 0.3,
Stochastic 0.3, Trend 0.4). Thresholds: `≥ +0.34` → **BUY**, `≤ −0.34` →
**SELL**, otherwise **HOLD**. Weights and thresholds are parameters on
`evaluate()` — e.g. `evaluate(df, trend_weight=0)` for a momentum-only read.

## Tests

```bash
pip install pytest
python -m pytest -q
```

## Disclaimer

This is an educational technical-analysis tool, **not investment advice**.
