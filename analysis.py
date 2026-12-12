"""
Portfolio analysis: diversification, concentration, overlap, risk, recommendations.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List

import numpy as np
import pandas as pd

import data as D


# ─── Lookup tables ────────────────────────────────────────────────────────────
# Country / region tag per ticker pattern
def region_of(ticker: str, sector: str = "") -> str:
    t = ticker.upper()
    if t.endswith(".TO") or t.endswith(".V") or t.endswith(".CN"):
        return "Canada"
    if t.endswith(".NE"):
        return "US (via CDR)"
    if "." not in t:
        return "United States"
    return "International"

# ETF underlying region guesses (rough — could be improved with holdings lookup)
ETF_UNDERLYING_REGION = {
    "VFV.TO": "United States",
    "VSP.TO": "United States",
    "VUN.TO": "United States",
    "QQC.TO": "United States",
    "XIC.TO": "Canada",
    "HCAL.TO": "Canada",
    "XBM.TO": "Global",
    "XGD.TO": "Global",
    "CHPS.TO": "United States",
}


# ─── Concentration ────────────────────────────────────────────────────────────
def herfindahl(df: pd.DataFrame) -> float:
    """HHI on weights (0-1). >0.25 = high concentration, <0.10 = well-diversified."""
    if df.empty: return 0.0
    w = df["Value CAD"] / df["Value CAD"].sum()
    return float((w ** 2).sum())

def diversification_score(df: pd.DataFrame) -> int:
    """0–100. Higher = better diversified."""
    hhi = herfindahl(df)
    # Effective N positions = 1/HHI. Cap reward at N=20.
    eff_n = 1 / hhi if hhi else 0
    return int(min(100, eff_n / 20 * 100))

def concentration_table(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty: return df
    s = df.sort_values("Value CAD", ascending=False).reset_index(drop=True)
    s["Cum %"] = s["Weight %"].cumsum()
    return s[["Ticker", "Name", "Value CAD", "Weight %", "Cum %"]]


# ─── Geography / Currency exposure ────────────────────────────────────────────
def geographic_breakdown(df: pd.DataFrame) -> pd.Series:
    out = {}
    for _, row in df.iterrows():
        t = row["Ticker"]
        reg = ETF_UNDERLYING_REGION.get(t) or region_of(t, row.get("Sector", ""))
        out[reg] = out.get(reg, 0) + row["Value CAD"]
    return pd.Series(out).sort_values(ascending=False)

def currency_breakdown(df: pd.DataFrame) -> pd.Series:
    return df.groupby("Currency")["Value CAD"].sum().sort_values(ascending=False)


# ─── Risk ─────────────────────────────────────────────────────────────────────
def portfolio_beta(df: pd.DataFrame) -> float:
    if df.empty: return 0.0
    w = df["Value CAD"] / df["Value CAD"].sum()
    return float((w * df["Beta"].clip(-5, 5)).sum())

def realized_volatility(period: str = "1y") -> dict:
    """Returns annualized volatility & Sharpe-like ratio of the portfolio (excess over 0%)."""
    h = D.portfolio_history(period)
    if h.empty or "Portfolio" not in h:
        return {"vol": 0.0, "ret": 0.0, "sharpe": 0.0, "max_dd": 0.0}
    p = h["Portfolio"].dropna()
    rets = p.pct_change().dropna()
    if rets.empty:
        return {"vol": 0.0, "ret": 0.0, "sharpe": 0.0, "max_dd": 0.0}
    vol = float(rets.std() * np.sqrt(252))
    ret = float((p.iloc[-1] / p.iloc[0] - 1))
    sharpe = ret / vol if vol else 0.0
    # Max drawdown
    cummax = p.cummax()
    dd = (p / cummax - 1).min()
    return {"vol": vol, "ret": ret, "sharpe": float(sharpe), "max_dd": float(dd)}


# ─── Sector exposure vs benchmark (S&P/TSX-ish defaults) ─────────────────────
BENCHMARK_SECTORS = {
    "Financials":              0.32,
    "Energy":                  0.18,
    "Materials":               0.12,
    "Industrials":             0.13,
    "Technology":              0.09,
    "Communication Services":  0.04,
    "Consumer Discretionary":  0.04,
    "Consumer Staples":        0.04,
    "Utilities":               0.04,
    "Healthcare":              0.00,
}

def sector_vs_benchmark(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty: return pd.DataFrame()
    by_sector = df.groupby("Sector")["Value CAD"].sum()
    total = by_sector.sum()
    your = (by_sector / total).to_dict()
    rows = []
    sectors = set(BENCHMARK_SECTORS) | set(your)
    for s in sectors:
        y = your.get(s, 0) * 100
        b = BENCHMARK_SECTORS.get(s, 0) * 100
        rows.append({"Sector": s, "You %": y, "TSX %": b, "Δ %": y - b})
    return pd.DataFrame(rows).sort_values("You %", ascending=False)


# ─── Overlap detection (ETFs that hold things you also own directly) ─────────
ETF_TOP_HOLDINGS = {
    "VFV.TO": ["AAPL", "MSFT", "NVDA", "AMZN", "GOOG", "META", "TSLA"],
    "VSP.TO": ["AAPL", "MSFT", "NVDA", "AMZN", "GOOG", "META", "TSLA"],
    "VUN.TO": ["AAPL", "MSFT", "NVDA", "AMZN", "GOOG", "META", "TSLA"],
    "QQC.TO": ["AAPL", "MSFT", "NVDA", "AMZN", "GOOG", "META", "AVGO", "TSLA", "COST"],
    "XIC.TO": ["RY", "TD", "BMO", "BNS", "ENB", "CNQ", "CNR", "CP", "SHOP", "BN"],
    "HCAL.TO": ["RY", "TD", "BMO", "BNS", "CM", "NA"],
    "XBM.TO": ["FCX", "BHP", "RIO", "VALE"],
    "XGD.TO": ["ABX", "AEM", "NEM", "GFI", "BTO"],
    "CHPS.TO": ["NVDA", "AVGO", "AMD", "INTC", "QCOM", "LRCX", "AMAT", "ANET"],
}

def overlap_findings(df: pd.DataFrame) -> List[str]:
    out = []
    held = {t.replace(".NE", "").replace(".TO", "") for t in df["Ticker"]}
    for etf, holdings in ETF_TOP_HOLDINGS.items():
        if etf in df["Ticker"].values:
            dups = sorted(set(holdings) & held)
            if dups:
                out.append(f"**{etf}** overlaps with your direct positions in: {', '.join(dups)}")
    return out


# ─── Recommendations ─────────────────────────────────────────────────────────
@dataclass
class Finding:
    severity: str   # "high" | "med" | "low" | "good"
    title: str
    detail: str

def recommendations(df: pd.DataFrame) -> List[Finding]:
    if df.empty: return []
    findings: List[Finding] = []
    total = df["Value CAD"].sum()
    n = len(df)

    # Concentration in top 5
    top5 = df.nlargest(5, "Value CAD")["Value CAD"].sum()
    top5_pct = top5 / total * 100
    if top5_pct > 60:
        findings.append(Finding("high", "Top-heavy portfolio",
            f"Top 5 holdings = {top5_pct:.0f}% of portfolio. Idiosyncratic risk is high — a single name moving 20% would swing total value by ~{top5_pct*0.2/100*100:.1f}%."))
    elif top5_pct < 35:
        findings.append(Finding("good", "Well-spread top holdings",
            f"Top 5 = only {top5_pct:.0f}% of portfolio."))

    # Tiny positions
    tiny = df[df["Value CAD"] < total * 0.005]   # under 0.5%
    if len(tiny) >= 5:
        findings.append(Finding("med", f"{len(tiny)} positions under 0.5% of portfolio",
            f"Names too small to move the needle: {', '.join(tiny['Ticker'].head(10))}{'...' if len(tiny) > 10 else ''}. "
            f"Combined they're only ${tiny['Value CAD'].sum():,.0f}. Consider consolidating into higher-conviction names or selling for tax-loss harvesting."))

    # Position count vs portfolio size
    if total < 100_000 and n > 25:
        findings.append(Finding("high", "Too many positions for portfolio size",
            f"You have {n} holdings in a ${total:,.0f} portfolio — that's ~${total/n:,.0f} per name. "
            f"Trading frictions + cognitive load + slippage erode returns. Rule of thumb: under $100k, 10–20 names is plenty."))

    # Sector concentration
    by_sec = df.groupby("Sector")["Value CAD"].sum() / total * 100
    if "Materials" in by_sec and by_sec["Materials"] > 25:
        findings.append(Finding("high", f"Heavy in Materials ({by_sec['Materials']:.0f}%)",
            "Gold/silver/copper miners are correlated and volatile. TSX itself is only ~12% Materials. Consider trimming."))
    if "Energy" in by_sec and by_sec["Energy"] > 25:
        findings.append(Finding("high", f"Heavy in Energy ({by_sec['Energy']:.0f}%)",
            "Energy stocks move together with oil prices. Consider trimming if not a deliberate bet."))
    if "Financials" in by_sec and by_sec["Financials"] > 35:
        findings.append(Finding("med", f"Heavy in Financials ({by_sec['Financials']:.0f}%)",
            "Canadian banks are well-run but highly correlated. If you own a bank ETF plus RY, TD and BMO, you have the same bet several times over."))

    # ETF overlap
    for line in overlap_findings(df):
        findings.append(Finding("med", "ETF / single-stock overlap", line))

    # Currency
    ccy = currency_breakdown(df)
    usd_pct = ccy.get("USD", 0) / total * 100
    if usd_pct < 10 and total > 25_000:
        findings.append(Finding("med", f"Low USD exposure ({usd_pct:.0f}%)",
            "Most of your value is CAD-denominated. CDRs reduce this risk but you may want direct USD exposure for diversification."))

    # Beta
    beta = portfolio_beta(df)
    if beta > 1.3:
        findings.append(Finding("med", f"High beta ({beta:.2f})",
            "Portfolio likely amplifies market moves by ~{:.0f}%. Fine in bull markets, painful in drawdowns.".format((beta-1)*100)))
    elif beta < 0.7 and beta > 0:
        findings.append(Finding("good", f"Defensive beta ({beta:.2f})",
            "Portfolio likely moves less than the market."))

    # Losers
    losers = df[df["Gain %"] < -20].sort_values("Gain %")
    if len(losers) >= 3:
        names = ", ".join(losers["Ticker"].head(5))
        findings.append(Finding("med", f"{len(losers)} positions down >20%",
            f"Big losers: {names}. Decide: thesis still valid (hold) or broken (sell for TLH if in non-registered account)?"))

    # Big winners — trim candidates
    winners = df[df["Gain %"] > 50].sort_values("Gain %", ascending=False)
    if not winners.empty:
        names = ", ".join(winners["Ticker"].head(5))
        findings.append(Finding("low", f"{len(winners)} positions up >50%",
            f"Strong winners: {names}. Consider rebalancing if any is now >10% of portfolio."))

    # Diversification score
    score = diversification_score(df)
    if score < 50:
        findings.append(Finding("med", f"Low diversification score ({score}/100)",
            "Effective number of independent bets is low — your portfolio is more concentrated than the # of tickers suggests."))

    # Dividend income
    div_income = (df["Value CAD"] * df["Div Yield %"] / 100).sum()
    if div_income > total * 0.03:
        findings.append(Finding("good", f"Solid dividend income (~${div_income:,.0f}/yr)",
            f"That's a {div_income/total*100:.2f}% portfolio yield."))

    return findings


# ─── Rebalancing suggestions ─────────────────────────────────────────────────
def rebalance_to_targets(df: pd.DataFrame, targets: dict) -> pd.DataFrame:
    """targets = {sector: target_pct}. Returns trim/add table."""
    if df.empty or not targets: return pd.DataFrame()
    total = df["Value CAD"].sum()
    cur = df.groupby("Sector")["Value CAD"].sum() / total
    rows = []
    for sec, tgt in targets.items():
        c = cur.get(sec, 0) * 100
        delta = tgt - c
        rows.append({
            "Sector": sec, "Current %": c, "Target %": tgt, "Δ %": delta,
            "Action $": delta / 100 * total,
        })
    return pd.DataFrame(rows).sort_values("Δ %")
