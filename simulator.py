"""
Backtest engine + forward position simulator.

backtest_portfolio:  Reconstruct portfolio value over time with periodic rebalancing
                     and (optionally) recurring contributions.
forward_projection:  Monte-Carlo-ish projection of a position N years out based on
                     historical drift + vol.
what_if:             "If I bought X shares of Y at $Z on date D, where am I now?"
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Optional

import numpy as np
import pandas as pd
import yfinance as yf

import data as D


# ─── Backtest engine ──────────────────────────────────────────────────────────
def backtest_portfolio(
    weights: dict,                       # {ticker: weight_pct}
    start_date: str,
    end_date: Optional[str] = None,
    initial_capital: float = 10_000,
    monthly_contribution: float = 0,
    rebalance_freq: str = "Q",           # "M" | "Q" | "Y" | "never"
) -> dict:
    """
    Simulate a portfolio with rebalancing.
    Returns {history, final_value, total_return, total_contributed, drawdown, vol}.
    """
    if not weights or abs(sum(weights.values()) - 100) > 5:
        return {"error": "Weights must sum to ~100%"}

    tickers = list(weights.keys())
    # Pull adjusted close history
    end = end_date or date.today().isoformat()
    closes = {}
    for t in tickers:
        try:
            h = yf.Ticker(t).history(start=start_date, end=end, auto_adjust=True)
            if not h.empty:
                closes[t] = h["Close"]
        except Exception:
            continue
    if not closes:
        return {"error": "No price history available."}

    price_df = pd.DataFrame(closes).fillna(method="ffill").dropna()
    if price_df.empty:
        return {"error": "No overlapping price data."}

    # Initialize holdings in shares
    cash = initial_capital
    shares = {t: 0.0 for t in price_df.columns}
    total_contributed = initial_capital

    # Initial allocation
    first_row = price_df.iloc[0]
    for t in shares:
        target_dollars = initial_capital * weights.get(t, 0) / 100
        shares[t] = target_dollars / first_row[t]
        cash -= target_dollars

    # Determine rebalance + contribution dates
    if rebalance_freq != "never":
        rebal_dates = pd.date_range(start=price_df.index[0], end=price_df.index[-1],
                                     freq=rebalance_freq.upper() + "E").tolist()
    else:
        rebal_dates = []
    rebal_dates_set = {d.date() for d in rebal_dates}

    # Monthly contribution dates
    contrib_dates_set = set()
    if monthly_contribution > 0:
        contrib_dates = pd.date_range(start=price_df.index[0], end=price_df.index[-1], freq="MS")
        contrib_dates_set = {d.date() for d in contrib_dates}

    # Walk forward
    values = []
    for ts, row in price_df.iterrows():
        d = ts.date()
        # Add contribution
        if d in contrib_dates_set:
            cash += monthly_contribution
            total_contributed += monthly_contribution
            # Deploy proportionally
            for t in shares:
                target_dollars = monthly_contribution * weights.get(t, 0) / 100
                shares[t] += target_dollars / row[t]
                cash -= target_dollars
        # Rebalance
        if d in rebal_dates_set:
            current_total = cash + sum(shares[t] * row[t] for t in shares)
            for t in shares:
                target_dollars = current_total * weights.get(t, 0) / 100
                shares[t] = target_dollars / row[t]
            cash = 0
        total = cash + sum(shares[t] * row[t] for t in shares)
        values.append({"date": ts, "value": total})

    df = pd.DataFrame(values).set_index("date")
    final = float(df["value"].iloc[-1])
    total_return = (final / total_contributed - 1) * 100
    daily_ret = df["value"].pct_change().dropna()
    ann_vol = float(daily_ret.std() * np.sqrt(252) * 100)
    dd = float(((df["value"] / df["value"].cummax()) - 1).min() * 100)
    n_years = (df.index[-1] - df.index[0]).days / 365.25
    cagr = ((final / total_contributed) ** (1/n_years) - 1) * 100 if n_years > 0 else 0

    return {
        "history": df,
        "final_value": final,
        "total_contributed": total_contributed,
        "total_return": total_return,
        "cagr": cagr,
        "ann_vol": ann_vol,
        "max_drawdown": dd,
        "years": n_years,
    }


# ─── What-if calculator ──────────────────────────────────────────────────────
def what_if(ticker: str, shares: float, buy_date: str) -> dict:
    """If I had bought X shares of Y on date D, where am I now?"""
    try:
        h = yf.Ticker(ticker).history(start=buy_date, auto_adjust=True)
    except Exception:
        return {"error": "Could not fetch history"}
    if h.empty:
        return {"error": "No data for that date"}
    entry = float(h["Close"].iloc[0])
    today = float(h["Close"].iloc[-1])
    cost  = entry * shares
    value = today * shares
    return {
        "ticker": ticker, "shares": shares, "buy_date": buy_date,
        "entry_price": round(entry, 2),
        "today_price": round(today, 2),
        "cost_basis": round(cost, 2),
        "current_value": round(value, 2),
        "absolute_return": round(value - cost, 2),
        "pct_return": round((value/cost - 1) * 100, 2),
        "days_held": (h.index[-1] - h.index[0]).days,
        "history": h["Close"],
    }


# ─── Forward projection ──────────────────────────────────────────────────────
def forward_projection(ticker: str, current_shares: float, years: int = 5,
                        n_simulations: int = 100) -> dict:
    """Project N years forward using historical drift + vol."""
    h = D.history(ticker, period="5y")
    if h.empty or len(h) < 252:
        return {"error": "Need 1+ year of history."}
    returns = h["Close"].pct_change().dropna()
    mu = float(returns.mean())
    sigma = float(returns.std())
    current_price = float(h["Close"].iloc[-1])

    days = years * 252
    paths = []
    for _ in range(n_simulations):
        shocks = np.random.normal(mu, sigma, days)
        path = current_price * np.exp(np.cumsum(shocks - 0.5 * sigma**2))
        paths.append(path)
    paths = np.array(paths)

    # Statistics at horizon
    final_prices = paths[:, -1]
    p10 = float(np.percentile(final_prices, 10))
    p50 = float(np.percentile(final_prices, 50))
    p90 = float(np.percentile(final_prices, 90))

    return {
        "ticker": ticker, "years": years, "current_shares": current_shares,
        "current_price": current_price,
        "current_value": current_price * current_shares,
        "expected_value": p50 * current_shares,
        "p10_value": p10 * current_shares,
        "p90_value": p90 * current_shares,
        "p50_price": p50, "p10_price": p10, "p90_price": p90,
        "expected_cagr_pct": ((p50/current_price) ** (1/years) - 1) * 100,
        "paths": paths,
    }


# ─── Retirement / Financial Independence calculator ──────────────────────────
def retirement_calc(
    current_value: float,
    monthly_contribution: float,
    annual_return_pct: float,
    target_annual_spending: float,
    swr: float = 4.0,           # safe withdrawal rate %
    max_years: int = 50,
) -> dict:
    """
    Returns years until portfolio supports target spending at given SWR.
    target_portfolio = target_annual_spending / (swr/100)
    """
    target_portfolio = target_annual_spending / (swr / 100)
    r_monthly = (1 + annual_return_pct / 100) ** (1/12) - 1
    value = current_value
    series = [{"month": 0, "value": value}]
    fi_month = None
    for m in range(1, max_years * 12 + 1):
        value = value * (1 + r_monthly) + monthly_contribution
        series.append({"month": m, "value": value})
        if fi_month is None and value >= target_portfolio:
            fi_month = m
    yrs = fi_month / 12 if fi_month else None
    return {
        "target_portfolio": target_portfolio,
        "fi_years": yrs,
        "fi_age_offset": yrs,
        "final_value_at_max": value,
        "series": series,
        "monthly_passive_at_fi": (target_portfolio * (swr/100)) / 12,
    }


# ─── Monte Carlo retirement (with vol) ──────────────────────────────────────
def retirement_monte_carlo(
    current_value: float,
    monthly_contribution: float,
    expected_return_pct: float,
    volatility_pct: float,
    target_annual_spending: float,
    n_simulations: int = 500,
    max_years: int = 40,
    swr: float = 4.0,
) -> dict:
    """Monte Carlo simulation of FI date with vol drag."""
    import numpy as np
    target = target_annual_spending / (swr / 100)
    mu_m = expected_return_pct / 100 / 12
    sigma_m = volatility_pct / 100 / (12 ** 0.5)
    fi_months = []
    final_values = []
    for _ in range(n_simulations):
        v = current_value
        fi = None
        for m in range(1, max_years * 12 + 1):
            shock = np.random.normal(mu_m, sigma_m)
            v = v * (1 + shock) + monthly_contribution
            if fi is None and v >= target:
                fi = m
        fi_months.append(fi if fi else max_years * 12)
        final_values.append(v)
    p10, p50, p90 = (float(np.percentile(fi_months, p) / 12) for p in (10, 50, 90))
    success_rate = sum(1 for x in fi_months if x < max_years * 12) / n_simulations * 100
    return {
        "target": target, "p10_years": p10, "p50_years": p50, "p90_years": p90,
        "success_rate_pct": success_rate,
        "final_value_median": float(np.median(final_values)),
    }
