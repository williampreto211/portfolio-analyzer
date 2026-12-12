"""
Information edge features — things most retail investors don't track.

  - insider_clusters:    flag holdings where multiple insiders bought recently
  - earnings_drift:      historical reaction patterns per ticker
  - premarket_scan:      overnight gaps on your holdings before US/CA open
  - cdr_arbitrage:       CDR vs underlying USD price divergences
  - sector_momentum:     5-day relative strength of sectors
  - breakouts:           52w high breakouts with volume confirmation
  - dividend_calendar:   upcoming ex-div dates with income forecast
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from functools import lru_cache

import numpy as np
import pandas as pd
import yfinance as yf

import data as D


# ─── 1. Insider clusters ─────────────────────────────────────────────────────
@dataclass
class InsiderCluster:
    ticker: str
    n_insider_buys: int
    n_insider_sells: int
    net_buying_shares: int
    days_window: int
    headline: str

def insider_clusters(min_buys: int = 3, days: int = 30) -> list[InsiderCluster]:
    """For each holding, look at insider transactions in last N days.
    Returns names where >= min_buys insiders bought (cluster = bullish signal)."""
    p = D.load_portfolio()
    cutoff = pd.Timestamp.now() - pd.Timedelta(days=days)
    out: list[InsiderCluster] = []
    for ticker in p:
        if p[ticker].get("shares", 0) == 0: continue
        try:
            df = yf.Ticker(ticker).insider_transactions
            if df is None or df.empty: continue
            df = df.copy()
            date_col = next((c for c in df.columns if "date" in c.lower()), None)
            if date_col is None: continue
            df[date_col] = pd.to_datetime(df[date_col], errors="coerce")
            recent = df[df[date_col] >= cutoff]
            if recent.empty: continue
            text_col = next((c for c in df.columns if "transaction" in c.lower() or "type" in c.lower()), None)
            shares_col = next((c for c in df.columns if "share" in c.lower() or "transaction" in c.lower()), None)
            if not text_col: continue
            buys = recent[recent[text_col].astype(str).str.contains("buy|purchase", case=False, na=False)]
            sells = recent[recent[text_col].astype(str).str.contains("sell|sale", case=False, na=False)]
            n_buys = len(buys); n_sells = len(sells)
            net_shares = 0
            if shares_col:
                try:
                    net_shares = int(buys[shares_col].astype(float).sum() - sells[shares_col].astype(float).sum())
                except Exception:
                    pass
            if n_buys >= min_buys:
                out.append(InsiderCluster(
                    ticker=ticker, n_insider_buys=n_buys, n_insider_sells=n_sells,
                    net_buying_shares=net_shares, days_window=days,
                    headline=f"🟢 {n_buys} insider buys / {n_sells} sells in {days}d",
                ))
        except Exception:
            continue
    return sorted(out, key=lambda x: -x.n_insider_buys)


# ─── 2. Earnings drift ───────────────────────────────────────────────────────
def earnings_drift(ticker: str, lookback_quarters: int = 8) -> dict | None:
    """For a ticker, find historical earnings dates and compute the
    typical 1-day, 5-day post-earnings reaction. Returns mean reaction stats."""
    try:
        tk = yf.Ticker(ticker)
        edates_df = tk.earnings_dates
        if edates_df is None or edates_df.empty: return None
        # Past earnings only
        past = edates_df[edates_df.index < pd.Timestamp.now()].sort_index(ascending=False)
        if past.empty: return None
        past = past.head(lookback_quarters)
        hist = D.history(ticker, period="5y")
        if hist.empty: return None
        hist.index = pd.to_datetime(hist.index).tz_localize(None)

        reactions_1d, reactions_5d = [], []
        for edate in past.index:
            edate_naive = edate.tz_localize(None) if edate.tzinfo else edate
            # Find next trading day after earnings
            after = hist[hist.index > edate_naive]
            if len(after) < 6: continue
            day0 = hist[hist.index <= edate_naive]
            if day0.empty: continue
            pre_close = float(day0["Close"].iloc[-1])
            r1 = (float(after["Close"].iloc[0]) / pre_close - 1) * 100
            r5 = (float(after["Close"].iloc[4]) / pre_close - 1) * 100
            reactions_1d.append(r1)
            reactions_5d.append(r5)
        if not reactions_1d: return None
        return {
            "ticker": ticker,
            "n": len(reactions_1d),
            "mean_1d_pct": round(float(np.mean(reactions_1d)), 2),
            "median_1d_pct": round(float(np.median(reactions_1d)), 2),
            "std_1d_pct": round(float(np.std(reactions_1d)), 2),
            "mean_5d_pct": round(float(np.mean(reactions_5d)), 2),
            "best_1d": round(float(max(reactions_1d)), 2),
            "worst_1d": round(float(min(reactions_1d)), 2),
            "positive_reactions": sum(1 for r in reactions_1d if r > 0),
        }
    except Exception:
        return None


def all_holdings_earnings_drift() -> pd.DataFrame:
    """Compute drift stats for every holding with earnings data."""
    p = D.load_portfolio()
    rows = []
    for ticker in p:
        if p[ticker].get("shares", 0) == 0: continue
        d = earnings_drift(ticker)
        if d:
            rows.append({
                "Ticker": ticker, "N": d["n"],
                "Mean 1d %":   d["mean_1d_pct"],
                "Median 1d %": d["median_1d_pct"],
                "StDev 1d %":  d["std_1d_pct"],
                "Mean 5d %":   d["mean_5d_pct"],
                "Best 1d":     d["best_1d"],
                "Worst 1d":    d["worst_1d"],
                "Up rate %":   round(d["positive_reactions"] / d["n"] * 100, 0),
            })
    return pd.DataFrame(rows).sort_values("Mean 1d %", ascending=False) if rows else pd.DataFrame()


# ─── 3. Pre-market scanner ───────────────────────────────────────────────────
def premarket_scan(threshold_pct: float = 2.0) -> list[dict]:
    """For each holding, compare current pre-market price to prior close.
    Returns names gapping >= threshold_pct overnight."""
    p = D.load_portfolio()
    out = []
    for ticker in p:
        if p[ticker].get("shares", 0) == 0: continue
        info = D.get_info(ticker)
        prev = info.get("regularMarketPreviousClose") or info.get("previousClose")
        pre  = info.get("preMarketPrice") or info.get("regularMarketPrice")
        if not prev or not pre: continue
        gap_pct = (pre / prev - 1) * 100
        if abs(gap_pct) >= threshold_pct:
            out.append({
                "ticker": ticker, "prev_close": round(prev, 2),
                "premarket_or_open": round(pre, 2), "gap_pct": round(gap_pct, 2),
                "direction": "↑" if gap_pct > 0 else "↓",
            })
    return sorted(out, key=lambda x: -abs(x["gap_pct"]))


def morning_scorecard() -> str:
    """Build the 8:30 AM ET pre-market brief — markdown format for Telegram."""
    today = date.today().strftime("%a %b %d")
    lines = [f"🌅 *Pre-Market Brief — {today}*\n"]
    gaps = premarket_scan(threshold_pct=1.5)
    if gaps:
        lines.append("*Overnight gaps (≥1.5%):*")
        for g in gaps[:10]:
            lines.append(f"  {g['direction']} *{g['ticker']}*  {g['gap_pct']:+.1f}%  "
                         f"(${g['prev_close']}→${g['premarket_or_open']})")
    else:
        lines.append("_Quiet overnight — no material gaps on your holdings._")
    # Earnings today
    import extras as EXTRAS
    try:
        cal = EXTRAS.earnings_calendar(days_ahead=1)
        if not cal.empty:
            lines.append("\n*Earnings today:*")
            for _, r in cal.iterrows():
                lines.append(f"  📅 {r['Ticker']}")
    except Exception:
        pass
    return "\n".join(lines)


# ─── 4. CDR arbitrage detector ───────────────────────────────────────────────
# Known CDR ratios (CDR shares per 1 underlying US share)
# Source: Cboe Canada CDR program — approximate, refreshed quarterly
CDR_MAP = {
    "NVDA.NE":  ("NVDA",   30),
    "AMZN.NE":  ("AMZN",   12),
    "MSFT.NE":  ("MSFT",    7),
    "GOOG.NE":  ("GOOG",    8),
    "LRCX.NE":  ("LRCX",    5),
    "ANET.NE":  ("ANET",    5),
    "RDDT.NE":  ("RDDT",    3),
    "MU.NE":    ("MU",      3),
}


def cdr_arbitrage_check(cdr_ticker: str) -> dict | None:
    """For a CDR, compare actual market price to theoretical (US price / ratio * FX-hedged).
    A spread > 0.5% suggests opportunity (but CDR hedging adjusts daily, so real arb is rare)."""
    if cdr_ticker not in CDR_MAP: return None
    us_ticker, ratio = CDR_MAP[cdr_ticker]
    us_info = D.get_info(us_ticker)
    cdr_info = D.get_info(cdr_ticker)
    us_price = us_info.get("currentPrice") or us_info.get("regularMarketPrice")
    cdr_price = cdr_info.get("currentPrice") or cdr_info.get("regularMarketPrice")
    if not us_price or not cdr_price: return None
    # CAD-hedged CDRs target equivalent to US price / ratio (FX-neutralized)
    implied = us_price / ratio
    spread_pct = (cdr_price / implied - 1) * 100
    return {
        "cdr_ticker": cdr_ticker, "us_ticker": us_ticker, "ratio": ratio,
        "cdr_price": round(cdr_price, 4),
        "us_price": round(us_price, 2),
        "implied_cdr_price": round(implied, 4),
        "spread_pct": round(spread_pct, 3),
        "signal": ("CDR rich" if spread_pct > 0.5 else
                   "CDR cheap" if spread_pct < -0.5 else "fair"),
    }


def all_cdr_arb() -> pd.DataFrame:
    rows = []
    for cdr in CDR_MAP:
        r = cdr_arbitrage_check(cdr)
        if r: rows.append(r)
    return pd.DataFrame(rows).sort_values("spread_pct", key=abs, ascending=False) if rows else pd.DataFrame()


# ─── 5. 52-week breakout scanner ─────────────────────────────────────────────
def breakout_scan(min_volume_ratio: float = 1.5) -> pd.DataFrame:
    """Find holdings making new 52w highs with volume confirmation."""
    p = D.load_portfolio()
    rows = []
    for ticker in p:
        if p[ticker].get("shares", 0) == 0: continue
        try:
            h = D.history(ticker, period="6mo")
            if h.empty or len(h) < 21: continue
            close = h["Close"]
            hi252 = D.get_info(ticker).get("fiftyTwoWeekHigh") or float(close.max())
            today_close = float(close.iloc[-1])
            from_hi = (today_close / hi252 - 1) * 100
            if from_hi < -0.5: continue   # not within 0.5% of 52w high
            if "Volume" not in h: continue
            vol_today = float(h["Volume"].iloc[-1])
            vol_avg   = float(h["Volume"].iloc[-21:-1].mean()) or 1
            vol_ratio = vol_today / vol_avg
            if vol_ratio < min_volume_ratio: continue
            rows.append({
                "Ticker": ticker, "Price": round(today_close, 2),
                "52W High": round(hi252, 2),
                "% from High": round(from_hi, 2),
                "Volume Ratio": round(vol_ratio, 2),
            })
        except Exception:
            continue
    return pd.DataFrame(rows).sort_values("Volume Ratio", ascending=False) if rows else pd.DataFrame()


# ─── 6. Dividend calendar with forecast ──────────────────────────────────────
def dividend_calendar() -> pd.DataFrame:
    """Upcoming ex-div dates + estimated income per holding."""
    p = D.load_portfolio()
    rows = []
    for ticker, h in p.items():
        if h.get("shares", 0) == 0: continue
        info = D.get_info(ticker)
        ex = info.get("exDividendDate")
        rate = info.get("dividendRate") or 0
        if not ex: continue
        try:
            ex_date = datetime.fromtimestamp(ex).date() if isinstance(ex, (int, float)) else pd.to_datetime(ex).date()
        except Exception:
            continue
        if ex_date < date.today() - timedelta(days=2): continue
        days = (ex_date - date.today()).days
        shares = h["shares"]
        est_payment = (rate / 4) * shares    # quarterly approximation
        rows.append({
            "Ticker":      ticker, "Ex-Div Date": ex_date.isoformat(),
            "Days":        days, "Shares":       shares,
            "Quarterly $": round(rate / 4, 4),
            "Est Payment CAD": round(est_payment, 2),
        })
    return pd.DataFrame(rows).sort_values("Days") if rows else pd.DataFrame()
