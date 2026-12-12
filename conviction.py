"""
Conviction engine — a multi-factor technical verdict per holding.

Score runs −100 (max bearish) … +100 (max bullish) and maps to:
    STRONG SELL ≤ −30 < SELL ≤ −18 < TRIM ≤ −8 < HOLD < 8 ≤ ADD < 20 ≤ STRONG BUY
    A positive score on a stock BELOW its SMA200 becomes "SELL ON BOUNCE":
    washed out, likely to bounce — hold for now, sell into the bounce zone.

Factors (max contribution in brackets):
    Trend structure      [±30]  price / SMA50 / SMA200 stack + SMA200 slope
    Golden/death cross   [±10]  weighted by how recent the cross is
    MACD                 [±10]  histogram sign + direction
    RSI                  [±15]  overbought/oversold + price/RSI divergence
    Stretch vs SMA200    [±15]  where today's extension sits in the ticker's own 2y history
    Bollinger %B         [±5]
    Distribution days    [−10]  heavy-volume down days in last 25 sessions
    3-month momentum     [±10]
    Market danger        [−10]  optional penalty from crisis_radar when danger is high

Also returns a SELL ZONE (price band where the stock has historically been
overextended), an ATR chandelier trailing stop, and a trend-break level.

Mechanical rules — not financial advice.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import numpy as np
import pandas as pd

import data as D


# ─── Indicator helpers ────────────────────────────────────────────────────────
def sma(s: pd.Series, n: int) -> pd.Series:
    return s.rolling(n).mean()

def ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False).mean()

def rsi_wilder(s: pd.Series, n: int = 14) -> pd.Series:
    d = s.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    rs = up / dn.replace(0, np.nan)
    return 100 - 100 / (1 + rs)

def macd(s: pd.Series):
    line = ema(s, 12) - ema(s, 26)
    sig = ema(line, 9)
    return line, sig, line - sig

def atr(h: pd.DataFrame, n: int = 14) -> pd.Series:
    hi, lo, cl = h["High"], h["Low"], h["Close"]
    tr = pd.concat([hi - lo, (hi - cl.shift()).abs(), (lo - cl.shift()).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def _last_cross(fast: pd.Series, slow: pd.Series, lookback: int = 60):
    """Return ('golden'|'death', days_ago) for the most recent cross within lookback."""
    diff = (fast - slow).dropna()
    if len(diff) < 2:
        return None, None
    sign = np.sign(diff)
    flips = sign.ne(sign.shift()) & sign.shift().notna()
    idx = np.where(flips.values)[0]
    if not len(idx):
        return None, None
    i = idx[-1]
    days_ago = len(diff) - 1 - i
    if days_ago > lookback:
        return None, None
    return ("golden" if sign.iloc[i] > 0 else "death"), int(days_ago)


def _divergence(close: pd.Series, r: pd.Series):
    """Compare last 20 sessions vs the 40 before. Bearish = higher price high + lower RSI high."""
    if len(close) < 60:
        return None
    rec_c, pri_c = close.iloc[-20:], close.iloc[-60:-20]
    rec_r, pri_r = r.iloc[-20:], r.iloc[-60:-20]
    if rec_c.max() > pri_c.max() * 1.005 and rec_r.max() < pri_r.max() - 3:
        return "bearish"
    if rec_c.min() < pri_c.min() * 0.995 and rec_r.min() > pri_r.min() + 3:
        return "bullish"
    return None


# ─── Result ───────────────────────────────────────────────────────────────────
@dataclass
class Conviction:
    ticker: str
    price: float
    score: int
    verdict: str
    conviction: str            # "Very high" | "High" | "Moderate" | "Low"
    rsi: float
    sma20: float
    sma50: float
    sma200: float
    macd_hist: float
    stretch_pct: float         # % above/below SMA200
    stretch_pctile: float      # 0–100 vs own 2y history
    pct_from_high: float
    sell_zone_low: Optional[float]
    sell_zone_high: Optional[float]
    zone_kind: Optional[str]   # "take-profit" | "bounce" | None
    trailing_stop: Optional[float]
    trend_break: Optional[float]
    drop_risk: int = 0         # 0–100 big-drop risk gauge (see backtest calibration)
    bull: list = field(default_factory=list)
    bear: list = field(default_factory=list)
    components: dict = field(default_factory=dict)
    close: Optional[pd.Series] = None   # for charting


def verdict_for(score: int) -> str:
    if score <= -30: return "STRONG SELL"
    if score <= -18: return "SELL"
    if score <= -8:  return "TRIM"
    if score < 8:    return "HOLD"
    if score < 20:   return "ADD"
    return "STRONG BUY"

def conviction_level(score: int) -> str:
    a = abs(score)
    if a >= 35: return "Very high"
    if a >= 22: return "High"
    if a >= 12: return "Moderate"
    return "Low"

VERDICT_COLORS = {
    "STRONG SELL": "#b71c1c", "SELL": "#e53935", "TRIM": "#fb8c00",
    "SELL ON BOUNCE": "#7e57c2",
    "HOLD": "#757575", "ADD": "#43a047", "STRONG BUY": "#1b5e20",
}


# ─── Core ─────────────────────────────────────────────────────────────────────
def analyze(ticker: str, hist: pd.DataFrame | None = None,
            market_danger: float | None = None) -> Optional[Conviction]:
    h = hist if hist is not None else D.history(ticker, period="2y")
    if h is None or h.empty or "Close" not in h:
        return None
    h = h.dropna(subset=["Close"])
    close = h["Close"]
    if len(close) < 60:
        return None

    price = float(close.iloc[-1])
    s20, s50, s200 = sma(close, 20), sma(close, 50), sma(close, 200)
    r = rsi_wilder(close)
    _, _, mh = macd(close)
    a = atr(h) if {"High", "Low"}.issubset(h.columns) else close.diff().abs().rolling(14).mean()

    v20, v50 = s20.iloc[-1], s50.iloc[-1]
    v200 = s200.iloc[-1] if len(close) >= 200 else np.nan
    rv = float(r.iloc[-1])

    bull, bear, comp = [], [], {}
    _w = {}   # reason text -> weight, used to rank the "top reason"
    def B(txt, w): bull.append(txt); _w[txt] = w
    def S(txt, w): bear.append(txt); _w[txt] = w

    # v2 scoring — rebuilt from the walk-forward backtest (conviction_backtest.py).
    # Findings: on a 60-day horizon, oversold stocks in downtrends BOUNCE
    # (+6% vs normal), while rallies to RSI 60+ inside a downtrend LAG and carry
    # the highest crash risk. Momentum / heavy-volume selling were contrarian.
    # So the score is about TIMING (sell into strength in broken charts, don't
    # dump into washouts) and the trend sets the backdrop.
    down = pd.notna(v200) and price < v200

    # 1. Trend backdrop (±12)
    t = 0
    if pd.notna(v200):
        if price > v200: t += 6; B("Price above SMA200 (long-term uptrend)", 6)
        else:            t -= 6; S("Price below SMA200 (long-term downtrend)", 6)
        if v50 > v200:   t += 6
        else:            t -= 6; S("SMA50 below SMA200", 5)
    comp["Trend"] = t

    # 2. Timing — trend-conditional RSI (±25)
    tm = 0
    if down:
        if rv >= 70:   tm = -25; S(f"RSI {rv:.0f} rally inside a downtrend — classic bounce to sell into", 25)
        elif rv >= 60: tm = -15; S(f"RSI {rv:.0f} — bouncing into resistance while below SMA200", 15)
        elif rv <= 30: tm = 15;  B(f"RSI {rv:.0f} washout — historically bounces; don't sell into this", 15)
        elif rv <= 40: tm = 6;   B(f"RSI {rv:.0f} — oversold in downtrend, wait for a bounce to sell", 6)
    else:
        if rv >= 75:   tm = -6;  S(f"RSI {rv:.0f} — very overbought", 6)
        elif rv <= 35: tm = 8;   B(f"RSI {rv:.0f} — pullback inside an uptrend", 8)
    div = _divergence(close, r)
    if div == "bearish": tm -= 5; S("Bearish RSI divergence (new price high, weaker momentum)", 7)
    if div == "bullish": tm += 5; B("Bullish RSI divergence (new price low, stronger momentum)", 7)
    comp["Timing"] = int(np.clip(tm, -25, 25))

    # 3. Stretch vs SMA200 (±8)
    st_ = 0
    stretch_series = (close / s200 - 1).dropna()
    stretch = float(stretch_series.iloc[-1]) if len(stretch_series) else 0.0
    pctile = float((stretch_series < stretch).mean() * 100) if len(stretch_series) > 30 else 50.0
    if pctile >= 95:   st_ = -8; S(f"Stretched {stretch*100:+.0f}% over SMA200 — top 5% of its 2y range", 8)
    elif pctile <= 5:
        st_ = 8
        if stretch >= 0:
            B(f"Pulled back to {stretch*100:+.0f}% over SMA200 — smallest cushion in 2 years", 8)
        else:
            B(f"Washed out {stretch*100:+.0f}% vs SMA200 — bottom 5% of its range", 8)
    comp["Stretch"] = st_

    # 4. Recent cross (±6) — golden crosses were followed by fewer big drops
    c = 0
    kind, ago = _last_cross(s50, s200)
    if kind:
        c = round((6 if kind == "golden" else -4) * (1 - ago / 60))
        (B if kind == "golden" else S)(f"{kind.title()} cross {ago} sessions ago", abs(c) + 1)
    comp["Cross"] = c

    # 5. Bollinger %B (±5) — closes outside the bands mean-revert
    sd = close.rolling(20).std().iloc[-1]
    pb = (price - (v20 - 2 * sd)) / (4 * sd) if sd else 0.5
    b = -5 if pb > 1 else (5 if pb < 0 else 0)
    if pb > 1: S("Closed above upper Bollinger band", 5)
    if pb < 0: B("Closed below lower Bollinger band", 5)
    comp["Bollinger"] = b

    # 6. Market danger penalty (−10)
    md = 0
    if market_danger is not None and market_danger >= 50:
        md = -int(round(min(10, (market_danger - 50) / 3)))
        if md: S(f"Market Danger Index at {market_danger:.0f}/100", abs(md) + 4)
    comp["Market"] = md

    # ─── Drop risk (0–100): odds-of-a-big-drop gauge, separate from timing ──
    risk = 0
    r3 = price / close.iloc[-64] - 1 if len(close) > 63 else 0.0
    a_pct = float(a.iloc[-1] / price) if pd.notna(a.iloc[-1]) and price else 0.0
    if down:                              risk += 25
    if pd.notna(v200) and v50 < v200:     risk += 10
    if abs(r3) > 0.30:                    risk += 25
    elif abs(r3) > 0.15:                  risk += 15
    if a_pct > 0.05:                      risk += 25
    elif a_pct > 0.03:                    risk += 15
    n_dist = 0
    if "Volume" in h and h["Volume"].iloc[-25:].sum() > 0:
        vol = h["Volume"]
        n_dist = int(((close.pct_change() < -0.002) & (vol > vol.rolling(50).mean() * 1.2)).iloc[-25:].sum())
        if n_dist >= 5: risk += 10
    if kind == "golden":                  risk -= 10
    drop_risk = int(np.clip(risk, 0, 100))
    if n_dist >= 5:
        S(f"{n_dist} heavy-volume down days in 25 sessions (raises drop risk)", 3)
    hv = float(mh.iloc[-1])

    score = int(np.clip(sum(comp.values()), -100, 100))

    # ─── Levels ──────────────────────────────────────────────────────────────
    zl = zh = None
    zone_kind = None
    if pd.notna(v200) and price < v200:
        # Downtrend: the useful level is where to SELL THE BOUNCE — the
        # SMA50/SMA200 resistance band that rallies tend to fail at.
        lo_, hi_ = sorted([float(v50), float(v200)])
        zl, zh, zone_kind = max(lo_, price), hi_, "bounce"
        if zh <= price:
            zl = zh = None
    elif pd.notna(v200) and len(stretch_series) > 60:
        # Uptrend: TAKE-PROFIT where extension vs SMA200 is historically extreme.
        zl = float(v200 * (1 + np.percentile(stretch_series, 85)))
        zh = float(v200 * (1 + np.percentile(stretch_series, 95)))
        zone_kind = "take-profit"
    a_last = float(a.iloc[-1]) if pd.notna(a.iloc[-1]) else None
    hi_col = h["High"] if "High" in h else close
    trail = float(hi_col.iloc[-22:].max() - 3 * a_last) if a_last else None
    if price > v50:
        brk = float(v50)
    elif pd.notna(v200) and price > v200:
        brk = float(v200)
    else:
        brk = None

    bull.sort(key=lambda x: -_w.get(x, 0))
    bear.sort(key=lambda x: -_w.get(x, 0))
    hi52 = float(close.iloc[-252:].max())
    return Conviction(
        ticker=ticker, price=price, score=score,
        verdict=("SELL ON BOUNCE" if down and score >= 8 else verdict_for(score)),
        conviction=conviction_level(score),
        rsi=rv, sma20=float(v20), sma50=float(v50),
        sma200=float(v200) if pd.notna(v200) else 0.0,
        macd_hist=float(hv), stretch_pct=stretch * 100 if pd.notna(v200) else float("nan"), stretch_pctile=pctile,
        pct_from_high=(price / hi52 - 1) * 100,
        sell_zone_low=zl, sell_zone_high=zh, zone_kind=zone_kind, drop_risk=drop_risk, trailing_stop=trail, trend_break=brk,
        bull=bull, bear=bear, components=comp, close=close,
    )


def portfolio_convictions(market_danger: float | None = None,
                          holdings: dict | None = None) -> pd.DataFrame:
    """Run the engine over every holding (defaults to the saved portfolio)."""
    p = holdings if holdings is not None else D.load_portfolio()
    D.prefetch_history([t for t, pos in p.items()
                        if float(pos.get("shares", 0) or 0) and pos.get("manual_value_cad") is None],
                       period="2y")
    rows = []
    for t, pos in p.items():
        if float(pos.get("shares", 0)) == 0 or pos.get("manual_value_cad") is not None:
            continue
        c = analyze(t, market_danger=market_danger)
        if not c:
            continue
        cost = float(pos.get("avg_cost", 0) or 0)
        zone = ""
        if c.sell_zone_low:
            zone = ("IN ZONE" if c.price >= c.sell_zone_low
                    else f"{(c.sell_zone_low / c.price - 1) * 100:+.1f}% away")
        stop_state = ""
        if c.trailing_stop:
            stop_state = "BROKEN" if c.price < c.trailing_stop else \
                         f"{(c.trailing_stop / c.price - 1) * 100:.1f}%"
        rows.append({
            "Ticker": t,
            "Verdict": c.verdict,
            "Score": c.score,
            "Conviction": c.conviction,
            "Price": round(c.price, 2),
            "Gain %": round((c.price / cost - 1) * 100, 1) if cost else None,
            "Drop risk": c.drop_risk,
            "RSI": round(c.rsi, 0),
            "vs SMA200 %": round(c.stretch_pct, 1) if pd.notna(c.stretch_pct) else None,
            "Zone type": {"take-profit": "Take profit", "bounce": "Sell the bounce"}.get(c.zone_kind, "—"),
            "Sell zone": (f"${c.sell_zone_low:,.2f}–${c.sell_zone_high:,.2f}"
                          if c.sell_zone_low else "—"),
            "To zone": zone,
            "Trailing stop": round(c.trailing_stop, 2) if c.trailing_stop else None,
            "Stop": stop_state,
            "Top reason": (c.bear[0] if c.score < 0 and c.bear
                           else c.bull[0] if c.bull else (c.bear[0] if c.bear else "")),
        })
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows).sort_values("Score").reset_index(drop=True)
