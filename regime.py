"""
Volatility regime classifier + anomaly detector.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

import risk as RISK


REGIMES = [
    ("Calm",     0,  12, "🟢", "Vol below 12% — complacent regime, suitable for trend-following"),
    ("Normal",  12,  20, "🔵", "Average volatility — standard market conditions"),
    ("Elevated",20,  30, "🟡", "Volatility above average — tighten stops, reduce position sizes"),
    ("High",    30,  45, "🟠", "High vol regime — defensive posture, raise cash, avoid leverage"),
    ("Panic",   45, 999, "🔴", "Panic / crisis — historically near-term BUY opportunities for long-term holders"),
]


@dataclass
class RegimeReading:
    vol_pct: float
    regime: str
    emoji: str
    description: str
    rolling_60d: list[float]


def classify_regime(period: str = "3mo") -> RegimeReading:
    rets = RISK.portfolio_daily_returns(period)
    if rets.empty:
        return RegimeReading(0, "Unknown", "⚪", "Insufficient data.", [])
    # Annualized 21-day rolling vol
    rolling = (rets.rolling(21).std() * np.sqrt(252) * 100).dropna()
    if rolling.empty:
        return RegimeReading(0, "Unknown", "⚪", "Insufficient data.", [])
    current = float(rolling.iloc[-1])
    for name, lo, hi, emoji, desc in REGIMES:
        if lo <= current < hi:
            return RegimeReading(current, name, emoji, desc,
                                  rolling.tail(60).round(2).tolist())
    return RegimeReading(current, "Unknown", "⚪", "—", rolling.tail(60).round(2).tolist())


@dataclass
class Anomaly:
    date: str
    return_pct: float
    z_score: float
    flavor: str        # "up" | "down"
    note: str


def detect_anomalies(period: str = "6mo", z_threshold: float = 2.5) -> list[Anomaly]:
    """Find days where portfolio return deviated > z_threshold sigmas from normal."""
    rets = RISK.portfolio_daily_returns(period)
    if rets.empty or len(rets) < 30:
        return []
    rolling_mean = rets.rolling(30).mean()
    rolling_std = rets.rolling(30).std()
    z = (rets - rolling_mean) / rolling_std
    out: list[Anomaly] = []
    for d, zv in z.items():
        if pd.isna(zv) or abs(zv) < z_threshold:
            continue
        out.append(Anomaly(
            date=str(d.date()) if hasattr(d, "date") else str(d),
            return_pct=float(rets.loc[d] * 100),
            z_score=float(zv),
            flavor="up" if zv > 0 else "down",
            note=("Unusually strong day — check for catalyst" if zv > 0
                  else "Unusually weak day — review for broken setups"),
        ))
    return out[-15:]    # last 15


def market_regime_compare() -> dict:
    """Compare your portfolio vol to TSX + S&P 500 + VIX."""
    import data as D
    import yfinance as yf
    out = {"portfolio": classify_regime("3mo").vol_pct}
    try:
        vix = yf.Ticker("^VIX").history(period="1mo")["Close"].iloc[-1]
        out["VIX"] = float(vix)
    except Exception:
        out["VIX"] = None
    for name, ticker in [("S&P 500", "^GSPC"), ("TSX", "^GSPTSE")]:
        try:
            h = yf.Ticker(ticker).history(period="3mo")
            rets = h["Close"].pct_change().dropna()
            out[name] = float(rets.std() * np.sqrt(252) * 100)
        except Exception:
            out[name] = None
    return out
