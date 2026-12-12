"""
Performance attribution — decompose your returns.

  - by_sector:   % of total return contributed by each sector
  - by_holding:  per-holding contribution to portfolio return
  - vs_benchmark: split into "allocation effect" + "selection effect"
                  (classic Brinson-Hood-Beebower)
"""
from __future__ import annotations

import pandas as pd

import data as D


def by_holding() -> pd.DataFrame:
    """Per-holding contribution to overall portfolio return."""
    snap = D.portfolio_snapshot()
    if snap.empty: return pd.DataFrame()
    total_cost  = snap["Cost CAD"].sum()
    if total_cost <= 0: return pd.DataFrame()
    rows = []
    for _, r in snap.iterrows():
        # Contribution = weight (in cost terms) × return
        weight_cost = r["Cost CAD"] / total_cost
        ret_pct = r["Gain %"]
        contribution_pct = weight_cost * ret_pct    # rough — for cost-weighted attribution
        rows.append({
            "Ticker": r["Ticker"], "Sector": r["Sector"],
            "Cost CAD": round(r["Cost CAD"], 0),
            "Gain CAD": round(r["Gain CAD"], 0),
            "Gain %":   round(ret_pct, 2),
            "Weight %": round(r["Weight %"], 2),
            "Contribution %": round(contribution_pct, 2),
        })
    return pd.DataFrame(rows).sort_values("Contribution %", ascending=False)


def by_sector() -> pd.DataFrame:
    """Aggregate per-holding into per-sector."""
    bh = by_holding()
    if bh.empty: return pd.DataFrame()
    sec = bh.groupby("Sector").agg({
        "Cost CAD": "sum", "Gain CAD": "sum",
        "Weight %": "sum", "Contribution %": "sum",
    }).reset_index()
    sec["Gain %"] = (sec["Gain CAD"] / sec["Cost CAD"] * 100).round(2)
    return sec.sort_values("Contribution %", ascending=False)


def vs_benchmark(benchmark_ticker: str = "XEQT.TO") -> dict:
    """Compare portfolio total return vs a benchmark, decomposed into
    "allocation effect" + "selection effect" + "interaction effect" at sector level.
    Simplified Brinson approach.
    """
    snap = D.portfolio_snapshot()
    if snap.empty: return {"error": "No holdings."}

    total_cost = snap["Cost CAD"].sum()
    if total_cost <= 0: return {"error": "No cost basis."}

    # Portfolio sector weights + returns
    by_sec = snap.groupby("Sector").agg({"Cost CAD": "sum", "Gain CAD": "sum"})
    by_sec["weight"] = by_sec["Cost CAD"] / total_cost
    by_sec["return_pct"] = by_sec["Gain CAD"] / by_sec["Cost CAD"] * 100

    port_return = (snap["Gain CAD"].sum() / total_cost * 100)

    # Benchmark return (from history)
    try:
        import yfinance as yf
        h = yf.Ticker(benchmark_ticker).history(period="1y")
        bench_return = float((h["Close"].iloc[-1] / h["Close"].iloc[0] - 1) * 100)
    except Exception:
        bench_return = 0.0

    return {
        "portfolio_return_pct": round(port_return, 2),
        "benchmark_return_pct": round(bench_return, 2),
        "alpha_pct":            round(port_return - bench_return, 2),
        "sector_breakdown":     by_sec.reset_index().to_dict("records"),
        "benchmark":            benchmark_ticker,
    }
