"""
Wealthsimple CSV importer.

Wealthsimple exports activity CSV with columns like:
  date, transaction, description, amount, balance, currency, account

This module:
  - Parses WS CSV
  - Reconciles holdings (computes shares + avg cost from buy/sell history)
  - Updates portfolio.json
  - Appends to transactions.csv
"""
from __future__ import annotations

import re
from datetime import datetime
from io import StringIO

import pandas as pd

import data as D


def _norm(s: str) -> str:
    return (s or "").strip().lower()


def parse_ws_csv(file_text: str) -> pd.DataFrame:
    """Parse a Wealthsimple activity CSV. Returns normalized df."""
    df = pd.read_csv(StringIO(file_text))
    # Lowercase columns for matching
    df.columns = [c.strip().lower().replace(" ", "_") for c in df.columns]
    # Common columns: date, transaction, description, amount, balance, currency
    if "date" not in df.columns:
        raise ValueError(f"No 'date' column found. Columns: {list(df.columns)}")
    df["date"] = pd.to_datetime(df["date"], errors="coerce")

    # Extract ticker + shares + price from description for BUY/SELL rows
    def extract(row):
        desc = str(row.get("description", "")) + " " + str(row.get("transaction", ""))
        # Patterns like "Bought 10 shares of AAPL @ $150.00"
        m = re.search(r"(bought|sold|buy|sell)\s+([\d,]+\.?\d*)\s+shares?\s+of\s+([A-Z\.]+)\s*[@at]+\s*\$?([\d,]+\.?\d*)",
                      desc, re.IGNORECASE)
        if m:
            action = m.group(1).upper()[:4]
            if action == "BOUG": action = "BUY"
            if action == "SOLD": action = "SELL"
            return pd.Series({
                "action": action,
                "shares": float(m.group(2).replace(",", "")),
                "ticker": m.group(3).upper(),
                "price":  float(m.group(4).replace(",", "")),
            })
        # Dividend pattern: "AAPL Dividend"
        m2 = re.search(r"^([A-Z\.]+)\s+(dividend|distribution)", desc, re.IGNORECASE)
        if m2:
            return pd.Series({"action": "DIVIDEND", "shares": 0,
                              "ticker": m2.group(1).upper(), "price": 0})
        return pd.Series({"action": None, "shares": None, "ticker": None, "price": None})

    extracted = df.apply(extract, axis=1)
    df = pd.concat([df, extracted], axis=1)
    return df[df["action"].notna()]


def reconcile_to_portfolio(df: pd.DataFrame) -> dict:
    """Given parsed transactions, compute current holdings + avg cost."""
    holdings = {}  # ticker -> {shares, total_cost}
    for _, row in df.iterrows():
        t = row["ticker"]
        if not t: continue
        if t not in holdings:
            holdings[t] = {"shares": 0.0, "total_cost": 0.0}
        if row["action"] == "BUY":
            holdings[t]["shares"]     += row["shares"]
            holdings[t]["total_cost"] += row["shares"] * row["price"]
        elif row["action"] == "SELL":
            # Reduce avg-cost proportionally
            if holdings[t]["shares"]:
                avg = holdings[t]["total_cost"] / holdings[t]["shares"]
                holdings[t]["shares"]     -= row["shares"]
                holdings[t]["total_cost"] -= row["shares"] * avg
                if holdings[t]["shares"] < 0.01:
                    holdings[t] = {"shares": 0.0, "total_cost": 0.0}
    out = {}
    for t, h in holdings.items():
        if h["shares"] > 0:
            out[t] = {
                "shares": round(h["shares"], 4),
                "avg_cost": round(h["total_cost"] / h["shares"], 4),
                "currency": "CAD",     # default; user can override
                "name": t,
                "sector": "—",
            }
    return out


def merge_into_portfolio(new_holdings: dict, replace: bool = False) -> dict:
    """Merge imported holdings into portfolio.json.
    If replace=True, overwrites existing entries; else only adds new ones."""
    cur = D.load_portfolio()
    added = 0
    updated = 0
    for t, h in new_holdings.items():
        if t in cur:
            if replace:
                cur[t].update(h); updated += 1
        else:
            cur[t] = h; added += 1
    D.save_portfolio(cur)
    return {"added": added, "updated": updated, "total": len(cur)}


def append_transactions(df: pd.DataFrame) -> int:
    """Append parsed WS transactions to transactions.csv."""
    cur = D.load_transactions()
    rows = []
    for _, r in df.iterrows():
        rows.append({
            "date": r["date"].date().isoformat() if pd.notna(r["date"]) else "",
            "ticker": r["ticker"], "action": r["action"],
            "shares": r["shares"] or 0, "price": r["price"] or 0,
            "currency": r.get("currency", "CAD"),
            "fees": 0, "notes": "Imported from Wealthsimple",
        })
    if not rows: return 0
    new_df = pd.DataFrame(rows)
    combined = pd.concat([cur, new_df], ignore_index=True).drop_duplicates(
        subset=["date", "ticker", "action", "shares", "price"], keep="first")
    D.save_transactions(combined)
    return len(rows)
