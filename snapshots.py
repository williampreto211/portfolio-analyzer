"""
Daily portfolio snapshot history.

Auto-saves a compact JSON snapshot once per day to portfolios/<name>/snapshots/.
Each snapshot contains totals + per-holding values at that moment.

Enables: "what was my portfolio worth on March 15?" / time-series chart of total /
attribution of which holdings drove the change.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

import data as D
import portfolios as PF


def snapshots_dir(portfolio: str | None = None) -> Path:
    d = PF.portfolio_path(portfolio) / "snapshots"
    d.mkdir(parents=True, exist_ok=True)
    return d


def take_snapshot(force: bool = False) -> dict | None:
    """Save today's snapshot. No-op if today's already saved (unless force=True)."""
    today = date.today().isoformat()
    f = snapshots_dir() / f"{today}.json"
    if f.exists() and not force:
        return None

    snap = D.portfolio_snapshot()
    if snap.empty: return None

    import extras as EXTRAS
    totals = EXTRAS.portfolio_totals()

    data = {
        "date": today,
        "ts":   datetime.now().isoformat(),
        "totals": {k: float(v) if isinstance(v, (int, float)) else v
                   for k, v in totals.items()},
        "holdings": [
            {"ticker": r["Ticker"], "value_cad": round(r["Value CAD"], 2),
             "gain_pct": round(r["Gain %"], 2), "weight_pct": round(r["Weight %"], 2),
             "price": round(r["Price"], 4), "shares": r["Shares"]}
            for _, r in snap.iterrows()
        ],
    }
    json.dump(data, open(f, "w"), indent=2)
    return data


def list_snapshots(portfolio: str | None = None, limit: int = 365) -> list[str]:
    """Return sorted (most recent first) list of snapshot dates."""
    d = snapshots_dir(portfolio)
    snaps = sorted([f.stem for f in d.glob("*.json")], reverse=True)
    return snaps[:limit]


def load_snapshot(snap_date: str, portfolio: str | None = None) -> dict | None:
    f = snapshots_dir(portfolio) / f"{snap_date}.json"
    if not f.exists(): return None
    try: return json.load(open(f))
    except Exception: return None


def history_df(portfolio: str | None = None, days: int = 90) -> pd.DataFrame:
    """Build a time-series DataFrame of total value + invested + cash over time."""
    snaps = list_snapshots(portfolio)
    rows = []
    for d_str in snaps[:days]:
        snap = load_snapshot(d_str, portfolio)
        if not snap: continue
        t = snap["totals"]
        rows.append({
            "date":     d_str,
            "total":    t.get("total_value", 0),
            "invested": t.get("invested_value", 0),
            "cash":     t.get("cash", 0),
            "all_time_pl":  t.get("all_time_pl", 0),
            "all_time_pct": t.get("all_time_pct", 0),
        })
    if not rows: return pd.DataFrame()
    df = pd.DataFrame(rows).sort_values("date")
    df["date"] = pd.to_datetime(df["date"])
    return df


def position_history(ticker: str, portfolio: str | None = None, days: int = 90) -> pd.DataFrame:
    """Time-series for a specific holding's value + weight."""
    snaps = list_snapshots(portfolio)
    rows = []
    for d_str in snaps[:days]:
        snap = load_snapshot(d_str, portfolio)
        if not snap: continue
        for h in snap.get("holdings", []):
            if h["ticker"] == ticker:
                rows.append({"date": d_str, "value": h["value_cad"],
                             "weight": h["weight_pct"], "gain_pct": h["gain_pct"]})
                break
    if not rows: return pd.DataFrame()
    df = pd.DataFrame(rows).sort_values("date")
    df["date"] = pd.to_datetime(df["date"])
    return df


def diff_two_snapshots(d1: str, d2: str, portfolio: str | None = None) -> pd.DataFrame:
    """Compare two snapshots — see what changed between dates."""
    s1 = load_snapshot(d1, portfolio)
    s2 = load_snapshot(d2, portfolio)
    if not s1 or not s2: return pd.DataFrame()
    h1 = {h["ticker"]: h for h in s1["holdings"]}
    h2 = {h["ticker"]: h for h in s2["holdings"]}
    all_tickers = sorted(set(h1) | set(h2))
    rows = []
    for t in all_tickers:
        a = h1.get(t, {})
        b = h2.get(t, {})
        rows.append({
            "Ticker":     t,
            f"{d1} value":  round(a.get("value_cad", 0), 0),
            f"{d2} value":  round(b.get("value_cad", 0), 0),
            "Δ Value":    round(b.get("value_cad", 0) - a.get("value_cad", 0), 0),
            "Δ Weight %": round(b.get("weight_pct", 0) - a.get("weight_pct", 0), 2),
        })
    return pd.DataFrame(rows).sort_values("Δ Value", key=abs, ascending=False)
