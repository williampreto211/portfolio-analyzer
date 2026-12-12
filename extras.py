"""
Extras module: bundled proactive features.

  - earnings_calendar:    upcoming earnings dates for holdings
  - insider_transactions: recent insider buys/sells
  - correlation_matrix:   how your holdings actually move together
  - backtest_holdings:    simulate a buy-and-hold from a chosen date
  - sector_rotation:      which sectors are leading / lagging recent windows
  - dca_planner:          schedule recurring buys with a calendar of dates+amounts
  - tax_loss_harvest:     losers in non-registered accounts paired with gainers
  - macro_dashboard:      VIX / 10Y yield / USD-CAD / gold / oil / Bitcoin
  - auto_rebalance:       generate concrete BUY/SELL actions to hit target weights
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Optional

import numpy as np
import pandas as pd
import yfinance as yf

import data as D


# ─── 1. Earnings calendar ─────────────────────────────────────────────────────
def earnings_calendar(days_ahead: int = 60) -> pd.DataFrame:
    p = D.load_portfolio()
    today = date.today()
    horizon = today + timedelta(days=days_ahead)
    rows = []
    for ticker, h in p.items():
        if h.get("shares", 0) == 0: continue
        try:
            tk = yf.Ticker(ticker)
            cal = tk.calendar
            edate = None
            if isinstance(cal, dict) and cal.get("Earnings Date"):
                e = cal["Earnings Date"]
                edate = e[0] if isinstance(e, list) and e else e
            elif hasattr(cal, "loc") and "Earnings Date" in getattr(cal, "index", []):
                edate = cal.loc["Earnings Date"].iloc[0]
            if not edate: continue
            if isinstance(edate, datetime):
                edate = edate.date()
            if isinstance(edate, pd.Timestamp):
                edate = edate.date()
            if not isinstance(edate, date): continue
            if not (today <= edate <= horizon): continue
            days_until = (edate - today).days
            rows.append({
                "Ticker": ticker, "Name": h.get("name", ""),
                "Earnings Date": edate.isoformat(),
                "Days Until": days_until,
                "Shares": h.get("shares", 0),
                "Position Value CAD": (D.get_price(ticker) or 0) * h.get("shares", 0),
            })
        except Exception:
            continue
    if not rows: return pd.DataFrame()
    return pd.DataFrame(rows).sort_values("Days Until")


# ─── 2. Insider transactions ──────────────────────────────────────────────────
def insider_transactions(ticker: str) -> pd.DataFrame:
    try:
        tk = yf.Ticker(ticker)
        df = tk.insider_transactions
        if df is None or df.empty: return pd.DataFrame()
        return df.head(20)
    except Exception:
        return pd.DataFrame()


def all_insider_activity() -> pd.DataFrame:
    """Aggregate insider activity flag across holdings — surfacing recent net activity."""
    p = D.load_portfolio()
    rows = []
    for ticker, h in p.items():
        if h.get("shares", 0) == 0: continue
        df = insider_transactions(ticker)
        if df.empty: continue
        # Rough buy vs sell sentiment from text columns
        text_col = next((c for c in df.columns if "Transaction" in c or "Trade" in c), None)
        net = 0
        if text_col:
            for v in df[text_col].astype(str).str.lower():
                if "buy" in v or "purchase" in v: net += 1
                if "sell" in v or "sale" in v:    net -= 1
        rows.append({
            "Ticker": ticker, "Name": h.get("name", ""),
            "# Transactions": len(df),
            "Net Sentiment": "🟢 Buying" if net > 0 else ("🔴 Selling" if net < 0 else "⚪ Mixed"),
            "Net Score": net,
        })
    if not rows: return pd.DataFrame()
    return pd.DataFrame(rows).sort_values("Net Score", ascending=False)


# ─── 3. Correlation matrix ────────────────────────────────────────────────────
def correlation_matrix(period: str = "1y", top_n: int = 25) -> pd.DataFrame:
    """Correlations between daily returns of your top N holdings by value."""
    snap = D.portfolio_snapshot()
    if snap.empty: return pd.DataFrame()
    top = snap.nlargest(top_n, "Value CAD")["Ticker"].tolist()
    series = {}
    for t in top:
        h = D.history(t, period=period)
        if h.empty or len(h) < 30: continue
        series[t] = h["Close"].pct_change()
    if not series: return pd.DataFrame()
    df = pd.DataFrame(series).dropna(how="any")
    return df.corr()


# ─── 4. Backtest (buy & hold) ─────────────────────────────────────────────────
def backtest_holdings(start_date: str, only_current_positions: bool = True) -> pd.DataFrame:
    """Simulate holding current portfolio from start_date to today."""
    p = D.load_portfolio()
    rows = []
    for ticker, h in p.items():
        shares = h.get("shares", 0)
        if only_current_positions and shares == 0: continue
        try:
            hist = yf.Ticker(ticker).history(start=start_date)
            if hist.empty: continue
            start = float(hist["Close"].iloc[0])
            end   = float(hist["Close"].iloc[-1])
            ret   = (end / start - 1) * 100
            rows.append({
                "Ticker": ticker, "Name": h.get("name", ""),
                "Start Price": round(start, 2),
                "End Price":   round(end, 2),
                "Return %":    round(ret, 2),
                "Shares":      shares,
                "P&L (CAD)":   round(shares * (end - start), 2),
            })
        except Exception:
            continue
    if not rows: return pd.DataFrame()
    return pd.DataFrame(rows).sort_values("Return %", ascending=False)


# ─── 5. Sector rotation ───────────────────────────────────────────────────────
SECTOR_ETFS_US = {
    "Technology":       "XLK",
    "Financials":       "XLF",
    "Energy":           "XLE",
    "Healthcare":       "XLV",
    "Industrials":      "XLI",
    "Materials":        "XLB",
    "Utilities":        "XLU",
    "Real Estate":      "XLRE",
    "Consumer Disc.":   "XLY",
    "Consumer Stap.":   "XLP",
    "Comm. Services":   "XLC",
}

def sector_rotation() -> pd.DataFrame:
    rows = []
    for sec, etf in SECTOR_ETFS_US.items():
        h = D.history(etf, period="6mo")
        if h.empty: continue
        c = h["Close"]
        r1w  = (c.iloc[-1] / c.iloc[-5]  - 1) * 100 if len(c) > 5 else 0
        r1m  = (c.iloc[-1] / c.iloc[-21] - 1) * 100 if len(c) > 21 else 0
        r3m  = (c.iloc[-1] / c.iloc[-63] - 1) * 100 if len(c) > 63 else 0
        rows.append({
            "Sector": sec, "ETF": etf,
            "1W %":  round(r1w, 2),
            "1M %":  round(r1m, 2),
            "3M %":  round(r3m, 2),
        })
    return pd.DataFrame(rows).sort_values("1M %", ascending=False) if rows else pd.DataFrame()


# ─── 6. DCA planner ───────────────────────────────────────────────────────────
def dca_schedule(ticker: str, amount: float, frequency_days: int,
                 months: int = 12, start: Optional[date] = None) -> pd.DataFrame:
    start = start or date.today()
    rows = []
    cur = start
    end = start + timedelta(days=months * 30)
    while cur <= end:
        rows.append({"Date": cur.isoformat(), "Ticker": ticker,
                     "Amount CAD": round(amount, 2)})
        cur += timedelta(days=frequency_days)
    df = pd.DataFrame(rows)
    df["Cumulative $"] = df["Amount CAD"].cumsum()
    return df


# ─── 7. Tax-loss harvest finder ───────────────────────────────────────────────
def tax_loss_candidates(min_loss_pct: float = -10) -> pd.DataFrame:
    snap = D.portfolio_snapshot()
    if snap.empty: return pd.DataFrame()
    losers  = snap[snap["Gain %"] <= min_loss_pct].copy()
    gainers = snap[snap["Gain %"] >= 10].copy()
    if losers.empty: return pd.DataFrame()
    losers["Pair (similar sector gainer)"] = losers["Sector"].apply(
        lambda s: ", ".join(gainers[gainers["Sector"] == s].nlargest(2, "Gain $")["Ticker"]) or "—"
    )
    losers["Loss to harvest (CAD)"] = (losers["Gain CAD"]).round(2)
    return losers[["Ticker", "Name", "Sector", "Gain %", "Loss to harvest (CAD)",
                   "Pair (similar sector gainer)"]].sort_values("Gain %")


# ─── 8. Macro dashboard ───────────────────────────────────────────────────────
MACRO_INDICATORS = {
    "S&P 500":          "^GSPC",
    "TSX Composite":    "^GSPTSE",
    "VIX (fear)":       "^VIX",
    "10Y Treasury":     "^TNX",
    "USD / CAD":        "CAD=X",
    "Gold (futures)":   "GC=F",
    "Crude Oil (WTI)":  "CL=F",
    "Bitcoin (CAD)":    "BTC-CAD",
}

def macro_snapshot() -> pd.DataFrame:
    rows = []
    for name, ticker in MACRO_INDICATORS.items():
        try:
            h = yf.Ticker(ticker).history(period="3mo")
            if h.empty: continue
            c = h["Close"]
            price = float(c.iloc[-1])
            prev  = float(c.iloc[-2]) if len(c) > 1 else price
            r1w   = (c.iloc[-1] / c.iloc[-5]  - 1) * 100 if len(c) > 5 else 0
            r1m   = (c.iloc[-1] / c.iloc[-21] - 1) * 100 if len(c) > 21 else 0
            day   = (price / prev - 1) * 100 if prev else 0
            rows.append({
                "Indicator": name, "Ticker": ticker,
                "Level": round(price, 2),
                "Day %":  round(day, 2),
                "1W %":   round(r1w, 2),
                "1M %":   round(r1m, 2),
            })
        except Exception:
            continue
    return pd.DataFrame(rows)


# ─── 9. Auto-rebalance (concrete trades) ─────────────────────────────────────
def auto_rebalance_trades(target_weights_by_ticker: dict, cash_available: float = 0) -> pd.DataFrame:
    """
    target_weights_by_ticker: {ticker: target_weight_pct}
    Returns trade list with BUY/SELL action + $ amount + shares.
    Cash available is added to portfolio total before computing.
    """
    snap = D.portfolio_snapshot()
    if snap.empty: return pd.DataFrame()
    total = snap["Value CAD"].sum() + cash_available
    rows = []
    for ticker, target_pct in target_weights_by_ticker.items():
        cur_row = snap[snap["Ticker"] == ticker]
        cur_value = float(cur_row["Value CAD"].iloc[0]) if not cur_row.empty else 0
        cur_pct   = cur_value / total * 100
        target_value = total * target_pct / 100
        delta_value  = target_value - cur_value
        price = D.get_price(ticker) or 0
        shares = delta_value / price if price else 0
        rows.append({
            "Ticker": ticker,
            "Action": "BUY" if delta_value > 0 else ("SELL" if delta_value < 0 else "HOLD"),
            "Current %":     round(cur_pct, 2),
            "Target %":      round(target_pct, 2),
            "Current Value": round(cur_value, 2),
            "Target Value":  round(target_value, 2),
            "Δ $":           round(delta_value, 2),
            "Shares":        round(shares, 2),
            "Price":         round(price, 2),
        })
    if not rows: return pd.DataFrame()
    return pd.DataFrame(rows).sort_values("Δ $", ascending=False)


# ─── Portfolio totals (includes cash) ─────────────────────────────────────────
def portfolio_totals() -> dict:
    """Return total portfolio summary including cash + return vs. deposits."""
    snap = D.portfolio_snapshot()
    cash = D.load_cash()
    invested_value = float(snap["Value CAD"].sum()) if not snap.empty else 0
    cash_cad = float(cash.get("cash_cad", 0))
    total_value = invested_value + cash_cad
    deposits = float(cash.get("total_deposits_cad", 0))
    all_time_pl = total_value - deposits if deposits else 0
    all_time_pct = (all_time_pl / deposits * 100) if deposits else 0
    return {
        "invested_value": invested_value,
        "cash":           cash_cad,
        "total_value":    total_value,
        "deposits":       deposits,
        "all_time_pl":    all_time_pl,
        "all_time_pct":   all_time_pct,
        "reported_total": cash.get("reported_total_value_cad", 0),
        "reported_pct":   cash.get("reported_all_time_return_pct", 0),
        "inception":      cash.get("inception_date", ""),
        "cash_pct_of_total": (cash_cad / total_value * 100) if total_value else 0,
    }
