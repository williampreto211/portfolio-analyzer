"""
Benchmark comparison — am I beating the market?

Compares portfolio total-return vs:
  S&P 500 (VFV.TO — CAD)
  TSX Composite (XIC.TO)
  All-Equity (XEQT.TO)
  Balanced 60/40 (VBAL.TO)
  All-Bond (VAB.TO)

Across periods: 1M, 3M, 6M, YTD, 1Y, all-time.
"""
from __future__ import annotations

from datetime import date

import pandas as pd
import yfinance as yf

import data as D

BENCHMARKS = {
    "S&P 500 (CAD)":     "VFV.TO",
    "TSX Composite":     "XIC.TO",
    "All-Equity 100/0":  "XEQT.TO",
    "Balanced 60/40":    "VBAL.TO",
    "All-Bond":          "VAB.TO",
}


def _period_return(ticker: str, period: str) -> float | None:
    """Compute % return over period. Handle 'ytd' by computing manually since
    some tickers (Cboe Canada .NE CDRs) reject 'ytd' as a period."""
    try:
        if period == "ytd":
            from datetime import date
            start = date(date.today().year, 1, 1).isoformat()
            h = yf.Ticker(ticker).history(start=start, auto_adjust=True)
        else:
            h = yf.Ticker(ticker).history(period=period, auto_adjust=True)
        if h.empty or len(h) < 2: return None
        return float((h["Close"].iloc[-1] / h["Close"].iloc[0] - 1) * 100)
    except Exception:
        return None


def portfolio_period_return(period: str) -> float | None:
    """Use portfolio_history to compute period return."""
    try:
        # YTD: pass 1y (longest needed for partial year) and slice
        history_period = "1y" if period == "ytd" else period
        h = D.portfolio_history(period=history_period)
        if h.empty or "Portfolio" not in h: return None
        s = h["Portfolio"].dropna()
        if period == "ytd":
            from datetime import date
            year_start = pd.Timestamp(date(date.today().year, 1, 1))
            s = s[s.index >= year_start]
        if len(s) < 2: return None
        return float((s.iloc[-1] / s.iloc[0] - 1) * 100)
    except Exception:
        return None


def comparison_table() -> pd.DataFrame:
    periods = [("1mo", "1M"), ("3mo", "3M"), ("6mo", "6M"),
               ("ytd", "YTD"), ("1y", "1Y"), ("2y", "2Y"), ("5y", "5Y")]
    rows = []
    for pkey, plabel in periods:
        row = {"Period": plabel}
        port_r = portfolio_period_return(pkey)
        row["Portfolio"] = port_r if port_r is not None else None
        for name, tk in BENCHMARKS.items():
            r = _period_return(tk, pkey)
            row[name] = r if r is not None else None
        # vs S&P 500
        if port_r is not None and row.get("S&P 500 (CAD)") is not None:
            row["Alpha vs S&P"] = round(port_r - row["S&P 500 (CAD)"], 2)
        else:
            row["Alpha vs S&P"] = None
        rows.append(row)
    df = pd.DataFrame(rows)
    return df


def relative_strength(period: str = "6mo") -> pd.DataFrame:
    """Indexed cumulative return: portfolio vs each benchmark, normalized to 100."""
    rows = {"Portfolio": []}
    for name in BENCHMARKS: rows[name] = []

    port_h = D.portfolio_history(period=period)
    if port_h.empty or "Portfolio" not in port_h: return pd.DataFrame()
    pseries = port_h["Portfolio"] / port_h["Portfolio"].iloc[0] * 100

    series_dict = {"Portfolio": pseries}
    for name, tk in BENCHMARKS.items():
        try:
            h = yf.Ticker(tk).history(period=period, auto_adjust=True)
            if h.empty: continue
            s = h["Close"] / h["Close"].iloc[0] * 100
            series_dict[name] = s
        except Exception:
            continue
    df = pd.DataFrame(series_dict).fillna(method="ffill")
    return df
