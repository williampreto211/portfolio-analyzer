# Portfolio Analyzer

A local-first portfolio analytics dashboard built with **Python, Streamlit, pandas and yfinance**.
Load your holdings from a CSV and it computes technical indicators, risk metrics, a historical
crash stress test (2008 and others), a market "danger" index, and a weekly report: all on your
own machine, with no account and no data sent anywhere.

> Ships with a made-up `sample_portfolio.csv` so it runs out of the box.

## Features

**Technical indicators & signals**
- RSI, 20/50/200-day moving averages, MACD, Bollinger Bands, distance from SMA200, 52-week range
- A rule-based **conviction score** per holding (−50…+50 → STRONG SELL … STRONG BUY), with the
  bullish/bearish reasons behind it and suggested sell zones / trailing stops
- **Walk-forward backtest** of the signals on 47 broad-market tickers (no look-ahead), including a
  calibrated **drop-risk** gauge: P(≥10% fall within 60 days) by risk band

**Risk metrics**
- Annualised volatility, max drawdown, historical & parametric **VaR / CVaR**, beta, rolling Sharpe
- **Correlation clustering** (scipy hierarchical clustering) to find holdings that move as one bet,
  and **risk contribution** per holding (share of total portfolio variance)
- Concentration (Herfindahl), sector / region / currency exposure vs the TSX

**Stress test**
- Replays today's holdings through **2008 GFC**, Dot-com bust, 2020 COVID crash, 2022 bear market,
  Q4 2018 and Aug 2024, using each ticker's real peak-to-trough path (sector proxies when a
  ticker didn't exist yet)

**Market Danger Index**
- 0–100 composite of yield curve, credit spreads, financials, breadth, volatility and more,
  plus a similarity score to the Oct 2007 market top, with historical hit rates

**Weekly report & insights**
- HTML weekly report (optionally emailed), an Insights page that ranks plain-English findings
  with the evidence behind each, and a per-holding deep dive

**Engineering**
- Stale-while-revalidate caching + a background warmer thread → pages render in ~0.2–0.6 s
- Parallel data fetching, Yahoo rate-limit backoff, disk-persisted price history
- CSV import (Wealthsimple holdings reports or any `ticker,shares,avg_cost` file) with a diff preview and undo
- 28 pytest tests, GitHub Actions CI on Python 3.10–3.12

## Quick start

