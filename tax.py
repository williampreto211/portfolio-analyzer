"""
Tax-lot accounting + realized P&L from transactions.csv.

Methods:
  - FIFO (first-in, first-out — CRA default)
  - Average cost (CRA allows this for shares of same security)

CRA superficial loss rule: if you sell at a loss and buy back within 30 days
(±30 days from sale), the loss is disallowed.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

import pandas as pd

import data as D


def _parse_date(s):
    try:
        return pd.to_datetime(s).date()
    except Exception:
        return None


def realized_pl(method: str = "fifo") -> pd.DataFrame:
    """Compute realized capital gains/losses from transactions.csv."""
    tx = D.load_transactions()
    if tx.empty:
        return pd.DataFrame()
    tx = tx.copy()
    tx["date"] = tx["date"].apply(_parse_date)
    tx = tx.sort_values("date").reset_index(drop=True)

    lots: dict[str, list[dict]] = {}        # ticker -> [{shares, cost, date}]
    realized: list[dict] = []

    for _, row in tx.iterrows():
        t = str(row["ticker"]).upper()
        action = str(row["action"]).upper()
        shares = float(row["shares"] or 0)
        price  = float(row["price"]  or 0)
        ccy    = row.get("currency", "CAD")
        if shares <= 0: continue

        if action in ("BUY", "ADD"):
            lots.setdefault(t, []).append({
                "shares": shares, "cost": price, "date": row["date"], "ccy": ccy,
            })
        elif action in ("SELL", "TRIM"):
            remaining = shares
            queue = lots.get(t, [])
            if method == "fifo":
                while remaining > 0 and queue:
                    lot = queue[0]
                    take = min(remaining, lot["shares"])
                    pl = (price - lot["cost"]) * take
                    holding_days = (row["date"] - lot["date"]).days if row["date"] and lot["date"] else 0
                    realized.append({
                        "Ticker": t, "Sell Date": row["date"],
                        "Buy Date": lot["date"], "Shares": take,
                        "Cost/sh": round(lot["cost"], 4), "Price/sh": round(price, 4),
                        "P&L": round(pl, 2),
                        "Holding Days": holding_days,
                        "Currency": ccy,
                    })
                    lot["shares"] -= take
                    remaining -= take
                    if lot["shares"] < 1e-6:
                        queue.pop(0)
            else:  # average cost
                if not queue: continue
                total_shares = sum(l["shares"] for l in queue)
                total_cost   = sum(l["shares"] * l["cost"] for l in queue)
                avg_cost = total_cost / total_shares if total_shares else 0
                take = min(remaining, total_shares)
                pl = (price - avg_cost) * take
                realized.append({
                    "Ticker": t, "Sell Date": row["date"], "Buy Date": "(avg)",
                    "Shares": take, "Cost/sh": round(avg_cost, 4),
                    "Price/sh": round(price, 4), "P&L": round(pl, 2),
                    "Holding Days": 0, "Currency": ccy,
                })
                # Proportionally reduce
                ratio = (total_shares - take) / total_shares if total_shares else 0
                for l in queue:
                    l["shares"] *= ratio
                lots[t] = [l for l in queue if l["shares"] > 1e-6]

    df = pd.DataFrame(realized)
    if df.empty: return df
    df["Year"] = pd.to_datetime(df["Sell Date"]).dt.year
    return df


def realized_summary(df: pd.DataFrame) -> dict:
    if df.empty: return {}
    by_year = df.groupby("Year")["P&L"].agg(["sum", "count"])
    return {
        "total_pl":   float(df["P&L"].sum()),
        "total_gain": float(df[df["P&L"] > 0]["P&L"].sum()),
        "total_loss": float(df[df["P&L"] < 0]["P&L"].sum()),
        "n_realized": len(df),
        "by_year":    by_year.to_dict("index"),
    }


def superficial_loss_warnings() -> pd.DataFrame:
    """
    Flag sells at a loss where the same security was bought within 30 days
    before/after — CRA superficial-loss rule disallows these.
    """
    tx = D.load_transactions()
    if tx.empty: return pd.DataFrame()
    tx = tx.copy()
    tx["date"] = tx["date"].apply(_parse_date)
    flagged = []

    # Build dict of buys by ticker → [(date, shares)]
    buys = {}
    for _, r in tx.iterrows():
        if str(r["action"]).upper() == "BUY":
            buys.setdefault(str(r["ticker"]).upper(), []).append((r["date"], float(r["shares"] or 0)))

    rdf = realized_pl()
    if rdf.empty: return pd.DataFrame()
    losses = rdf[rdf["P&L"] < 0]
    for _, l in losses.iterrows():
        t = l["Ticker"]
        sell_date = pd.to_datetime(l["Sell Date"]).date() if not isinstance(l["Sell Date"], date) else l["Sell Date"]
        if not sell_date: continue
        window_lo = sell_date - timedelta(days=30)
        window_hi = sell_date + timedelta(days=30)
        for buy_date, shares in buys.get(t, []):
            if buy_date and window_lo <= buy_date <= window_hi and buy_date != sell_date:
                flagged.append({
                    "Ticker": t,
                    "Sell Date": sell_date, "Loss": l["P&L"],
                    "Re-bought Date": buy_date, "Re-bought Shares": shares,
                    "Days Apart": (buy_date - sell_date).days,
                    "Issue": "Superficial loss — CRA will disallow",
                })
    return pd.DataFrame(flagged)


def unrealized_pl_breakdown() -> pd.DataFrame:
    """Current open positions with cost basis vs market — pairs with realized for full picture."""
    snap = D.portfolio_snapshot()
    if snap.empty: return pd.DataFrame()
    out = snap[["Ticker", "Name", "Shares", "Avg Cost", "Price",
                "Cost Basis", "Value", "Gain $", "Gain %"]].copy()
    out.columns = ["Ticker", "Name", "Shares", "Avg Cost", "Price",
                   "Cost Basis", "Market Value", "Unrealized P&L", "% Return"]
    return out.sort_values("Unrealized P&L", ascending=False)
