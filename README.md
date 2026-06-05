# githubTest — Technical Stock Valuation

A Python toolkit + Streamlit dashboard that scores stocks using **momentum
technical indicators** (RSI and the Stochastic oscillator) and blends them
into a single **composite BUY / HOLD / SELL signal**.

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

| Source   | Host(s) to allowlist                                   |
|----------|--------------------------------------------------------|
| yfinance | `query1.finance.yahoo.com`, `query2.finance.yahoo.com` |
| stooq    | `stooq.com`                                            |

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

# Generate offline sample data (AAPL, MSFT, TSLA)
python -m stockval.sample_data

# Launch the dashboard
streamlit run app.py
```

Pick **Local CSV (offline)** in the sidebar to run without network access,
or **Live (yfinance)** where Yahoo is reachable.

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
app.py                     Streamlit dashboard
stockval/
  datasource.py            Pluggable data layer (yfinance + stooq + CSV)
  indicators.py            RSI, Stochastic oscillator
  valuation.py             Composite score -> BUY/HOLD/SELL
  sample_data.py           Synthetic OHLCV generator for offline use
scripts/
  live_check.py            Connectivity + live-fetch preflight
data/                      Generated sample CSVs (gitignored; regenerate anytime)
tests/                     pytest suite
```

## How the composite score works

Each indicator produces a sub-score in `[-1, 1]` where **oversold reads
bullish (+)** and **overbought reads bearish (-)**:

- **RSI**: 30 → +1, 50 → 0, 70 → −1 (clamped).
- **Stochastic** (avg of %K/%D): 20 → +1, 50 → 0, 80 → −1 (clamped).

The weighted average (default 50/50) is the composite score. Thresholds:
`≥ +0.34` → **BUY**, `≤ −0.34` → **SELL**, otherwise **HOLD**. Weights and
thresholds are parameters on `evaluate()`.

## Tests

```bash
pip install pytest
python -m pytest -q
```

## Disclaimer

This is an educational technical-analysis tool, **not investment advice**.
