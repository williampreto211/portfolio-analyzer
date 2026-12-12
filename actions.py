"""
Action List — the single source of truth for "what do I do right now?".

Consolidates signals + targets + intraday + outlook into one prioritized list.
Each action has:
  - WHAT     ticker
  - ACTION   BUY / SELL / ADD / TRIM / STOP / HOLD / WATCH
  - WHEN     now / at $X / on confirmation / monitor
  - WHY      one-line reason
  - SIZE     $ amount (using cash for BUYs, % of position for TRIMs)
  - URGENCY  1-5
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from functools import lru_cache

import pandas as pd
import yfinance as yf

import data as D
import extras as EXTRAS
import ideas as IDEAS
import intraday as INTRA
import signals as SIG


@dataclass
class Action:
    ticker: str
    action: str           # BUY / SELL / ADD / TRIM / STOP / HOLD / WATCH
    when: str             # "now" / "at $X.XX" / "on confirmation" / "monitor"
    why: str
    size_cad: float
    urgency: int          # 1-5
    price_now: float
    name: str = ""
    target: float | None = None
    stop: float | None = None
    earnings_in_days: int | None = None
    earnings_date: str | None = None


# ─── Earnings calendar lookup (cached, single-ticker) ────────────────────────
@lru_cache(maxsize=64)
def _next_earnings(ticker: str) -> tuple[date | None, int | None]:
    """Returns (next_earnings_date, days_until) or (None, None) if unknown."""
    try:
        tk = yf.Ticker(ticker)
        cal = tk.calendar
        edate = None
        if isinstance(cal, dict) and cal.get("Earnings Date"):
            e = cal["Earnings Date"]
            edate = e[0] if isinstance(e, list) and e else e
        elif hasattr(cal, "loc") and "Earnings Date" in getattr(cal, "index", []):
            edate = cal.loc["Earnings Date"].iloc[0]
        if edate is None: return (None, None)
        if isinstance(edate, datetime): edate = edate.date()
        if isinstance(edate, pd.Timestamp): edate = edate.date()
        if not isinstance(edate, date): return (None, None)
        days = (edate - date.today()).days
        return (edate, days)
    except Exception:
        return (None, None)


def _annotate_earnings(action: Action) -> Action:
    """If earnings are within 14 days, modify action timing + reduce urgency."""
    edate, days = _next_earnings(action.ticker)
    if edate is None or days is None: return action
    if days < -2 or days > 14:  # too far away or already passed
        return action
    action.earnings_date = edate.isoformat()
    action.earnings_in_days = days

    # Defer SELLs / TRIMs if earnings are within 7 days
    # (Don't sell into a binary catalyst — earnings could surprise either way)
    if days >= 0 and days <= 7 and action.action in ("SELL", "TRIM"):
        action.when = f"after earnings ({edate.strftime('%b %d')})"
        action.urgency = max(1, action.urgency - 1)
        action.why = (
            f"📅 Earnings in {days}d ({edate.strftime('%b %d')}) — DEFER selling. "
            "Binary catalyst risk both ways. " + action.why
        )

    # Pause BUYs if earnings are 1-3 days out (chasing into earnings is risky)
    elif 0 <= days <= 3 and action.action in ("BUY", "ADD"):
        action.when = f"after earnings ({edate.strftime('%b %d')})"
        action.urgency = max(1, action.urgency - 1)
        action.why = (
            f"📅 Earnings in {days}d — chase risk. Wait for the print + opening reaction. "
            + action.why
        )

    return action


# ─── Position sizing rules ────────────────────────────────────────────────────
def _suggested_buy_size(cash_available: float, urgency: int, total_value: float) -> float:
    """Returns suggested CAD amount for a BUY based on urgency + available cash.
    High-urgency = deploy more; low-urgency = small starter position."""
    if cash_available <= 0: return 0
    # Cap per trade at 2% of portfolio OR 50% of cash, whichever is smaller
    max_per_trade = min(total_value * 0.02, cash_available * 0.5)
    pct_of_cash = {1: 0.10, 2: 0.20, 3: 0.30, 4: 0.45, 5: 0.60}.get(urgency, 0.30)
    return round(min(cash_available * pct_of_cash, max_per_trade), 2)


def _suggested_trim_size(position_value: float, urgency: int) -> float:
    """% of position to trim based on urgency."""
    pct = {1: 0.10, 2: 0.20, 3: 0.30, 4: 0.50, 5: 0.75}.get(urgency, 0.25)
    return round(position_value * pct, 2)


# ─── Master action list builder ──────────────────────────────────────────────
def build_actions(max_items: int = 12) -> list[Action]:
    """Pull together signals from every source, rank by urgency, return top N."""
    snap = D.portfolio_snapshot()
    if snap.empty: return []

    totals = EXTRAS.portfolio_totals()
    cash = totals["cash"]
    total_value = totals["total_value"]
    targets = SIG.load_targets()

    actions: list[Action] = []

    # ── 1. Target hits (highest priority — user-defined triggers) ───────────
    for ticker, tgt in targets.items():
        price = D.get_price(ticker) or 0
        if not price: continue
        position_val = 0
        row = snap[snap["Ticker"] == ticker]
        if not row.empty:
            position_val = float(row["Value CAD"].iloc[0])

        if tgt.get("sell") and price >= float(tgt["sell"]):
            actions.append(Action(
                ticker=ticker, action="SELL", when="now",
                why=f"Hit your SELL target ${float(tgt['sell']):.2f}. " + (tgt.get("notes", "") or "Lock the gain."),
                size_cad=position_val, urgency=5, price_now=price,
                name=row["Name"].iloc[0] if not row.empty else "",
            ))
        elif tgt.get("entry") and price <= float(tgt["entry"]):
            actions.append(Action(
                ticker=ticker, action="BUY", when="now",
                why=f"Hit your BUY target ${float(tgt['entry']):.2f}. " + (tgt.get("notes", "") or ""),
                size_cad=_suggested_buy_size(cash, 5, total_value),
                urgency=5, price_now=price,
                name=row["Name"].iloc[0] if not row.empty else "",
            ))
        elif tgt.get("stop") and price <= float(tgt["stop"]):
            actions.append(Action(
                ticker=ticker, action="STOP", when="now",
                why=f"Stop-loss ${float(tgt['stop']):.2f} breached. Cut the loss.",
                size_cad=position_val, urgency=5, price_now=price,
                name=row["Name"].iloc[0] if not row.empty else "",
            ))

    # ── 2. Intraday actionable signals (breakouts, breakdowns, bounces) ─────
    try:
        intra_sigs = INTRA.scan_portfolio(top_n=25, max_alerts=8)
        for s in intra_sigs:
            row = snap[snap["Ticker"] == s.ticker]
            position_val = float(row["Value CAD"].iloc[0]) if not row.empty else 0
            name = row["Name"].iloc[0] if not row.empty else ""

            if s.kind == "BUY":
                actions.append(Action(
                    ticker=s.ticker, action="BUY", when="now",
                    why=s.detail,
                    size_cad=_suggested_buy_size(cash, s.conviction, total_value),
                    urgency=s.conviction, price_now=s.price, name=name,
                ))
            elif s.kind == "ADD":
                actions.append(Action(
                    ticker=s.ticker, action="ADD", when="now",
                    why=s.detail,
                    size_cad=_suggested_buy_size(cash, s.conviction, total_value),
                    urgency=s.conviction, price_now=s.price, name=name,
                ))
            elif s.kind == "BOUNCE":
                actions.append(Action(
                    ticker=s.ticker, action="BUY", when="on confirmation",
                    why=s.detail,
                    size_cad=_suggested_buy_size(cash, s.conviction, total_value),
                    urgency=s.conviction, price_now=s.price, name=name,
                ))
            elif s.kind == "SELL":
                actions.append(Action(
                    ticker=s.ticker, action="SELL", when="now",
                    why=s.detail,
                    size_cad=position_val, urgency=s.conviction, price_now=s.price, name=name,
                ))
            elif s.kind == "TRIM":
                actions.append(Action(
                    ticker=s.ticker, action="TRIM", when="now",
                    why=s.detail,
                    size_cad=_suggested_trim_size(position_val, s.conviction),
                    urgency=s.conviction, price_now=s.price, name=name,
                ))
    except Exception:
        pass

    # ── 3. Adds to existing (high signal score) — medium urgency ────────────
    try:
        adds = IDEAS.adds_to_existing(top_n=4)
        for idea in adds:
            # Skip if already covered by intraday
            if any(a.ticker == idea.ticker for a in actions): continue
            actions.append(Action(
                ticker=idea.ticker, action="ADD", when="on pullback",
                why=idea.rationale[:140],
                size_cad=_suggested_buy_size(cash, 3, total_value),
                urgency=3, price_now=idea.price, name=idea.name,
            ))
    except Exception:
        pass

    # ── 4. Trim/sell candidates (overweight winners, broken stocks) ────────
    try:
        trims = IDEAS.trim_or_sell()
        for idea in trims:
            if any(a.ticker == idea.ticker for a in actions): continue
            row = snap[snap["Ticker"] == idea.ticker]
            position_val = float(row["Value CAD"].iloc[0]) if not row.empty else 0
            actions.append(Action(
                ticker=idea.ticker,
                action="SELL" if idea.kind == "SELL" else "TRIM",
                when="now",
                why=idea.rationale[:140],
                size_cad=position_val if idea.kind == "SELL" else _suggested_trim_size(position_val, 3),
                urgency=3 if idea.kind == "TRIM" else 4,
                price_now=idea.price, name=idea.name,
            ))
    except Exception:
        pass

    # ── 5. New names from outlook scan (low urgency — research, then act) ──
    try:
        if cash > 100:    # only if cash available
            picks = IDEAS.outlook_picks(min_score=5, include_owned=False)
            for p in picks[:3]:
                actions.append(Action(
                    ticker=p.ticker, action="WATCH", when="research first",
                    why=f"Outlook score {p.score}/10 — {p.rationale[:120]}",
                    size_cad=_suggested_buy_size(cash, 2, total_value),
                    urgency=2, price_now=p.price, name=p.name,
                ))
    except Exception:
        pass

    # Annotate every action with earnings context (defers SELLs near earnings)
    actions = [_annotate_earnings(a) for a in actions]

    # Sort by urgency desc, dedupe by ticker (keep highest)
    seen = set()
    unique = []
    for a in sorted(actions, key=lambda x: (-x.urgency, x.ticker)):
        if a.ticker in seen: continue
        seen.add(a.ticker)
        unique.append(a)

    return unique[:max_items]


def action_summary() -> dict:
    """Quick stats for the dashboard banner."""
    a = build_actions(max_items=20)
    return {
        "total":   len(a),
        "buy":     sum(1 for x in a if x.action in ("BUY", "ADD")),
        "sell":    sum(1 for x in a if x.action in ("SELL", "TRIM", "STOP")),
        "watch":   sum(1 for x in a if x.action in ("WATCH", "HOLD")),
        "urgent":  sum(1 for x in a if x.urgency >= 4),
    }
