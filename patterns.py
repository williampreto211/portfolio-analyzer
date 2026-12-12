"""
Candlestick pattern detection on OHLC data.

Patterns implemented:
  Single-candle:   doji, hammer, shooting star, marubozu
  Two-candle:      bullish engulfing, bearish engulfing
  Three-candle:    morning star, evening star
  Levels:          support/resistance pivots, breakouts/breakdowns
  Volume:          volume spikes vs 20-day average

Bias: every pattern returns a direction (+1 bullish, -1 bearish, 0 neutral)
and a confidence score (0-1). Combine in ideas.py.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List

import pandas as pd


@dataclass
class Pattern:
    name: str
    direction: int          # +1 bull, -1 bear, 0 neutral
    confidence: float       # 0..1
    detail: str


# ─── Helpers ──────────────────────────────────────────────────────────────────
def _body(row):       return abs(row["Close"] - row["Open"])
def _range(row):      return row["High"] - row["Low"]
def _upper(row):      return row["High"] - max(row["Open"], row["Close"])
def _lower(row):      return min(row["Open"], row["Close"]) - row["Low"]
def _green(row):      return row["Close"] > row["Open"]
def _red(row):        return row["Close"] < row["Open"]


# ─── Single-candle ────────────────────────────────────────────────────────────
def detect_doji(c, prev_trend: int) -> Pattern | None:
    body, rng = _body(c), _range(c)
    if rng == 0: return None
    if body <= 0.1 * rng:
        return Pattern("Doji", -prev_trend if prev_trend else 0, 0.4,
                       "Indecision — open ≈ close. Often a reversal warning after a trend.")
    return None

def detect_hammer(c, prev_trend: int) -> Pattern | None:
    body, rng = _body(c), _range(c)
    if rng == 0 or body == 0: return None
    upper, lower = _upper(c), _lower(c)
    if lower >= 2 * body and upper <= 0.3 * body and prev_trend < 0:
        return Pattern("Hammer", +1, 0.7,
                       "Long lower wick after downtrend — bullish rejection of lows.")
    return None

def detect_shooting_star(c, prev_trend: int) -> Pattern | None:
    body, rng = _body(c), _range(c)
    if rng == 0 or body == 0: return None
    upper, lower = _upper(c), _lower(c)
    if upper >= 2 * body and lower <= 0.3 * body and prev_trend > 0:
        return Pattern("Shooting Star", -1, 0.7,
                       "Long upper wick after uptrend — bearish rejection of highs.")
    return None

def detect_marubozu(c) -> Pattern | None:
    body, rng = _body(c), _range(c)
    if rng == 0: return None
    if body >= 0.95 * rng:
        if _green(c):
            return Pattern("Bullish Marubozu", +1, 0.5,
                           "Full-body green candle — strong buying pressure.")
        if _red(c):
            return Pattern("Bearish Marubozu", -1, 0.5,
                           "Full-body red candle — strong selling pressure.")
    return None


# ─── Two-candle ───────────────────────────────────────────────────────────────
def detect_bullish_engulfing(prev, cur) -> Pattern | None:
    if _red(prev) and _green(cur) \
            and cur["Open"] <= prev["Close"] and cur["Close"] >= prev["Open"] \
            and _body(cur) > _body(prev):
        return Pattern("Bullish Engulfing", +1, 0.85,
                       "Green candle fully engulfs prior red — strong reversal signal.")
    return None

def detect_bearish_engulfing(prev, cur) -> Pattern | None:
    if _green(prev) and _red(cur) \
            and cur["Open"] >= prev["Close"] and cur["Close"] <= prev["Open"] \
            and _body(cur) > _body(prev):
        return Pattern("Bearish Engulfing", -1, 0.85,
                       "Red candle fully engulfs prior green — strong reversal signal.")
    return None


# ─── Three-candle ─────────────────────────────────────────────────────────────
def detect_morning_star(c1, c2, c3) -> Pattern | None:
    if _red(c1) and _body(c2) < _body(c1) * 0.4 and _green(c3) \
            and c3["Close"] > (c1["Open"] + c1["Close"]) / 2:
        return Pattern("Morning Star", +1, 0.9,
                       "Three-candle bullish reversal — long red, indecision, long green.")
    return None

def detect_evening_star(c1, c2, c3) -> Pattern | None:
    if _green(c1) and _body(c2) < _body(c1) * 0.4 and _red(c3) \
            and c3["Close"] < (c1["Open"] + c1["Close"]) / 2:
        return Pattern("Evening Star", -1, 0.9,
                       "Three-candle bearish reversal — long green, indecision, long red.")
    return None


# ─── Volume + levels ──────────────────────────────────────────────────────────
def detect_volume_spike(hist: pd.DataFrame) -> Pattern | None:
    if "Volume" not in hist or len(hist) < 21: return None
    vol = hist["Volume"].iloc[-1]
    avg = hist["Volume"].iloc[-21:-1].mean()
    if avg == 0: return None
    ratio = vol / avg
    if ratio >= 2.5:
        direction = +1 if _green(hist.iloc[-1]) else -1
        return Pattern("Volume Spike", direction, min(0.8, ratio / 5),
                       f"Today's volume {ratio:.1f}× 20-day avg — institutional interest.")
    return None

def support_resistance(hist: pd.DataFrame, lookback: int = 60):
    """Returns (support, resistance) levels from recent pivots."""
    if len(hist) < lookback: return None, None
    recent = hist.iloc[-lookback:]
    return float(recent["Low"].quantile(0.10)), float(recent["High"].quantile(0.90))

def detect_breakout(hist: pd.DataFrame) -> Pattern | None:
    s, r = support_resistance(hist)
    if r is None: return None
    price = hist["Close"].iloc[-1]
    prev_price = hist["Close"].iloc[-2] if len(hist) > 1 else price
    if price > r and prev_price <= r:
        return Pattern("Resistance Breakout", +1, 0.7,
                       f"Closed above ~${r:.2f} resistance — continuation likely if volume confirms.")
    if price < s and prev_price >= s:
        return Pattern("Support Breakdown", -1, 0.7,
                       f"Closed below ~${s:.2f} support — risk of further decline.")
    return None


# ─── Master detector ──────────────────────────────────────────────────────────
def detect_all(hist: pd.DataFrame) -> List[Pattern]:
    """Run every detector on the latest candles, return found patterns."""
    if hist.empty or len(hist) < 5: return []
    out: List[Pattern] = []
    cur = hist.iloc[-1]

    # Recent 5-day trend direction
    closes = hist["Close"].iloc[-6:-1]
    prev_trend = 1 if closes.iloc[-1] > closes.iloc[0] else -1

    for fn in (detect_marubozu, lambda c: detect_doji(c, prev_trend),
               lambda c: detect_hammer(c, prev_trend),
               lambda c: detect_shooting_star(c, prev_trend)):
        p = fn(cur) if fn.__name__ != "<lambda>" else fn(cur)
        if p: out.append(p)

    # Two-candle
    if len(hist) >= 2:
        prev = hist.iloc[-2]
        for fn in (detect_bullish_engulfing, detect_bearish_engulfing):
            p = fn(prev, cur)
            if p: out.append(p)

    # Three-candle
    if len(hist) >= 3:
        c1, c2, c3 = hist.iloc[-3], hist.iloc[-2], hist.iloc[-1]
        for fn in (detect_morning_star, detect_evening_star):
            p = fn(c1, c2, c3)
            if p: out.append(p)

    # Volume + breakout
    for fn in (detect_volume_spike, detect_breakout):
        p = fn(hist)
        if p: out.append(p)

    return out


def pattern_score(hist: pd.DataFrame) -> tuple[int, list[Pattern]]:
    """Aggregate score = sum(direction × confidence × 2) for found patterns. Clipped to [-3, +3]."""
    pats = detect_all(hist)
    raw = sum(p.direction * p.confidence * 2 for p in pats)
    return int(max(-3, min(3, round(raw)))), pats
