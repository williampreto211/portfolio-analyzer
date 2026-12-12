"""
Action History — closes the feedback loop.

Every time the Action List builds, we snapshot the top actions with price + date.
Later, we can compute "what would have happened if you had followed":
  - BUY @ $X → today's price = +/- Y%
  - SELL @ $X → today's price (lower = good call, higher = should have held)

Helps you spot your blind spots: do you ignore SELLs? Do you chase BUYs?
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

import data as D

ROOT = Path(__file__).parent
import portfolios as _PF
def HISTORY_FILE(): return _PF.file_path("action_history.json")


def _load() -> list[dict]:
    f = HISTORY_FILE()
    if f.exists():
        try: return json.load(open(f))
        except Exception: return []
    return []


def _save(data: list[dict]):
    with open(HISTORY_FILE(), "w") as f:
        json.dump(data, f, indent=2, default=str)


def log_actions(actions: list) -> int:
    """Snapshot today's actions to disk. Dedupes within 24h per ticker+action."""
    hist = _load()
    today = date.today().isoformat()
    cutoff = (date.today() - timedelta(days=1)).isoformat()

    # Build dedupe set of recent records
    recent_keys = {
        f"{r['date']}:{r['ticker']}:{r['action']}"
        for r in hist if r.get("date", "") >= cutoff
    }

    added = 0
    for a in actions:
        key = f"{today}:{a.ticker}:{a.action}"
        if key in recent_keys: continue
        hist.append({
            "date":       today,
            "ticker":     a.ticker,
            "action":     a.action,
            "price_at_signal": round(a.price_now, 4),
            "urgency":    a.urgency,
            "reason":     (a.why or "")[:200],
            "earnings_in_days": a.earnings_in_days,
            "user_action":    "pending",   # "taken" | "skipped" | "pending"
            "outcome_pct":    None,
            "outcome_checked": None,
        })
        added += 1

    _save(hist)
    return added


def mark_user_action(idx: int, taken: bool):
    """Mark whether the user actually followed a logged action."""
    hist = _load()
    if 0 <= idx < len(hist):
        hist[idx]["user_action"] = "taken" if taken else "skipped"
        _save(hist)


def compute_outcomes(refresh: bool = False) -> int:
    """For every historical action older than 7 days, check current price vs
    the action's price-at-signal. Update outcome_pct on each record."""
    hist = _load()
    today = date.today()
    updated = 0
    for r in hist:
        try:
            d = datetime.fromisoformat(str(r["date"])).date()
        except Exception:
            continue
        if (today - d).days < 7: continue
        if r.get("outcome_pct") is not None and not refresh: continue
        price_now = D.get_price(r["ticker"]) or 0
        if not price_now: continue
        if r["action"] in ("BUY", "ADD"):
            # Good outcome = stock went up after the BUY signal
            pct = (price_now / r["price_at_signal"] - 1) * 100
        elif r["action"] in ("SELL", "TRIM", "STOP"):
            # Good outcome = stock went DOWN after SELL signal
            pct = (r["price_at_signal"] / price_now - 1) * 100
        else:
            pct = (price_now / r["price_at_signal"] - 1) * 100
        r["outcome_pct"] = round(pct, 2)
        r["outcome_checked"] = today.isoformat()
        updated += 1
    _save(hist)
    return updated


def stats(days_back: int = 90) -> dict:
    """Aggregate stats: how good were the signals over the last N days?"""
    hist = _load()
    cutoff = (date.today() - timedelta(days=days_back)).isoformat()
    recent = [r for r in hist if r.get("date", "") >= cutoff and r.get("outcome_pct") is not None]
    if not recent:
        return {"n": 0, "note": "No outcomes computed yet — need actions 7+ days old."}
    df = pd.DataFrame(recent)
    by_action = df.groupby("action")["outcome_pct"].agg(["mean", "count"]).to_dict("index")
    overall = float(df["outcome_pct"].mean())
    hit_rate = (df["outcome_pct"] > 0).sum() / len(df) * 100
    return {
        "n": len(recent), "overall_mean_pct": round(overall, 2),
        "hit_rate_pct": round(hit_rate, 1),
        "by_action": {k: {"mean": round(v["mean"], 2), "count": int(v["count"])} for k, v in by_action.items()},
    }


def history_df() -> pd.DataFrame:
    """Return all history as DataFrame for display."""
    hist = _load()
    if not hist: return pd.DataFrame()
    df = pd.DataFrame(hist)
    return df.sort_values("date", ascending=False)
