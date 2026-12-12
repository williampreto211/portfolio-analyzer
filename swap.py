"""
A/B Swap Calculator — "what if I had sold X to buy Y N months ago?"

Compares the historical performance of two paths:
  Path A:  keep your current position in X
  Path B:  sell X for Y at some date

Useful for: "should I have sold my BB.TO and bought NVDA in 2024?"
"""
from __future__ import annotations

from datetime import date

import pandas as pd
import yfinance as yf


def compare_swap(
    sell_ticker: str, sell_shares: float, sell_at_date: str,
    buy_ticker:  str,
    end_date: str | None = None,
) -> dict:
    """Run the swap simulation."""
    end_date = end_date or date.today().isoformat()

    try:
        sh = yf.Ticker(sell_ticker).history(start=sell_at_date, end=end_date, auto_adjust=True)
        bh = yf.Ticker(buy_ticker ).history(start=sell_at_date, end=end_date, auto_adjust=True)
    except Exception as e:
        return {"error": str(e)}
    if sh.empty or bh.empty:
        return {"error": "No price history for one of the tickers."}

    sell_price_then = float(sh["Close"].iloc[0])
    sell_price_now  = float(sh["Close"].iloc[-1])
    buy_price_then  = float(bh["Close"].iloc[0])
    buy_price_now   = float(bh["Close"].iloc[-1])

    # Path A: keep sell_ticker
    a_value_then = sell_price_then * sell_shares
    a_value_now  = sell_price_now  * sell_shares
    a_return_pct = (a_value_now / a_value_then - 1) * 100

    # Path B: convert to buy_ticker at sell_at_date
    proceeds      = a_value_then
    buy_shares    = proceeds / buy_price_then
    b_value_now   = buy_shares * buy_price_now
    b_return_pct  = (b_value_now / a_value_then - 1) * 100

    delta_cad     = b_value_now - a_value_now
    delta_pct     = b_return_pct - a_return_pct

    # Build time-series for chart
    aligned = pd.DataFrame({
        f"A: keep {sell_ticker}":  sh["Close"] * sell_shares,
        f"B: swap to {buy_ticker}": bh["Close"] * buy_shares,
    }).fillna(method="ffill")

    return {
        "swap_date": sell_at_date,
        "sell_ticker": sell_ticker, "buy_ticker": buy_ticker,
        "sell_shares_kept": sell_shares,
        "buy_shares_acquired": round(buy_shares, 4),
        "initial_value": round(a_value_then, 2),
        "a_value_now": round(a_value_now, 2),
        "b_value_now": round(b_value_now, 2),
        "a_return_pct": round(a_return_pct, 2),
        "b_return_pct": round(b_return_pct, 2),
        "delta_cad": round(delta_cad, 2),
        "delta_pct": round(delta_pct, 2),
        "verdict": "Swap was better" if delta_cad > 0 else "Keeping was better",
        "series": aligned,
    }
