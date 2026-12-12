"""
Stress test current portfolio against historical drawdowns.
"""
from __future__ import annotations

import pandas as pd
import yfinance as yf

import data as D

# Historical crisis windows (peak → trough)
SCENARIOS = {
    "2008 GFC":              ("2007-10-09", "2009-03-09"),
    "2020 COVID Crash":      ("2020-02-19", "2020-03-23"),
    "2022 Bear Market":      ("2022-01-03", "2022-10-12"),
    "2018 Q4 Selloff":       ("2018-09-20", "2018-12-24"),
    "Dot-com Bust":          ("2000-03-24", "2002-10-09"),
    "Aug 2024 Yen Carry":    ("2024-07-16", "2024-08-05"),
}


def _scenario_return(ticker: str, start: str, end: str) -> float | None:
    """Get peak→trough return for a ticker. Tries SPY as fallback if no data that far back."""
    try:
        h = yf.Ticker(ticker).history(start=start, end=end, auto_adjust=True)
        if h.empty or len(h) < 2:
            return None
        return float(h["Close"].iloc[-1] / h["Close"].iloc[0] - 1)
    except Exception:
        return None


def stress_test() -> pd.DataFrame:
    """For each scenario, compute portfolio drawdown using current holdings."""
    snap = D.portfolio_snapshot()
    if snap.empty:
        return pd.DataFrame()
    total = snap["Value CAD"].sum()

    # Default proxy for tickers without history that far back
    DEFAULT_PROXY = "^GSPTSE"   # TSX Composite

    rows = []
    for scen, (start, end) in SCENARIOS.items():
        weighted_return = 0.0
        coverage = 0.0
        proxy_used = 0
        proxy_ret = _scenario_return(DEFAULT_PROXY, start, end) or 0.0
        for _, holding in snap.iterrows():
            t = holding["Ticker"]
            w = holding["Value CAD"] / total
            r = _scenario_return(t, start, end)
            if r is None:
                r = proxy_ret
                proxy_used += 1
            weighted_return += r * w
            coverage += w
        portfolio_pl = weighted_return * total
        rows.append({
            "Scenario":       scen,
            "Window":         f"{start} → {end}",
            "Portfolio Δ %":  round(weighted_return * 100, 2),
            "Portfolio P&L":  round(portfolio_pl, 0),
            "Proxied Names":  proxy_used,
        })
    return pd.DataFrame(rows).sort_values("Portfolio Δ %")


def per_holding_scenario(scenario: str) -> pd.DataFrame:
    """Per-holding breakdown for one scenario."""
    if scenario not in SCENARIOS: return pd.DataFrame()
    start, end = SCENARIOS[scenario]
    snap = D.portfolio_snapshot()
    if snap.empty: return pd.DataFrame()
    total = snap["Value CAD"].sum()
    rows = []
    proxy_ret = _scenario_return("^GSPTSE", start, end) or 0
    for _, h in snap.iterrows():
        t = h["Ticker"]
        r = _scenario_return(t, start, end)
        proxied = r is None
        if r is None: r = proxy_ret
        rows.append({
            "Ticker": t, "Weight %": round(h["Value CAD"] / total * 100, 2),
            "Scenario Δ %": round(r * 100, 2),
            "Position P&L": round(r * h["Value CAD"], 0),
            "Proxied?":     "yes" if proxied else "",
        })
    return pd.DataFrame(rows).sort_values("Scenario Δ %")
