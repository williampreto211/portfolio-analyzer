"""
Health Check — validates every ticker, exposes missing-data flags,
computes a composite Portfolio Health Score (0-100).
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

import analysis as A
import data as D
import extras as EXTRAS
import signals as SIG


@dataclass
class TickerHealth:
    ticker: str
    ok: bool
    price: float
    has_history: bool
    has_volume: bool
    has_dividends: bool
    suggested_ticker: str | None


def check_ticker(ticker: str) -> TickerHealth:
    info = D.get_info(ticker)
    price = info.get("currentPrice") or info.get("regularMarketPrice") or info.get("previousClose") or 0
    ok = bool(price)
    hist = D.history(ticker, period="1mo") if ok else None
    has_history = bool(hist is not None and not hist.empty)
    has_volume = bool(hist is not None and not hist.empty and "Volume" in hist and hist["Volume"].sum() > 0)
    has_div = bool(info.get("dividendYield"))
    suggested = None
    if not ok:
        suggested = D.resolve_ticker(ticker)
    return TickerHealth(
        ticker=ticker, ok=ok, price=float(price or 0),
        has_history=has_history, has_volume=has_volume,
        has_dividends=has_div, suggested_ticker=suggested if suggested != ticker else None,
    )


def all_ticker_health() -> pd.DataFrame:
    p = D.load_portfolio()
    rows = []
    for ticker, h in p.items():
        if h.get("shares", 0) == 0: continue
        c = check_ticker(ticker)
        rows.append({
            "Ticker":     ticker,
            "Status":     "✅ OK" if c.ok else "❌ BROKEN",
            "Price":      c.price,
            "History":    "✅" if c.has_history else "—",
            "Volume":     "✅" if c.has_volume else "—",
            "Dividends":  "✅" if c.has_dividends else "—",
            "Suggested":  c.suggested_ticker or "",
        })
    return pd.DataFrame(rows)


# ─── Portfolio health composite score ────────────────────────────────────────
def health_score() -> dict:
    """Returns 0-100 composite + per-component breakdown."""
    snap = D.portfolio_snapshot()
    if snap.empty:
        return {"score": 0, "components": {}, "summary": "No data"}

    components = {}
    total = snap["Value CAD"].sum()
    n = len(snap)

    # 1. Diversification (HHI) — 25 pts
    div = A.diversification_score(snap)
    components["Diversification"]  = round(div * 0.25, 1)

    # 2. Position count discipline — 15 pts
    if n <= 20:           pos_pts = 100
    elif n <= 30:         pos_pts = 70
    elif n <= 40:         pos_pts = 40
    else:                 pos_pts = 20
    components["Position Count"]   = round(pos_pts * 0.15, 1)

    # 3. Sector balance — 15 pts (penalize >35% in any one)
    by_sec = snap.groupby("Sector")["Value CAD"].sum() / total * 100
    worst_sec = by_sec.max()
    if worst_sec <= 25:   sec_pts = 100
    elif worst_sec <= 35: sec_pts = 75
    elif worst_sec <= 50: sec_pts = 50
    else:                 sec_pts = 20
    components["Sector Balance"]   = round(sec_pts * 0.15, 1)

    # 4. Cash buffer — 10 pts (sweet spot 3-15%)
    totals = EXTRAS.portfolio_totals()
    cash_pct = totals["cash_pct_of_total"]
    if 3 <= cash_pct <= 15: cash_pts = 100
    elif 1 <= cash_pct < 3 or 15 < cash_pct <= 25: cash_pts = 60
    else:                   cash_pts = 30
    components["Cash Buffer"]      = round(cash_pts * 0.10, 1)

    # 5. Concentration top-5 — 15 pts
    top5 = snap.nlargest(5, "Value CAD")["Value CAD"].sum() / total * 100
    if top5 <= 40:        top5_pts = 100
    elif top5 <= 55:      top5_pts = 70
    elif top5 <= 70:      top5_pts = 40
    else:                 top5_pts = 20
    components["Top-5 Concentration"] = round(top5_pts * 0.15, 1)

    # 6. Geographic — 10 pts (penalize 100% one country)
    geo = A.geographic_breakdown(snap)
    geo_max = (geo.max() / geo.sum() * 100) if geo.sum() else 100
    if geo_max <= 65:     geo_pts = 100
    elif geo_max <= 80:   geo_pts = 70
    else:                 geo_pts = 40
    components["Geographic Spread"] = round(geo_pts * 0.10, 1)

    # 7. Signal alignment — 10 pts (more BUY/HOLD than SELL across holdings)
    try:
        sdf = SIG.all_signals()
        if not sdf.empty:
            sells = (sdf["Tag"] == "SELL").sum()
            buys  = sdf["Tag"].isin(["BUY", "ACCUMULATE"]).sum()
            ratio = (buys - sells) / len(sdf)
            sig_pts = max(20, min(100, 50 + ratio * 100))
        else:
            sig_pts = 50
    except Exception:
        sig_pts = 50
    components["Signal Alignment"] = round(sig_pts * 0.10, 1)

    total_score = sum(components.values())

    if total_score >= 80:   tier = "🟢 Strong"
    elif total_score >= 65: tier = "🟡 Healthy"
    elif total_score >= 50: tier = "🟠 Room to improve"
    else:                   tier = "🔴 Needs work"

    return {"score": round(total_score, 1), "components": components, "tier": tier}


# ─── Daily Brief — morning summary text ──────────────────────────────────────
def daily_brief() -> dict:
    """Generate a punchy summary of what to watch today."""
    snap = D.portfolio_snapshot()
    totals = EXTRAS.portfolio_totals()
    brief = {"sections": []}

    if snap.empty:
        brief["sections"].append(("👋 Welcome", "No holdings — start by adding some."))
        return brief

    # Top winners / losers today
    movers = snap.sort_values("Day Δ %", ascending=False)
    top_g = movers.head(3)
    top_l = movers.tail(3).sort_values("Day Δ %")
    g_text = " · ".join([f"**{r['Ticker']}** {r['Day Δ %']:+.1f}%" for _, r in top_g.iterrows() if r['Day Δ %'] > 0])
    l_text = " · ".join([f"**{r['Ticker']}** {r['Day Δ %']:+.1f}%" for _, r in top_l.iterrows() if r['Day Δ %'] < 0])
    if g_text: brief["sections"].append(("📈 Today's leaders", g_text))
    if l_text: brief["sections"].append(("📉 Today's laggards", l_text))

    # Upcoming earnings in next 7 days
    try:
        cal = EXTRAS.earnings_calendar(days_ahead=7)
        if not cal.empty:
            names = ", ".join(f"**{r['Ticker']}** ({r['Days Until']}d)" for _, r in cal.head(5).iterrows())
            brief["sections"].append(("📅 Earnings this week", names))
    except Exception:
        pass

    # Active target alerts
    targets = SIG.load_targets()
    hit = []
    for t, tgt in targets.items():
        price = D.get_price(t) or 0
        if not price: continue
        if tgt.get("sell") and price >= float(tgt["sell"]):
            hit.append(f"🔴 **{t}** SELL hit @ ${price:.2f} (target ${float(tgt['sell']):.2f})")
        if tgt.get("entry") and price <= float(tgt["entry"]):
            hit.append(f"🟢 **{t}** BUY hit @ ${price:.2f} (target ${float(tgt['entry']):.2f})")
        if tgt.get("stop") and price <= float(tgt["stop"]):
            hit.append(f"⛔ **{t}** STOP hit @ ${price:.2f}")
    if hit:
        brief["sections"].append(("🎯 Target alerts", "<br>".join(hit)))

    # Big movers — anything ±5% today
    bigs = snap[abs(snap["Day Δ %"]) >= 5]
    if not bigs.empty:
        brief["sections"].append(("⚡ ±5% movers today",
            " · ".join(f"**{r['Ticker']}** {r['Day Δ %']:+.1f}%" for _, r in bigs.iterrows())))

    # Cash position note
    if totals["cash_pct_of_total"] < 3:
        brief["sections"].append(("💵 Cash status",
            f"Only **${totals['cash']:,.0f}** ({totals['cash_pct_of_total']:.1f}%) deployable. Consider raising reserves."))

    return brief
