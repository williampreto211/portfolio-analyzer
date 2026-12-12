"""
Mining-sector dashboard — relevant since user is heavy materials (~35%).

Pulls gold/silver/copper prices, computes correlations of holdings to metals,
gives a reference card on AISC (All-In Sustaining Cost), reserves, and key metrics.
"""
from __future__ import annotations

import pandas as pd
import yfinance as yf

import data as D


METALS = {
    "Gold (GLD)":      "GLD",
    "Silver (SLV)":    "SLV",
    "Copper (CPER)":   "CPER",
    "Gold Miners ETF": "GDX",
    "Junior Gold":     "GDXJ",
    "Uranium":         "URA",
}

# Reference list of well-known miners (holdings are matched against this list)
MINING_HOLDINGS = {
    "ABX.TO":  {"type": "gold",        "name": "Barrick Mining"},
    "AEM.TO":  {"type": "gold",        "name": "Agnico Eagle"},
    "K.TO":    {"type": "gold",        "name": "Kinross Gold"},
    "BTO.TO":  {"type": "gold",        "name": "B2Gold"},
    "WPM.TO":  {"type": "streaming",   "name": "Wheaton Precious Metals"},
    "FNV.TO":  {"type": "royalty",     "name": "Franco-Nevada"},
    "PAAS.TO": {"type": "silver",      "name": "Pan American Silver"},
    "FM.TO":   {"type": "copper",      "name": "First Quantum"},
    "TECK-B.TO": {"type": "copper",    "name": "Teck Resources"},
    "CCO.TO":  {"type": "uranium",     "name": "Cameco"},
    "XGD.TO":  {"type": "gold ETF",    "name": "iShares Global Gold"},
    "XBM.TO":  {"type": "base metals", "name": "iShares Base Metals"},
}


def metals_snapshot() -> pd.DataFrame:
    rows = []
    for name, ticker in METALS.items():
        try:
            h = yf.Ticker(ticker).history(period="6mo")
            if h.empty: continue
            c = h["Close"]
            rows.append({
                "Metal":   name, "Ticker": ticker,
                "Price":   round(float(c.iloc[-1]), 2),
                "1D %":    round((c.iloc[-1] / c.iloc[-2] - 1) * 100, 2) if len(c) > 1 else 0,
                "1W %":    round((c.iloc[-1] / c.iloc[-5] - 1) * 100, 2) if len(c) > 5 else 0,
                "1M %":    round((c.iloc[-1] / c.iloc[-21] - 1) * 100, 2) if len(c) > 21 else 0,
                "3M %":    round((c.iloc[-1] / c.iloc[-63] - 1) * 100, 2) if len(c) > 63 else 0,
            })
        except Exception:
            continue
    return pd.DataFrame(rows)


def mining_holdings_summary() -> pd.DataFrame:
    p = D.load_portfolio()
    snap = D.portfolio_snapshot()
    if snap.empty: return pd.DataFrame()
    total = snap["Value CAD"].sum()
    rows = []
    for ticker, meta in MINING_HOLDINGS.items():
        if ticker not in p or p[ticker].get("shares", 0) == 0: continue
        row = snap[snap["Ticker"] == ticker]
        if row.empty: continue
        r = row.iloc[0]
        rows.append({
            "Ticker": ticker, "Name": meta["name"], "Type": meta["type"],
            "Value CAD": round(r["Value CAD"], 0),
            "Weight %":  round(r["Weight %"], 2),
            "Gain %":    round(r["Gain %"], 1),
            "Day %":     round(r["Day Δ %"], 2),
        })
    df = pd.DataFrame(rows)
    if df.empty: return df
    return df.sort_values("Value CAD", ascending=False)


def correlation_to_gold(period: str = "6mo") -> pd.DataFrame:
    """Correlate each mining holding's returns to gold (GLD) and silver (SLV)."""
    p = D.load_portfolio()
    gold = D.history("GLD", period=period)
    silver = D.history("SLV", period=period)
    if gold.empty: return pd.DataFrame()
    gold_r = gold["Close"].pct_change().dropna()
    silver_r = silver["Close"].pct_change().dropna() if not silver.empty else pd.Series()

    rows = []
    for ticker in MINING_HOLDINGS:
        if ticker not in p or p[ticker].get("shares", 0) == 0: continue
        h = D.history(ticker, period=period)
        if h.empty: continue
        r = h["Close"].pct_change().dropna()
        corr_g = r.corr(gold_r)
        corr_s = r.corr(silver_r) if not silver_r.empty else 0
        rows.append({
            "Ticker": ticker,
            "Name":   MINING_HOLDINGS[ticker]["name"],
            "Corr to Gold":   round(float(corr_g), 2) if pd.notna(corr_g) else 0,
            "Corr to Silver": round(float(corr_s), 2) if pd.notna(corr_s) else 0,
        })
    return pd.DataFrame(rows).sort_values("Corr to Gold", ascending=False)


MINING_LESSON = """
### How to evaluate a mining company

**AISC (All-In Sustaining Cost)** — what it costs the company to produce one ounce of gold/silver including everything (mining, refining, exploration sustaining, G&A, royalties).
- **Gold AISC**: under $1,000/oz = excellent, $1,000-1,300 = good, over $1,500 = struggling
- **Silver AISC**: under $15/oz = excellent
- Compare to current **spot price** — the spread is the profit margin

**Reserve life** — years of production at current rate before running out.
- < 5 years: declining business
- 5-15 years: healthy
- > 15 years: long runway

**Reserves vs Resources** — *Reserves* are proven & economically mineable. *Resources* are larger but less certain. Always look at reserves first.

**Streaming vs Mining vs Royalty**
- **Streaming** (Wheaton WPM, Franco-Nevada FNV): pay upfront, get share of production. Less risk, lower upside.
- **Royalty** (Franco-Nevada FNV, Sandstorm SAND): get % of revenue. Even less risk than streaming.
- **Mining** (Barrick ABX, B2Gold BTO): operate mines. Most leverage to gold price + most risk.

**Key ratios to check**
- P/NAV (Price / Net Asset Value) — under 1 = trading at discount to mine value
- Free Cash Flow yield — > 8% = cheap
- Debt / EBITDA — > 3 = stretched

**For uranium (DML)**:
- U3O8 spot price is the catalyst. Currently elevated due to nuclear renaissance.
- Watch for **contract prices** vs spot — long-term utility contracts are 2-3 year leading indicator.

**For copper (FM, TECK, XBM)**:
- Inventories on LME (London Metal Exchange)
- China demand (real estate + EVs)
- Greenfield project pipeline
"""
