# githubTest — Technical Stock Valuation

A Python toolkit + Streamlit dashboard that scores stocks using **momentum
technical indicators** (RSI and the Stochastic oscillator) and blends them
into a single **composite BUY / HOLD / SELL signal**.

It uses a **pluggable data layer**, so the same code runs against live Yahoo
Finance data *or* local CSV files:

- **Live (`yfinance`)** — works on your machine or any environment whose
  network policy allowlists `query*.finance.yahoo.com`.
- **Local CSV** — works everywhere, including sandboxed environments where
  Yahoo is blocked. Sample data is generated for you.

> Note: in the Claude Code web sandbox, Yahoo Finance is blocked by the
> network policy (`403: Host not in allowlist`), so use the CSV source there.
> See https://code.claude.com/docs/en/claude-code-on-the-web for network
> policy configuration.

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
from stockval.datasource import get_source
from stockval.indicators import add_indicators
from stockval.valuation import evaluate

df = get_source("csv").get_history("AAPL")     # or get_source("yfinance")
df = add_indicators(df)
result = evaluate(df)
print(result.signal, result.score, result.reasons)
```

## Project layout

```
app.py                     Streamlit dashboard
stockval/
  datasource.py            Pluggable data layer (yfinance + CSV)
  indicators.py            RSI, Stochastic oscillator
  valuation.py             Composite score -> BUY/HOLD/SELL
  sample_data.py           Synthetic OHLCV generator for offline use
data/                      Generated sample CSVs (gitignored content optional)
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