```bash
git clone https://github.com/williampreto211/portfolio-analyzer.git
cd portfolio-analyzer
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

Open http://localhost:8501. With no data of your own yet, the app shows `sample_portfolio.csv`.

**Use your own holdings:** open **📤 Upload Holdings** in the sidebar and drop in a CSV like:

```csv
ticker,shares,avg_cost,currency
AAPL,20,150.00,USD
RY.TO,20,130.00,CAD
```

Your holdings, cash, snapshots and reports are saved under `private/`, which is git-ignored.
Optional API keys (AI commentary, Telegram, email, webhooks) go in `.env`: copy `.env.example`.

**Regenerate the sample output below:**

```bash
python examples/sample_report.py
```

**Run the tests:**

```bash
pytest -q
```

## Sample output

From `sample_portfolio.csv` (10 made-up positions). Full weekly report:
[`docs/sample_weekly_report.html`](docs/sample_weekly_report.html).

_Generated 2026-12-11 from `sample_portfolio.csv` (live Yahoo Finance prices; numbers change daily)._

**Holdings**

| Ticker | Shares | Price | Value CAD | Gain % | Weight % |
|---|---|---|---|---|---|
| AAPL | 20.0 | 338.6 | 9,740.9 | 125.8 | 18.5 |
| MSFT | 10.0 | 439.9 | 6,326.8 | 46.6 | 12.0 |
| NVDA | 25.0 | 127.5 | 4,585.3 | 27.5 | 8.7 |
| AMZN | 15.0 | 252.4 | 5,444.8 | 80.3 | 10.3 |
| JPM | 10.0 | 302.9 | 4,356.3 | 89.3 | 8.3 |
| JNJ | 10.0 | 258.5 | 3,717.5 | 66.8 | 7.0 |
| XOM | 20.0 | 152.5 | 4,387.7 | 45.3 | 8.3 |
| RY.TO | 20.0 | 262.4 | 5,247.2 | 101.8 | 9.9 |
| ENB.TO | 50.0 | 67.2 | 3,360.5 | 34.4 | 6.4 |
| XIC.TO | 100.0 | 55.6 | 5,560.0 | 68.5 | 10.5 |

Total value: **$52,727 CAD**

**Technical indicators & signals**

| Ticker | Verdict | Score | RSI | vs SMA200 % | Drop risk | Top reason |
|---|---|---|---|---|---|---|
| ENB.TO | TRIM | -13 | 46.0 | -4.9 | 45 | Price below SMA200 (long-term downtrend) |
| NVDA | HOLD | -1 | 33.0 | -36.1 | 95 | Price below SMA200 (long-term downtrend) |
| MSFT | HOLD | 6 | 32.0 | -1.6 | 50 | RSI 32 — oversold in downtrend, wait for a bounce to sell |
| AAPL | ADD | 12 | 41.0 | 9.8 | 0 | Price above SMA200 (long-term uptrend) |
| AMZN | ADD | 12 | 47.0 | 1.5 | 15 | Price above SMA200 (long-term uptrend) |
| JPM | SELL ON BOUNCE | 14 | 30.0 | -6.4 | 25 | Washed out -6% vs SMA200 — bottom 5% of its range |
| RY.TO | SELL ON BOUNCE | 14 | 36.0 | -1.7 | 25 | Washed out -2% vs SMA200 — bottom 5% of its range |
| XOM | SELL ON BOUNCE | 19 | 31.0 | -2.1 | 25 | Washed out -2% vs SMA200 — bottom 5% of its range |
| JNJ | STRONG BUY | 20 | 39.0 | 3.3 | 0 | Pulled back to +3% over SMA200 — smallest cushion in 2 years |
| XIC.TO | STRONG BUY | 20 | 45.0 | 0.3 | 10 | Pulled back to +0% over SMA200 — smallest cushion in 2 years |

**Risk metrics (1 year)**

| Metric | Value |
|---|---|
| Annualised volatility | 13.4% |
| Max drawdown | -11.9% |
| 1-day VaR (95%) | 1.26% ($666) |
| Beta vs S&P 500 | 0.93 |
| Diversification score | 45/100 |
| Market Danger Index | 35/100 (Moderate) |

**Historical stress test** (today's holdings replayed through past crashes)

| Scenario | Window | Portfolio Δ % | Portfolio P&L | Proxied Names |
|---|---|---|---|---|
| 2008 GFC | 2007-10-09 → 2009-03-09 | -43.6 | -22,979.0 | 0 |
| 2020 COVID Crash | 2020-02-19 → 2020-03-23 | -29.9 | -15,756.0 | 0 |
| Dot-com Bust | 2000-03-24 → 2002-10-09 | -29.4 | -15,477.0 | 0 |
| 2018 Q4 Selloff | 2018-09-20 → 2018-12-24 | -21.6 | -11,369.0 | 0 |
| 2022 Bear Market | 2022-01-03 → 2022-10-12 | -17.3 | -9,141.0 | 0 |
| Aug 2024 Yen Carry | 2024-07-16 → 2024-08-05 | -4.8 | -2,516.0 | 0 |


## Project layout

| Path | What it does |
|---|---|
| `app.py` | Streamlit UI (navigation, pages, styling) |
| `data.py` | Prices, FX, history, caching, portfolio snapshot |
| `conviction.py` / `conviction_backtest.py` | Signal engine and its walk-forward backtest |
| `risk.py`, `analysis.py`, `insights.py` | Risk metrics, diversification, ranked insights |
| `stress.py` | Historical crash replay |
| `crisis_radar.py` | Market Danger Index |
| `report.py`, `email_digest.py` | Weekly report (HTML / email) |
| `holdings_upload.py`, `importer.py` | CSV import with diff + backup |
| `warmer.py` | Background cache warmer (stale-while-revalidate) |
| `sample_portfolio.csv` | Made-up demo holdings (the default input) |
| `private/` | Your data: git-ignored |

## Privacy

Everything runs locally. Prices come from Yahoo Finance via `yfinance`; nothing about your
portfolio is uploaded. Personal files live in `private/` and secrets in `.env`, both git-ignored.

## Disclaimer

Educational project. Signals are mechanical rules tested on historical data. They are not
financial advice, and past performance doesn't predict future results.

## License

MIT, see [LICENSE](LICENSE).
