"""
Behavioral guardrails — the part that actually compounds capital.

  - drawdown_breaker:    suggests pause when drawing down recently
  - cooling_off_check:   flags rapid-fire trading patterns
  - kelly_sizer:         optimal position size given edge + odds
  - liquidity_warning:   flags positions with thin volume / wide spreads
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

import data as D
import extras as EXTRAS
import journal as JOURNAL


# ─── Drawdown circuit breaker ────────────────────────────────────────────────
def drawdown_state() -> dict:
    """Computes recent drawdown from peak. If >8% in last 7 days, recommend pause."""
    try:
        h = D.portfolio_history(period="1mo")
        if h.empty or "Portfolio" not in h:
            return {"status": "ok", "pct": 0, "message": "Insufficient history."}
        recent = h["Portfolio"].tail(7)
        peak = recent.max()
        current = recent.iloc[-1]
        dd_pct = (current / peak - 1) * 100
        if dd_pct < -8:
            return {
                "status": "blocked", "pct": round(dd_pct, 2),
                "message": (
                    f"🛑 Down **{dd_pct:.1f}%** from 7-day peak. "
                    "Take 24hrs before new trades — revenge trading destroys returns. "
                    "Use this time to journal, not click Buy."
                ),
            }
        elif dd_pct < -4:
            return {
                "status": "warning", "pct": round(dd_pct, 2),
                "message": f"⚠️ Down {dd_pct:.1f}% week-to-date. Stay disciplined; size down on new trades.",
            }
        return {
            "status": "ok", "pct": round(dd_pct, 2),
            "message": f"✅ Portfolio within {abs(dd_pct):.1f}% of 7-day peak. Trade normally.",
        }
    except Exception as e:
        return {"status": "ok", "pct": 0, "message": f"Could not compute: {e}"}


# ─── Cooling-off check ───────────────────────────────────────────────────────
def cooling_off_check() -> dict:
    """Detect potentially compulsive trading patterns from journal:
       - 3+ trades same direction same day = chasing
       - Same ticker traded 2+ times in 7 days = obsession
       - All recent trades low conviction = scattered."""
    jdf = JOURNAL.load_journal()
    flags = []
    if jdf.empty:
        return {"flags": flags, "status": "clean"}

    today_str = date.today().isoformat()
    today_trades = jdf[jdf["date"] == today_str]
    if len(today_trades) >= 3:
        same_dir = today_trades["decision"].value_counts()
        max_dir = same_dir.max() if len(same_dir) else 0
        if max_dir >= 3:
            top_dir = same_dir.idxmax()
            flags.append(f"🚩 {max_dir} {top_dir} trades today — chasing?")

    week_ago = (date.today() - timedelta(days=7)).isoformat()
    recent = jdf[jdf["date"] >= week_ago]
    ticker_counts = recent["ticker"].value_counts()
    repeats = ticker_counts[ticker_counts >= 2]
    if not repeats.empty:
        for t, n in repeats.items():
            flags.append(f"🚩 {t} traded {n}× in last 7d — obsession?")

    if len(recent) >= 5:
        if "conviction" in recent.columns:
            low_conv = (recent["conviction"] == "low").sum()
            if low_conv / len(recent) > 0.6:
                flags.append(f"🚩 {low_conv}/{len(recent)} recent trades were low conviction — scattered focus")

    return {"flags": flags, "status": "warning" if flags else "clean"}


# ─── Kelly position sizing ───────────────────────────────────────────────────
def kelly_size(win_prob: float, win_pct: float, loss_pct: float,
               cash_available: float, fraction: float = 0.25) -> dict:
    """Returns suggested $ size using fractional Kelly.
    win_prob:  probability of winning trade (0-1)
    win_pct:   typical upside on a win (e.g. 0.20 = +20%)
    loss_pct:  typical downside on a loss (positive value, e.g. 0.08 = -8%)
    fraction:  fraction of full Kelly (0.25 = quarter-Kelly is safer)"""
    if win_prob <= 0 or win_pct <= 0 or loss_pct <= 0:
        return {"kelly_pct": 0, "size_cad": 0, "note": "Invalid inputs."}
    b = win_pct / loss_pct        # payoff ratio
    kelly_full = win_prob - (1 - win_prob) / b
    if kelly_full <= 0:
        return {
            "kelly_pct": round(kelly_full * 100, 2), "size_cad": 0,
            "note": "Negative edge — do not take this trade.",
        }
    kelly_used = kelly_full * fraction
    size = cash_available * kelly_used
    return {
        "kelly_pct_full":  round(kelly_full * 100, 2),
        "kelly_pct_used":  round(kelly_used * 100, 2),
        "size_cad":        round(size, 2),
        "note": (f"Quarter-Kelly suggests deploying {kelly_used*100:.1f}% of cash "
                 f"(${size:,.0f}) given p={win_prob:.0%}, win/loss={win_pct:.0%}/{loss_pct:.0%}."),
    }


# ─── Liquidity early warning ─────────────────────────────────────────────────
def liquidity_warnings(min_dollar_volume: float = 50_000) -> pd.DataFrame:
    """Flag holdings with thin trading (low $ daily volume) where you could get stuck."""
    p = D.load_portfolio()
    rows = []
    for ticker in p:
        if p[ticker].get("shares", 0) == 0: continue
        try:
            h = D.history(ticker, period="1mo")
            if h.empty or "Volume" not in h: continue
            close_avg = float(h["Close"].iloc[-21:].mean())
            vol_avg = float(h["Volume"].iloc[-21:].mean())
            dollar_vol = close_avg * vol_avg
            if dollar_vol >= min_dollar_volume: continue
            # Position vs daily volume
            shares = p[ticker]["shares"]
            position_val = close_avg * shares
            pct_of_daily = (position_val / dollar_vol * 100) if dollar_vol else 0
            rows.append({
                "Ticker": ticker, "Avg Price": round(close_avg, 4),
                "Avg Volume": int(vol_avg),
                "Avg $ Volume": round(dollar_vol, 0),
                "Position $": round(position_val, 0),
                "% of Daily $ Vol": round(pct_of_daily, 1),
                "Warning": (
                    "🔴 Could not exit in single session" if pct_of_daily > 50 else
                    "🟡 Wide spread risk on exit" if pct_of_daily > 10 else
                    "🟠 Thin volume — careful sizing"
                ),
            })
        except Exception:
            continue
    return pd.DataFrame(rows).sort_values("% of Daily $ Vol", ascending=False) if rows else pd.DataFrame()


# ─── Friday EOD scorecard ────────────────────────────────────────────────────
def friday_scorecard() -> str:
    """Weekly summary — fires Friday after close."""
    today = date.today()
    week_start = today - timedelta(days=4)
    h = D.portfolio_history(period="1mo")
    if h.empty or "Portfolio" not in h:
        return ""
    week = h["Portfolio"][h.index >= pd.Timestamp(week_start)]
    if week.empty: return ""
    start_val = float(week.iloc[0])
    end_val = float(week.iloc[-1])
    week_pl = end_val - start_val
    week_pct = (end_val / start_val - 1) * 100 if start_val else 0

    lines = [f"📊 *Friday Scorecard — week ending {today.strftime('%b %d')}*\n"]
    lines.append(f"*Week P&L:* ${week_pl:+,.0f} ({week_pct:+.2f}%)")
    lines.append(f"*Portfolio:* ${end_val:,.0f}")

    # Top movers this week
    snap = D.portfolio_snapshot()
    if not snap.empty:
        # Compute weekly per-holding return
        rows = []
        for _, r in snap.iterrows():
            hh = D.history(r["Ticker"], period="1mo")
            if hh.empty or len(hh) < 5: continue
            wk_ret = (float(hh["Close"].iloc[-1]) / float(hh["Close"].iloc[-5]) - 1) * 100
            rows.append((r["Ticker"], wk_ret))
        rows.sort(key=lambda x: -x[1])
        if rows:
            lines.append("\n*Top winners this week:*")
            for t, r in rows[:3]:
                if r > 0: lines.append(f"  📈 {t} {r:+.1f}%")
            lines.append("\n*Top losers this week:*")
            for t, r in rows[-3:]:
                if r < 0: lines.append(f"  📉 {t} {r:+.1f}%")

    # Behavioral check
    co = cooling_off_check()
    if co["flags"]:
        lines.append("\n*Behavioral flags:*")
        for f in co["flags"]: lines.append(f"  {f}")

    return "\n".join(lines)
