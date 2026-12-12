"""
Technical signals: RSI, SMA crossovers, 52-week distance.
Combined into a rule-based BUY / HOLD / SELL tag per ticker.

NOT financial advice — these are mechanical indicators. Use as one input among many.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import json
import numpy as np
import pandas as pd

import data as D

import portfolios as _PF
def TARGETS_FILE(): return _PF.file_path("price_targets.json")


# ─── Target storage ───────────────────────────────────────────────────────────
def load_targets() -> dict:
    f = TARGETS_FILE()
    if f.exists():
        with open(f) as fh:
            return json.load(fh)
    return {}

def save_targets(t: dict):
    with open(TARGETS_FILE(), "w") as f:
        json.dump(t, f, indent=2)

def set_target(ticker: str, entry=None, sell=None, stop=None, notes=""):
    t = load_targets()
    t[ticker] = {"entry": entry, "sell": sell, "stop": stop, "notes": notes}
    save_targets(t)


# ─── Indicators ───────────────────────────────────────────────────────────────
def rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    gain = delta.where(delta > 0, 0).rolling(period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(period).mean()
    rs = gain / loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))

def sma(series: pd.Series, n: int) -> pd.Series:
    return series.rolling(n).mean()


# ─── Per-ticker signal ────────────────────────────────────────────────────────
@dataclass
class Signal:
    ticker: str
    price: float
    tag: str            # "BUY" | "HOLD" | "SELL" | "TRIM" | "—"
    score: int          # -3 (strong sell) to +3 (strong buy)
    rsi: float
    sma50: float
    sma200: float
    pct_from_52w_high: float
    pct_from_52w_low: float
    reasons: list[str]
    target_action: Optional[str] = None  # alert message if a user target is hit


def compute_signal(ticker: str, user_target: dict | None = None) -> Optional[Signal]:
    hist = D.history(ticker, period="1y")
    if hist.empty or "Close" not in hist:
        return None
    close = hist["Close"].dropna()
    if len(close) < 30:
        return None

    price = float(close.iloc[-1])
    r = rsi(close).iloc[-1]
    s50 = sma(close, 50).iloc[-1] if len(close) >= 50 else np.nan
    s200 = sma(close, 200).iloc[-1] if len(close) >= 200 else np.nan
    hi52 = float(close.max())
    lo52 = float(close.min())
    pct_hi = (price / hi52 - 1) * 100
    pct_lo = (price / lo52 - 1) * 100

    reasons = []
    score = 0

    # RSI
    if pd.notna(r):
        if r < 30:
            score += 1; reasons.append(f"RSI {r:.0f} oversold")
        elif r > 70:
            score -= 1; reasons.append(f"RSI {r:.0f} overbought")
        else:
            reasons.append(f"RSI {r:.0f} neutral")

    # Trend (price vs SMAs)
    if pd.notna(s50) and pd.notna(s200):
        if price > s50 > s200:
            score += 1; reasons.append("Uptrend (price>SMA50>SMA200)")
        elif price < s50 < s200:
            score -= 1; reasons.append("Downtrend (price<SMA50<SMA200)")
    elif pd.notna(s50):
        if price > s50:
            reasons.append("Above SMA50")
        else:
            reasons.append("Below SMA50")

    # 52w extremes
    if pct_hi > -3:
        score -= 1; reasons.append(f"Within 3% of 52w high")
    if pct_lo < 5:
        score += 1; reasons.append(f"Within 5% of 52w low")

    # User targets
    target_action = None
    if user_target:
        entry = user_target.get("entry")
        sell  = user_target.get("sell")
        stop  = user_target.get("stop")
        if entry is not None and price <= float(entry):
            target_action = f"🟢 BUY target hit (${price:.2f} ≤ ${entry:.2f})"
            score += 3
        if sell is not None and price >= float(sell):
            target_action = f"🔴 SELL target hit (${price:.2f} ≥ ${sell:.2f})"
            score -= 3
        if stop is not None and price <= float(stop):
            target_action = f"⛔ STOP-LOSS hit (${price:.2f} ≤ ${stop:.2f})"
            score -= 3

    # Final tag
    if score >= 2:    tag = "BUY"
    elif score == 1:  tag = "ACCUMULATE"
    elif score == 0:  tag = "HOLD"
    elif score == -1: tag = "TRIM"
    else:             tag = "SELL"

    if target_action and "SELL" in target_action:
        tag = "SELL"
    elif target_action and "BUY" in target_action:
        tag = "BUY"

    return Signal(
        ticker=ticker, price=price, tag=tag, score=score,
        rsi=float(r) if pd.notna(r) else 0.0,
        sma50=float(s50) if pd.notna(s50) else 0.0,
        sma200=float(s200) if pd.notna(s200) else 0.0,
        pct_from_52w_high=pct_hi, pct_from_52w_low=pct_lo,
        reasons=reasons, target_action=target_action,
    )


def all_signals() -> pd.DataFrame:
    """Compute signals for every holding."""
    p = D.load_portfolio()
    tgts = load_targets()
    rows = []
    for ticker in p:
        if p[ticker].get("shares", 0) == 0:
            continue
        s = compute_signal(ticker, tgts.get(ticker))
        if not s: continue
        rows.append({
            "Ticker": s.ticker, "Tag": s.tag, "Score": s.score,
            "Price": round(s.price, 2),
            "RSI": round(s.rsi, 1),
            "SMA50": round(s.sma50, 2),
            "SMA200": round(s.sma200, 2),
            "% from 52w High": round(s.pct_from_52w_high, 1),
            "% from 52w Low":  round(s.pct_from_52w_low, 1),
            "Reasons": "; ".join(s.reasons),
            "Target Alert": s.target_action or "",
        })
    return pd.DataFrame(rows).sort_values("Score", ascending=False) if rows else pd.DataFrame()
