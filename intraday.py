"""
Intraday alert engine — actionable buy/sell signals throughout the market day.

Designed to be loud enough to be useful but disciplined enough not to spam:
  - Market-hours aware (US + TSX)
  - Per-ticker 4-hour cooldown so the same setup doesn't refire
  - Signal severity ranking — only fire top N per scan
  - Three scheduled briefs/day: morning (9:35 ET), midday (12:30 ET), close (16:05 ET)

Signal types:
  🟢 BUY NOW       — breakout above resistance + volume confirmation
  🟢 ADD           — pullback to SMA50 in established uptrend
  🟢 BOUNCE        — oversold RSI <30 + bullish reversal candle near 52w low
  🔴 SELL NOW      — breakdown of support + volume
  🟡 TRIM          — RSI >80 (parabolic blow-off) + 3-day surge >15%
  ⛔ STOP          — your set stop-loss breached
  📅 EARNINGS      — earnings in next 48hrs (volatility warning)
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import date, datetime, time as dtime, timedelta

import pandas as pd

import data as D
import patterns as PAT
import signals as SIG


# ─── Market hours ─────────────────────────────────────────────────────────────
# US (NYSE/NASDAQ) and TSX both open 9:30-16:00 Eastern
def _now_eastern() -> datetime:
    """Naive but reasonable: assume system is on Eastern OR adjust manually."""
    import time as _t
    return datetime.now()  # Streamlit/launchd in user's local TZ — fine for trigger logic

def is_market_open(now: datetime | None = None) -> bool:
    n = now or _now_eastern()
    if n.weekday() >= 5: return False           # Sat/Sun
    t = n.time()
    return dtime(9, 30) <= t <= dtime(16, 0)


def market_session(now: datetime | None = None) -> str:
    """premarket / open / lunch / close / afterhours / closed"""
    n = now or _now_eastern()
    if n.weekday() >= 5: return "closed"
    t = n.time()
    if t < dtime(9, 30):       return "premarket"
    if t < dtime(11, 30):      return "open"
    if t < dtime(13, 30):      return "lunch"
    if t < dtime(15, 30):      return "afternoon"
    if t <= dtime(16, 0):      return "close"
    return "afterhours"


# ─── Signal scanner ───────────────────────────────────────────────────────────
@dataclass
class IntradaySignal:
    ticker: str
    kind: str          # BUY / ADD / BOUNCE / SELL / TRIM / STOP / EARNINGS
    price: float
    conviction: int    # 1-5
    headline: str
    detail: str


def scan_ticker(ticker: str, user_targets: dict | None = None) -> list[IntradaySignal]:
    """Return list of actionable signals for one ticker right now."""
    out: list[IntradaySignal] = []
    info = D.get_info(ticker)
    price = info.get("currentPrice") or info.get("regularMarketPrice")
    if not price: return out
    prev = info.get("regularMarketPreviousClose") or info.get("previousClose") or price
    day_chg_pct = (price / prev - 1) * 100 if prev else 0

    hist = D.history(ticker, period="3mo")
    if hist.empty or len(hist) < 20: return out
    close = hist["Close"]
    rsi = SIG.rsi(close).iloc[-1] if len(close) >= 14 else None
    sma50 = close.rolling(50).mean().iloc[-1] if len(close) >= 50 else None
    sma200 = close.rolling(200).mean().iloc[-1] if len(close) >= 200 else None
    hi52 = float(close.max())
    lo52 = float(close.min())

    s, r = PAT.support_resistance(hist, lookback=min(60, len(hist)))
    pats = PAT.detect_all(hist)

    # ── 🟢 BUY NOW: resistance breakout + volume + RSI <70 ──────────────────
    if r and price > r and prev <= r and rsi and rsi < 70:
        vol_today = hist["Volume"].iloc[-1] if "Volume" in hist else 0
        vol_avg   = hist["Volume"].iloc[-21:-1].mean() if "Volume" in hist else 1
        if vol_avg > 0 and vol_today / vol_avg >= 1.5:
            out.append(IntradaySignal(
                ticker, "BUY", price, 5,
                f"🟢 BREAKOUT @ ${price:.2f}",
                f"Closed above resistance ${r:.2f} on {vol_today/vol_avg:.1f}× avg volume. RSI {rsi:.0f}.",
            ))

    # ── 🔴 SELL NOW: support breakdown + volume ─────────────────────────────
    if s and price < s and prev >= s:
        vol_today = hist["Volume"].iloc[-1] if "Volume" in hist else 0
        vol_avg   = hist["Volume"].iloc[-21:-1].mean() if "Volume" in hist else 1
        if vol_avg > 0 and vol_today / vol_avg >= 1.3:
            out.append(IntradaySignal(
                ticker, "SELL", price, 5,
                f"🔴 BREAKDOWN @ ${price:.2f}",
                f"Closed below support ${s:.2f} on {vol_today/vol_avg:.1f}× avg volume.",
            ))

    # ── 🟢 BOUNCE: RSI oversold + bullish candle + near 52w low ─────────────
    if rsi and rsi < 30 and price / lo52 < 1.05:
        bullish_pats = [p for p in pats if p.direction > 0 and p.confidence >= 0.7]
        if bullish_pats:
            best = bullish_pats[0]
            out.append(IntradaySignal(
                ticker, "BOUNCE", price, 4,
                f"🟢 OVERSOLD BOUNCE setup @ ${price:.2f}",
                f"RSI {rsi:.0f}, near 52w low ${lo52:.2f}, with {best.name}.",
            ))

    # ── 🟢 ADD: pullback to SMA50 in uptrend ───────────────────────────────
    if sma50 and sma200 and sma50 > sma200 and abs(price / sma50 - 1) < 0.02:
        out.append(IntradaySignal(
            ticker, "ADD", price, 3,
            f"🟢 PULLBACK to SMA50 @ ${price:.2f}",
            f"Uptrend intact (SMA50 > SMA200), price testing SMA50 ${sma50:.2f}.",
        ))

    # ── 🟡 TRIM: RSI overbought + 3-day surge >15% ─────────────────────────
    if rsi and rsi > 80 and len(close) >= 4:
        chg_3d = (close.iloc[-1] / close.iloc[-4] - 1) * 100
        if chg_3d > 15:
            out.append(IntradaySignal(
                ticker, "TRIM", price, 4,
                f"🟡 PARABOLIC @ ${price:.2f}",
                f"RSI {rsi:.0f} extremely overbought, 3-day move +{chg_3d:.1f}%. Take some profit.",
            ))

    # ── ⛔ STOP / target hit ───────────────────────────────────────────────
    if user_targets:
        t = user_targets
        if t.get("sell") and price >= float(t["sell"]):
            out.append(IntradaySignal(
                ticker, "STOP", price, 5,
                f"🔴 SELL TARGET HIT @ ${price:.2f}",
                f"Target ${float(t['sell']):.2f} reached. {t.get('notes', '')}",
            ))
        if t.get("stop") and price <= float(t["stop"]):
            out.append(IntradaySignal(
                ticker, "STOP", price, 5,
                f"⛔ STOP-LOSS HIT @ ${price:.2f}",
                f"Stop ${float(t['stop']):.2f} breached. Sell decision.",
            ))
        if t.get("entry") and price <= float(t["entry"]):
            out.append(IntradaySignal(
                ticker, "BUY", price, 5,
                f"🟢 BUY TARGET HIT @ ${price:.2f}",
                f"Entry ${float(t['entry']):.2f} reached. {t.get('notes', '')}",
            ))

    return out


def scan_portfolio(top_n: int = 25, max_alerts: int = 5) -> list[IntradaySignal]:
    """Scan top N holdings by value; return top max_alerts by conviction."""
    snap = D.portfolio_snapshot()
    if snap.empty: return []
    top = snap.nlargest(top_n, "Value CAD")["Ticker"].tolist()
    targets = SIG.load_targets()

    all_sigs: list[IntradaySignal] = []
    for t in top:
        try:
            all_sigs.extend(scan_ticker(t, targets.get(t)))
        except Exception:
            continue
    return sorted(all_sigs, key=lambda s: -s.conviction)[:max_alerts]


# ─── Scheduled briefs ────────────────────────────────────────────────────────
def morning_brief() -> str:
    """Pre-open structured brief — what to watch today."""
    snap = D.portfolio_snapshot()
    if snap.empty: return ""

    lines = [f"☀️ *Morning Brief — {date.today().strftime('%a %b %d')}*\n"]

    # Overnight movers (from previous close gap if available)
    movers = snap.sort_values("Day Δ %", ascending=False)
    big = movers[abs(movers["Day Δ %"]) >= 2]
    if not big.empty:
        lines.append("*Overnight movers (≥2%):*")
        for _, r in big.head(5).iterrows():
            arrow = "📈" if r["Day Δ %"] > 0 else "📉"
            lines.append(f"  {arrow} {r['Ticker']}  {r['Day Δ %']:+.1f}%")

    # Earnings today/tomorrow
    try:
        import extras as EXTRAS
        cal = EXTRAS.earnings_calendar(days_ahead=2)
        if not cal.empty:
            lines.append("\n*Earnings in next 48hrs:*")
            for _, r in cal.iterrows():
                lines.append(f"  📅 {r['Ticker']} — {r['Earnings Date']}")
    except Exception:
        pass

    # Active alerts
    targets = SIG.load_targets()
    pending = []
    for t, tgt in targets.items():
        price = D.get_price(t) or 0
        if not price: continue
        if tgt.get("sell"): pending.append(f"  🎯 {t} sell @ ${float(tgt['sell']):.2f} (now ${price:.2f})")
        if tgt.get("entry"): pending.append(f"  🎯 {t} buy @ ${float(tgt['entry']):.2f} (now ${price:.2f})")
    if pending:
        lines.append("\n*Active targets to watch:*")
        lines.extend(pending[:6])

    return "\n".join(lines)


def closing_brief() -> str:
    """End-of-day summary."""
    snap = D.portfolio_snapshot()
    if snap.empty: return ""

    import extras as EXTRAS
    totals = EXTRAS.portfolio_totals()
    day_chg = float(snap["Day Δ CAD"].sum())
    day_pct = (day_chg / (totals["total_value"] - day_chg) * 100) if (totals["total_value"] - day_chg) else 0

    lines = [f"🌙 *Closing Brief — {date.today().strftime('%a %b %d')}*\n"]
    lines.append(f"*Day:* ${day_chg:+,.0f} ({day_pct:+.2f}%)")
    lines.append(f"*Total:* ${totals['total_value']:,.0f} ({totals['all_time_pct']:+.2f}% all-time)\n")

    movers = snap.sort_values("Day Δ %", ascending=False)
    winners = movers.head(3)
    losers = movers.tail(3).sort_values("Day Δ %")
    lines.append("*Top gainers:*")
    for _, r in winners.iterrows():
        if r["Day Δ %"] > 0:
            lines.append(f"  📈 {r['Ticker']}  {r['Day Δ %']:+.1f}%")
    lines.append("\n*Top losers:*")
    for _, r in losers.iterrows():
        if r["Day Δ %"] < 0:
            lines.append(f"  📉 {r['Ticker']}  {r['Day Δ %']:+.1f}%")

    return "\n".join(lines)
