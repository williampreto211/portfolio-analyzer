"""
Tax-smart rebalancing — Canadian-specific (CRA rules).

Asset-location rules of thumb:
  - **High-growth (no div)**           → TFSA  (gains tax-free)
  - **High-dividend Canadian**         → Taxable  (dividend tax credit)
  - **High-dividend US/Foreign**       → RRSP    (no US withholding tax)
  - **Interest-bearing (bonds, GICs)** → RRSP    (fully taxed otherwise)
  - **Speculative penny stocks**       → Taxable (use losses against gains)

The Account-aware sell prioritizer:
  When trimming a position, sell from the right account first:
    1. Tax-free (TFSA) — no consequence
    2. Long-term taxable (>1 year, lower tax rate)
    3. Registered (RRSP) — taxable on withdrawal
"""
from __future__ import annotations

import pandas as pd

import accounts as ACCTS
import data as D


def asset_location_recommendation(snap: pd.DataFrame) -> pd.DataFrame:
    """For each holding, recommend the optimal account type."""
    if snap.empty: return snap
    rows = []
    for _, r in snap.iterrows():
        div_pct = r["Div Yield %"]
        sector = r["Sector"]
        ticker = r["Ticker"]
        ccy = r["Currency"]
        weight = r["Weight %"]

        # Heuristic rules
        if "Crypto" in sector:
            ideal = "Taxable"
            why = "Crypto gains treated as capital gains; losses claimable"
        elif div_pct >= 4 and ticker.endswith(".TO"):
            ideal = "Taxable"
            why = "High Canadian dividend → tax-credit eligible"
        elif div_pct >= 2 and (not ticker.endswith(".TO") and not ticker.endswith(".V") and not ticker.endswith(".NE") and not ticker.endswith(".CN")):
            ideal = "RRSP"
            why = "US/foreign dividend → no withholding tax in RRSP"
        elif div_pct < 1 and weight > 2:
            ideal = "TFSA"
            why = "Low-yield growth → maximize tax-free compounding"
        elif div_pct < 0.5:
            ideal = "TFSA"
            why = "Pure growth — TFSA gains never taxed"
        elif "ETF" in sector:
            ideal = "TFSA"
            why = "Broad ETF → simple tax treatment"
        else:
            ideal = "Taxable"
            why = "Mixed profile — taxable default"

        rows.append({
            "Ticker": ticker, "Sector": sector,
            "Div %":   round(div_pct, 2),
            "Weight %": round(weight, 2),
            "Optimal Account": ideal,
            "Rationale": why,
        })
    return pd.DataFrame(rows).sort_values("Weight %", ascending=False)


def sell_prioritization(ticker: str, amount_to_sell_cad: float,
                         account_holdings: dict | None = None) -> list[dict]:
    """When trimming a position held across multiple accounts, which to sell first?
    account_holdings: optional {account_name: shares} mapping.
    Defaults to a single-account assumption."""
    if account_holdings is None:
        # Assume single account — guess based on ticker characteristics
        return [{
            "account": "Taxable",
            "amount_cad": amount_to_sell_cad,
            "note": "Single-account assumption. Track per-account in 🏦 Accounts.",
        }]
    # Priority order: TFSA → long-term Taxable → RRSP
    priority = ["TFSA", "Taxable", "FHSA", "RRSP"]
    plan = []
    remaining = amount_to_sell_cad
    for acc_type in priority:
        for name, info in account_holdings.items():
            if info.get("type") != acc_type or remaining <= 0: continue
            avail = info.get("position_value", 0)
            take = min(remaining, avail)
            if take > 0:
                plan.append({
                    "account": name, "amount_cad": round(take, 2),
                    "note": f"Sell from {acc_type} first (tax-optimal).",
                })
                remaining -= take
    return plan


def harvest_pairs(snap: pd.DataFrame) -> pd.DataFrame:
    """Find loser/gainer pairs in same sector for tax-loss harvest (taxable accounts only)."""
    if snap.empty: return pd.DataFrame()
    losers  = snap[snap["Gain %"] <= -10]
    gainers = snap[snap["Gain %"] >= 10]
    rows = []
    for _, l in losers.iterrows():
        sec_gainers = gainers[gainers["Sector"] == l["Sector"]].nlargest(2, "Gain $")
        pair_str = ", ".join(sec_gainers["Ticker"]) if not sec_gainers.empty else "—"
        rows.append({
            "Sell (loss)":   l["Ticker"],
            "Sector":        l["Sector"],
            "Loss to harvest CAD": round(l["Gain CAD"], 2),
            "Pair with (gainer)":  pair_str,
            "CRA superficial loss window": "Wait 30+ days before re-buying same security",
        })
    return pd.DataFrame(rows).sort_values("Loss to harvest CAD")


def yield_efficiency_score(snap: pd.DataFrame) -> dict:
    """Higher = your dividends are well-placed in the right accounts."""
    if snap.empty: return {"score": 0, "note": "No data."}
    rec = asset_location_recommendation(snap)
    # Without knowing actual account placements, just rate the overall mix
    by_account = rec.groupby("Optimal Account").size().to_dict()
    return {
        "total_holdings": len(rec),
        "by_account": by_account,
        "note": (
            "Compare these recommended placements to your actual account allocations "
            "in the 🏦 Accounts page. Move holdings between accounts to align."
        ),
    }
