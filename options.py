"""
Options screener.
- Covered Calls (CC): sell calls against shares you already own → collect premium
- Cash-Secured Puts (CSP): sell puts on tickers you'd be happy to own at a discount

Ranks by annualized premium yield. Uses yfinance option chains.

⚠️ Wealthsimple offers options only on their Premium tier and only on some US stocks
(no TSX options). This screener is still useful for understanding implied volatility
on your names. Build your own playbook from it.
"""
from __future__ import annotations

from datetime import datetime, date
from typing import List

import pandas as pd
import yfinance as yf

import data as D


def days_to(d: date) -> int:
    if isinstance(d, str):
        d = datetime.strptime(d, "%Y-%m-%d").date()
    return max(1, (d - date.today()).days)


def covered_call_chain(ticker: str, max_expiries: int = 3) -> pd.DataFrame:
    """
    For a ticker you own, build a table of OTM covered-call candidates across
    the next N expiries. Sorted by annualized premium yield.
    """
    try:
        tk = yf.Ticker(ticker)
        exps = tk.options[:max_expiries]
    except Exception:
        return pd.DataFrame()
    if not exps:
        return pd.DataFrame()

    spot = D.get_price(ticker)
    if not spot:
        return pd.DataFrame()

    rows = []
    for exp in exps:
        try:
            calls = tk.option_chain(exp).calls
        except Exception:
            continue
        if calls.empty: continue
        # Only OTM (strike > spot), and within +20% strike range
        otm = calls[(calls["strike"] > spot) & (calls["strike"] < spot * 1.20)]
        for _, c in otm.iterrows():
            premium = (c.get("bid", 0) + c.get("ask", 0)) / 2 if c.get("ask", 0) else c.get("lastPrice", 0)
            if premium <= 0: continue
            d = days_to(exp)
            yield_pct = premium / spot * 100
            ann = yield_pct * (365 / d)
            rows.append({
                "Expiry": exp,
                "Days": d,
                "Strike": c["strike"],
                "Premium": round(premium, 2),
                "Bid": c.get("bid", 0),
                "Ask": c.get("ask", 0),
                "OI": int(c.get("openInterest") or 0),
                "Vol": int(c.get("volume") or 0),
                "IV %": round((c.get("impliedVolatility") or 0) * 100, 1),
                "Yield %": round(yield_pct, 2),
                "Annualized %": round(ann, 1),
                "If called, gain %": round((c["strike"] + premium) / spot * 100 - 100, 2),
            })
    if not rows: return pd.DataFrame()
    return pd.DataFrame(rows).sort_values("Annualized %", ascending=False)


def cash_secured_put_chain(ticker: str, max_expiries: int = 3) -> pd.DataFrame:
    """OTM cash-secured put candidates — get paid to wait for a lower entry."""
    try:
        tk = yf.Ticker(ticker)
        exps = tk.options[:max_expiries]
    except Exception:
        return pd.DataFrame()
    if not exps:
        return pd.DataFrame()
    spot = D.get_price(ticker)
    if not spot:
        return pd.DataFrame()

    rows = []
    for exp in exps:
        try:
            puts = tk.option_chain(exp).puts
        except Exception:
            continue
        if puts.empty: continue
        otm = puts[(puts["strike"] < spot) & (puts["strike"] > spot * 0.80)]
        for _, p in otm.iterrows():
            premium = (p.get("bid", 0) + p.get("ask", 0)) / 2 if p.get("ask", 0) else p.get("lastPrice", 0)
            if premium <= 0: continue
            d = days_to(exp)
            collateral = p["strike"]
            yield_pct = premium / collateral * 100
            ann = yield_pct * (365 / d)
            effective_cost = p["strike"] - premium
            rows.append({
                "Expiry": exp,
                "Days": d,
                "Strike": p["strike"],
                "Premium": round(premium, 2),
                "Bid": p.get("bid", 0),
                "Ask": p.get("ask", 0),
                "OI": int(p.get("openInterest") or 0),
                "Vol": int(p.get("volume") or 0),
                "IV %": round((p.get("impliedVolatility") or 0) * 100, 1),
                "Yield %": round(yield_pct, 2),
                "Annualized %": round(ann, 1),
                "If assigned, cost": round(effective_cost, 2),
                "Discount %": round((1 - effective_cost / spot) * 100, 2),
            })
    if not rows: return pd.DataFrame()
    return pd.DataFrame(rows).sort_values("Annualized %", ascending=False)


def best_covered_calls_across_portfolio(min_oi: int = 50, top_per_ticker: int = 3) -> pd.DataFrame:
    """Surface the best covered-call ideas across every holding with traded options."""
    portfolio = D.load_portfolio()
    rows = []
    for ticker, h in portfolio.items():
        if h.get("shares", 0) < 100:        # CC needs 100 shares per contract
            continue
        df = covered_call_chain(ticker)
        if df.empty: continue
        df = df[df["OI"] >= min_oi]
        if df.empty: continue
        df = df.head(top_per_ticker)
        df.insert(0, "Ticker", ticker)
        rows.append(df)
    if not rows: return pd.DataFrame()
    return pd.concat(rows, ignore_index=True).sort_values("Annualized %", ascending=False)
