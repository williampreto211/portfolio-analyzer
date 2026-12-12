"""
Trade idea engine.

Surfaces five classes of ideas:
  1. ADDS to existing holdings (high combined signal + close to entry target)
  2. TRIM / SELL candidates (broken trend, target hits, overweight winners)
  3. DIVERSIFICATION fills (specific tickers for sectors/asset-classes you lack)
  4. OUTLOOK picks — forward-looking high-conviction names based on analyst targets,
     earnings growth, and momentum
  5. TRADE PLAN — given a CAD budget, allocates across top ideas

These are mechanical suggestions. Always do your own diligence.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List

import pandas as pd

import data as D
import patterns as PAT
import signals as SIG


# ─── Diversification catalog: gap → tickers ──────────────────────────────────
# All TSX-listed where possible so it stays in CAD. (CDR variants noted in name.)
GAP_FILLERS = {
    "Healthcare": [
        {"ticker": "XHC.TO",  "name": "iShares Global Healthcare CAD-Hedged",
         "rationale": "Broad global healthcare exposure in CAD, ~0.66% MER."},
        {"ticker": "HHL.TO",  "name": "Harvest Healthcare Leaders Income",
         "rationale": "20 large-cap pharma/health names with covered-call income, ~8% yield."},
        {"ticker": "ZUH.TO",  "name": "BMO Equal Weight US Health Care (CAD-Hedged)",
         "rationale": "Equal-weight US healthcare; less mega-cap concentrated than XHC."},
    ],
    "Utilities": [
        {"ticker": "ZUT.TO",  "name": "BMO Equal Weight Utilities",
         "rationale": "Canadian utilities, equal-weight to avoid Fortis/Hydro One dominance."},
        {"ticker": "FTS.TO",  "name": "Fortis Inc.",
         "rationale": "50+ years of dividend growth, regulated utility, classic defensive name."},
        {"ticker": "EMA.TO",  "name": "Emera Inc.",
         "rationale": "Regulated electric+gas across North America, ~5% yield."},
    ],
    "Consumer Staples": [
        {"ticker": "XST.TO",  "name": "iShares S&P/TSX Capped Consumer Staples",
         "rationale": "Concentrated CDN staples (Loblaw, Couche-Tard, Saputo, Metro)."},
        {"ticker": "ATD.TO",  "name": "Alimentation Couche-Tard",
         "rationale": "Global convenience store roll-up, strong FCF growth."},
        {"ticker": "L.TO",    "name": "Loblaw Companies",
         "rationale": "Dominant Canadian grocer, recession-resistant."},
    ],
    "REITs / Real Estate": [
        {"ticker": "XRE.TO",  "name": "iShares S&P/TSX Capped REIT",
         "rationale": "Broad Canadian REIT exposure, ~5% distribution yield."},
        {"ticker": "ZRE.TO",  "name": "BMO Equal Weight REITs",
         "rationale": "Equal-weighted REITs; less Choice Properties/Riocan concentration."},
        {"ticker": "REI-UN.TO", "name": "RioCan REIT",
         "rationale": "Largest CDN retail REIT, ~5.7% monthly distribution."},
    ],
    "Bonds / Fixed Income": [
        {"ticker": "ZAG.TO",  "name": "BMO Aggregate Bond Index",
         "rationale": "Broad CDN investment-grade bond exposure, ~3.4% yield."},
        {"ticker": "VAB.TO",  "name": "Vanguard Canadian Aggregate Bond",
         "rationale": "Same exposure as ZAG, slightly cheaper MER (0.09%)."},
        {"ticker": "XSB.TO",  "name": "iShares Core Short-Term Bond",
         "rationale": "Short-duration, lower rate-sensitivity if you fear rates rising."},
    ],
    "International (Developed ex-US)": [
        {"ticker": "XEF.TO",  "name": "iShares Core MSCI EAFE IMI",
         "rationale": "Europe + Asia developed markets, fills your zero EAFE exposure."},
        {"ticker": "VIU.TO",  "name": "Vanguard FTSE Developed ex-NA",
         "rationale": "Same idea as XEF, ~0.23% MER."},
    ],
    "Emerging Markets": [
        {"ticker": "XEC.TO",  "name": "iShares Core MSCI Emerging Markets IMI",
         "rationale": "China/India/Taiwan/Brazil — your highest expected growth bucket."},
        {"ticker": "VEE.TO",  "name": "Vanguard FTSE Emerging Markets",
         "rationale": "Same idea, ~0.24% MER."},
    ],
}


# ─── Idea dataclasses ─────────────────────────────────────────────────────────
@dataclass
class Idea:
    kind: str             # "ADD" | "TRIM" | "SELL" | "NEW" | "PATTERN"
    ticker: str
    name: str = ""
    price: float = 0.0
    score: int = 0
    rationale: str = ""
    patterns: list = field(default_factory=list)
    suggested_cad: float = 0.0


# ─── ADDS to existing holdings ────────────────────────────────────────────────
def adds_to_existing(top_n: int = 10) -> List[Idea]:
    portfolio = D.load_portfolio()
    targets   = SIG.load_targets()
    out: List[Idea] = []

    for ticker, h in portfolio.items():
        if h.get("shares", 0) == 0: continue
        sig = SIG.compute_signal(ticker, targets.get(ticker))
        if not sig: continue

        hist = D.history(ticker, period="6mo")
        pat_score, pats = PAT.pattern_score(hist)
        combined = sig.score + pat_score

        # Only suggest if positive bias AND not already at 52w high
        if combined >= 1 and sig.pct_from_52w_high < -3:
            reasons = sig.reasons.copy()
            for p in pats:
                if p.direction > 0:
                    reasons.append(f"📊 {p.name}: {p.detail}")
            out.append(Idea(
                kind="ADD", ticker=ticker, name=h.get("name", ""),
                price=sig.price, score=combined,
                rationale="; ".join(reasons), patterns=pats,
            ))

    return sorted(out, key=lambda i: -i.score)[:top_n]


# ─── TRIM / SELL candidates ───────────────────────────────────────────────────
def trim_or_sell() -> List[Idea]:
    portfolio = D.load_portfolio()
    targets   = SIG.load_targets()
    snap = D.portfolio_snapshot()
    if snap.empty: return []
    total = snap["Value CAD"].sum()

    out: List[Idea] = []
    for _, row in snap.iterrows():
        ticker = row["Ticker"]
        sig = SIG.compute_signal(ticker, targets.get(ticker))
        if not sig: continue
        hist = D.history(ticker, period="6mo")
        pat_score, pats = PAT.pattern_score(hist)
        combined = sig.score + pat_score
        weight = row["Weight %"]
        gain   = row["Gain %"]

        reasons = []
        kind = None

        # Target-hit
        if sig.target_action and "SELL" in sig.target_action:
            kind = "SELL"; reasons.append(sig.target_action)
        elif sig.target_action and "STOP" in sig.target_action:
            kind = "SELL"; reasons.append(sig.target_action)
        # Bearish technicals + losing position
        elif combined <= -2:
            kind = "SELL"
            reasons.append(f"Bearish stack: {'; '.join(sig.reasons)}")
            for p in pats:
                if p.direction < 0:
                    reasons.append(f"📊 {p.name}: {p.detail}")
        # Overweight winner — rebalance
        elif weight > 8 and gain > 30:
            kind = "TRIM"
            reasons.append(f"Position is {weight:.1f}% of portfolio, up {gain:.0f}% — trim to ~5% to lock gains")
        # Tiny + losing — consolidation / TLH candidate
        elif weight < 0.5 and gain < -15:
            kind = "TRIM"
            reasons.append(f"Tiny position ({weight:.2f}%) down {gain:.0f}% — consider tax-loss harvest")

        if kind:
            out.append(Idea(
                kind=kind, ticker=ticker, name=row["Name"],
                price=sig.price, score=combined,
                rationale="; ".join(reasons), patterns=pats,
            ))
    return out


# ─── DIVERSIFICATION: new names to fill gaps ─────────────────────────────────
# ─── OUTLOOK universe — names to scan for forward-looking opportunities ──────
OUTLOOK_UNIVERSE = [
    # US mega-cap tech
    "AAPL", "MSFT", "NVDA", "GOOGL", "AMZN", "META", "TSLA", "AVGO",
    "AMD", "QCOM", "PLTR", "CRM", "ORCL", "ADBE", "INTC", "NFLX",
    # Other US large-caps with good coverage
    "JPM", "BAC", "WMT", "COST", "HD", "UNH", "JNJ", "PFE", "LLY",
    "XOM", "CVX", "BA", "CAT", "DIS", "V", "MA", "PYPL", "XYZ",
    # AI / semis
    "TSM", "ASML", "MU", "MRVL", "ON",
    # Canadian large-caps
    "SHOP.TO", "BN.TO", "MFC.TO", "SU.TO", "ENB.TO", "BCE.TO",
    "TRP.TO", "WCN.TO", "CP.TO", "GIB-A.TO", "OTEX.TO",
    # ETF / thematic
    "ARKK", "SMH", "SOXX", "ICLN", "XLE", "XLF", "XLV", "XLY", "XLU",
    "IBIT", "FBTC",
]


def _outlook_score_one(info: dict, hist) -> tuple[int, list[str], dict]:
    """Compute a 0-10 outlook score from analyst + earnings + momentum data."""
    reasons = []
    score = 0
    price  = info.get("currentPrice") or info.get("regularMarketPrice") or 0
    target = info.get("targetMeanPrice") or 0
    n_an   = info.get("numberOfAnalystOpinions") or 0
    rec    = info.get("recommendationMean") or 3  # 1=strong buy, 5=strong sell
    rev_g  = info.get("revenueGrowth") or 0
    eps_g  = info.get("earningsGrowth") or 0
    forward_pe = info.get("forwardPE") or 0
    trailing_pe = info.get("trailingPE") or 0

    # Analyst target upside (max +3)
    if price and target and n_an >= 3:
        upside = (target / price - 1) * 100
        if upside >= 25:   score += 3; reasons.append(f"Analyst target +{upside:.0f}% (n={n_an})")
        elif upside >= 15: score += 2; reasons.append(f"Analyst target +{upside:.0f}% (n={n_an})")
        elif upside >= 5:  score += 1; reasons.append(f"Analyst target +{upside:.0f}% (n={n_an})")
        elif upside <= -10: score -= 2; reasons.append(f"Analyst target {upside:.0f}% (warning)")

    # Recommendation rating (1=strong buy)
    if n_an >= 3 and rec:
        if rec <= 1.8:  score += 2; reasons.append(f"Consensus Strong Buy ({rec:.1f})")
        elif rec <= 2.3: score += 1; reasons.append(f"Consensus Buy ({rec:.1f})")
        elif rec >= 4:   score -= 2; reasons.append(f"Consensus Sell ({rec:.1f})")

    # Earnings momentum
    if eps_g and eps_g > 0.20:
        score += 1; reasons.append(f"EPS growth +{eps_g*100:.0f}%")
    elif eps_g and eps_g < -0.20:
        score -= 1; reasons.append(f"EPS growth {eps_g*100:.0f}%")
    if rev_g and rev_g > 0.20:
        score += 1; reasons.append(f"Revenue growth +{rev_g*100:.0f}%")

    # Valuation sanity check (only flag extreme cases)
    if forward_pe and trailing_pe and 0 < forward_pe < trailing_pe * 0.85:
        score += 1
        reasons.append(f"Forward P/E ({forward_pe:.1f}) << trailing ({trailing_pe:.1f}) — earnings expansion expected")
    if forward_pe and forward_pe > 60:
        score -= 1; reasons.append(f"Rich forward P/E ({forward_pe:.0f})")

    # Momentum from hist (3-mo return + RSI not overbought)
    momentum_3m = 0
    if hist is not None and not hist.empty and len(hist) >= 60:
        c = hist["Close"]
        momentum_3m = (c.iloc[-1] / c.iloc[-60] - 1) * 100
        if momentum_3m > 15:
            score += 1; reasons.append(f"3-mo momentum +{momentum_3m:.0f}%")
        elif momentum_3m < -25:
            # Heavily beaten down — potential contrarian buy
            score += 1; reasons.append(f"3-mo {momentum_3m:.0f}% — contrarian setup")

    metrics = {
        "price": price, "target": target, "upside_pct": round((target / price - 1) * 100, 1) if (price and target) else 0,
        "n_analysts": n_an, "recommendation": rec,
        "eps_growth_pct": round(eps_g * 100, 1) if eps_g else 0,
        "rev_growth_pct": round(rev_g * 100, 1) if rev_g else 0,
        "forward_pe": round(forward_pe, 1) if forward_pe else 0,
        "momentum_3m_pct": round(momentum_3m, 1),
    }
    return score, reasons, metrics


def outlook_picks(min_score: int = 4, include_owned: bool = False) -> list[Idea]:
    """Forward-looking picks from a curated universe. Returns top names by outlook score."""
    portfolio = D.load_portfolio()
    owned = {t for t in portfolio if portfolio[t].get("shares", 0) > 0}
    out: list[Idea] = []
    for ticker in OUTLOOK_UNIVERSE:
        if not include_owned and ticker in owned:
            continue
        info = D.get_info(ticker)
        if not info: continue
        hist = D.history(ticker, period="6mo")
        score, reasons, m = _outlook_score_one(info, hist)
        if score < min_score: continue
        name = info.get("shortName") or info.get("longName") or ticker
        out.append(Idea(
            kind="OUTLOOK", ticker=ticker, name=name,
            price=m["price"], score=score,
            rationale=" · ".join(reasons),
        ))
    return sorted(out, key=lambda i: -i.score)


def downside_warnings(max_score: int = -3) -> list[Idea]:
    """Names with poor outlook — potential shorts or names to avoid."""
    out: list[Idea] = []
    for ticker in OUTLOOK_UNIVERSE:
        info = D.get_info(ticker)
        if not info: continue
        hist = D.history(ticker, period="6mo")
        score, reasons, m = _outlook_score_one(info, hist)
        if score > max_score: continue
        name = info.get("shortName") or info.get("longName") or ticker
        out.append(Idea(
            kind="AVOID", ticker=ticker, name=name,
            price=m["price"], score=score,
            rationale=" · ".join(reasons),
        ))
    return sorted(out, key=lambda i: i.score)


def diversification_gaps() -> dict:
    """Return {gap_name: [candidate_dicts]} ordered by biggest gap first."""
    snap = D.portfolio_snapshot()
    if snap.empty: return {}
    total = snap["Value CAD"].sum()

    # Sector weights you currently have
    by_sec = (snap.groupby("Sector")["Value CAD"].sum() / total * 100).to_dict()

    # Map gap-area → check if you have it
    gaps_status = {
        "Healthcare":                       by_sec.get("Healthcare", 0),
        "Utilities":                        by_sec.get("Utilities", 0),
        "Consumer Staples":                 by_sec.get("Consumer Staples", 0),
        "REITs / Real Estate":              by_sec.get("Real Estate", 0),
        "Bonds / Fixed Income":             0,  # no bond holdings detected
        "International (Developed ex-US)":  0,  # heuristic — none in current portfolio
        "Emerging Markets":                 0,
    }

    out = {}
    for gap, current_pct in sorted(gaps_status.items(), key=lambda kv: kv[1]):
        if current_pct < 4:    # under 4% = a real gap
            out[gap] = {
                "current_pct": round(current_pct, 1),
                "candidates":  GAP_FILLERS[gap],
            }
    return out


def new_name_ideas() -> List[Idea]:
    """Convert gap fillers to live-quoted Ideas."""
    out: List[Idea] = []
    for gap, info in diversification_gaps().items():
        for cand in info["candidates"]:
            price = D.get_price(cand["ticker"]) or 0
            out.append(Idea(
                kind="NEW", ticker=cand["ticker"], name=cand["name"],
                price=price, score=0,
                rationale=f"Fills gap — {gap} (you're at {info['current_pct']}%). {cand['rationale']}",
            ))
    return out


# ─── Today's candlestick patterns across holdings ────────────────────────────
def todays_patterns() -> List[Idea]:
    p = D.load_portfolio()
    out: List[Idea] = []
    for ticker, h in p.items():
        if h.get("shares", 0) == 0: continue
        hist = D.history(ticker, period="3mo")
        if hist.empty: continue
        pats = PAT.detect_all(hist)
        if not pats: continue
        price = float(hist["Close"].iloc[-1])
        for pp in pats:
            out.append(Idea(
                kind="PATTERN", ticker=ticker, name=h.get("name", ""),
                price=price, score=pp.direction * int(pp.confidence * 3),
                rationale=f"{pp.name}: {pp.detail}",
                patterns=[pp],
            ))
    return sorted(out, key=lambda i: -i.score)


# ─── TRADE PLAN: allocate a CAD budget ───────────────────────────────────────
def trade_plan(budget_cad: float, mode: str = "balanced") -> dict:
    """
    mode:
      "diversify"  — fill biggest portfolio gaps first
      "add"        — top up existing high-conviction holdings
      "balanced"   — 70% diversify, 30% add (the safer default)
    """
    snap = D.portfolio_snapshot()
    if snap.empty:
        return {"budget": budget_cad, "trades": [], "note": "No portfolio data."}

    total = snap["Value CAD"].sum()
    trades = []

    gaps = diversification_gaps()
    adds = adds_to_existing(top_n=5)

    if mode == "diversify":
        # Spread across top 2-3 gaps
        gap_list = list(gaps.items())[:3]
        if not gap_list:
            return {"budget": budget_cad, "trades": [],
                    "note": "No major sector gaps — your sector allocation is already broad."}
        per_gap = budget_cad / len(gap_list)
        for gap, info in gap_list:
            cand = info["candidates"][0]
            price = D.get_price(cand["ticker"]) or 0
            shares = (per_gap / price) if price else 0
            trades.append({
                "action": "BUY", "ticker": cand["ticker"], "name": cand["name"],
                "price": round(price, 2), "shares": round(shares, 2),
                "amount": round(per_gap, 2),
                "why": f"Fills {gap} gap (you're at {info['current_pct']}%) — {cand['rationale']}",
            })

    elif mode == "add":
        if not adds:
            return {"budget": budget_cad, "trades": [],
                    "note": "No existing holdings have a bullish signal stack right now."}
        per = budget_cad / min(3, len(adds))
        for a in adds[:3]:
            shares = (per / a.price) if a.price else 0
            trades.append({
                "action": "BUY", "ticker": a.ticker, "name": a.name,
                "price": round(a.price, 2), "shares": round(shares, 2),
                "amount": round(per, 2),
                "why": f"Top up — {a.rationale}",
            })

    else:  # balanced
        budget_div = budget_cad * 0.7
        budget_add = budget_cad * 0.3
        # 70% to top 2 gaps
        gap_list = list(gaps.items())[:2]
        for gap, info in gap_list:
            cand = info["candidates"][0]
            price = D.get_price(cand["ticker"]) or 0
            amt = budget_div / max(1, len(gap_list))
            shares = (amt / price) if price else 0
            trades.append({
                "action": "BUY", "ticker": cand["ticker"], "name": cand["name"],
                "price": round(price, 2), "shares": round(shares, 2),
                "amount": round(amt, 2),
                "why": f"Diversify — {gap} gap ({info['current_pct']}%). {cand['rationale']}",
            })
        # 30% to top existing add
        if adds:
            a = adds[0]
            shares = (budget_add / a.price) if a.price else 0
            trades.append({
                "action": "BUY", "ticker": a.ticker, "name": a.name,
                "price": round(a.price, 2), "shares": round(shares, 2),
                "amount": round(budget_add, 2),
                "why": f"High-conviction add — {a.rationale}",
            })

    return {
        "budget": budget_cad,
        "mode": mode,
        "trades": trades,
        "total_allocated": sum(t["amount"] for t in trades),
    }
