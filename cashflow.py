"""
Cash flow forecaster — projects next 12 months of:
  - Estimated dividend income (from current yield + holdings)
  - Planned DCA contributions (if user sets monthly amount)
  - Anticipated ex-dividend payments (from edge.dividend_calendar)
  - Net cash position over time

Useful for: "How much income will I have for retirement next year?"
"""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

import data as D


def forecast(monthly_contribution: float = 0, months_ahead: int = 12) -> dict:
    """Project monthly cash flows for next N months."""
    snap = D.portfolio_snapshot()
    if snap.empty:
        return {"monthly": [], "total_income": 0, "total_contribution": 0}

    # Estimated annual dividend income from current yields
    annual_div = (snap["Value CAD"] * snap["Div Yield %"] / 100).sum()
    monthly_div = annual_div / 12

    cash = D.load_cash()
    starting_cash = float(cash.get("cash_cad", 0))

    today = date.today()
    rows = []
    cum_cash = starting_cash
    cum_income = 0
    cum_contrib = 0

    for m in range(1, months_ahead + 1):
        month_date = today + timedelta(days=m * 30)
        cum_income += monthly_div
        cum_contrib += monthly_contribution
        cum_cash += monthly_div + monthly_contribution
        rows.append({
            "Month":              m,
            "Date":               month_date.strftime("%Y-%m"),
            "Div Income (est)":   round(monthly_div, 2),
            "Contribution":       round(monthly_contribution, 2),
            "Net Cash Inflow":    round(monthly_div + monthly_contribution, 2),
            "Cumulative Cash":    round(cum_cash, 2),
            "Cum Div Income":     round(cum_income, 2),
            "Cum Contributions":  round(cum_contrib, 2),
        })

    return {
        "monthly": rows,
        "total_income":       round(cum_income, 2),
        "total_contribution": round(cum_contrib, 2),
        "ending_cash":        round(cum_cash, 2),
        "monthly_div":        round(monthly_div, 2),
        "annual_div":         round(annual_div, 2),
    }


def income_by_holding() -> pd.DataFrame:
    """Per-holding annual dividend contribution."""
    snap = D.portfolio_snapshot()
    if snap.empty: return pd.DataFrame()
    rows = []
    for _, h in snap.iterrows():
        if h["Div Yield %"] <= 0: continue
        annual = h["Value CAD"] * h["Div Yield %"] / 100
        rows.append({
            "Ticker":          h["Ticker"],
            "Sector":          h["Sector"],
            "Position Value":  round(h["Value CAD"], 0),
            "Yield %":         round(h["Div Yield %"], 2),
            "Annual Div CAD":  round(annual, 2),
            "Monthly":         round(annual / 12, 2),
        })
    return pd.DataFrame(rows).sort_values("Annual Div CAD", ascending=False)
