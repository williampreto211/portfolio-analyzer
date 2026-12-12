"""
Earnings context + LLM summarization.

We don't have access to actual earnings call transcripts (Seeking Alpha paywalls,
Motley Fool paywalls). What we CAN do:
  - Pull earnings history from yfinance (actuals vs estimates, surprise %)
  - Pull recent earnings-related news headlines
  - Optionally feed all of that to Claude to generate a concise context brief
"""
from __future__ import annotations

import os
from datetime import date

import pandas as pd
import yfinance as yf

import data as D
import intelligence as INTEL
import news as NEWS


def earnings_history(ticker: str) -> pd.DataFrame:
    """Recent earnings dates with actuals vs estimates."""
    try:
        tk = yf.Ticker(ticker)
        df = tk.earnings_dates
        if df is None or df.empty: return pd.DataFrame()
        df = df.reset_index().rename(columns={"index": "Date"})
        # Normalize column names — yfinance changed these
        rename = {}
        for c in df.columns:
            cl = c.lower()
            if "estimate" in cl or "epsestimate" in cl: rename[c] = "EPS Estimate"
            elif "actual" in cl or "reportedeps" in cl: rename[c] = "EPS Actual"
            elif "surprise" in cl: rename[c] = "Surprise %"
            elif "date" in cl or c == "Earnings Date": rename[c] = "Date"
        df = df.rename(columns=rename)
        return df
    except Exception:
        return pd.DataFrame()


def earnings_context(ticker: str) -> dict:
    """Compact context bundle for one ticker."""
    info = D.get_info(ticker)
    hist = earnings_history(ticker).head(8)
    news_items = NEWS.news_for_ticker(ticker)[:5]
    return {
        "ticker": ticker,
        "name": info.get("shortName") or ticker,
        "sector": info.get("sector"),
        "industry": info.get("industry"),
        "price": info.get("currentPrice") or info.get("regularMarketPrice"),
        "market_cap_b": (info.get("marketCap") or 0) / 1e9,
        "fwd_pe": info.get("forwardPE"),
        "trailing_pe": info.get("trailingPE"),
        "eps_growth": info.get("earningsGrowth"),
        "rev_growth": info.get("revenueGrowth"),
        "analyst_target": info.get("targetMeanPrice"),
        "analyst_count": info.get("numberOfAnalystOpinions"),
        "recommendation": info.get("recommendationMean"),
        "earnings_history": hist.to_dict("records") if not hist.empty else [],
        "recent_news": [{"title": n["title"], "sentiment": n["sentiment"]} for n in news_items],
        "business_summary": (info.get("longBusinessSummary") or "")[:1500],
    }


def summarize(ticker: str) -> str:
    """LLM-generated earnings & business context. Falls back to deterministic summary."""
    ctx = earnings_context(ticker)

    s = INTEL.load_settings()
    api_key = s.get("anthropic_api_key") or os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        return _deterministic_summary(ctx)

    try:
        import anthropic
    except ImportError:
        return _deterministic_summary(ctx) + "\n\n*Install `anthropic` for LLM summary.*"

    prompt = f"""You are an equity analyst. Given the following data on {ctx['ticker']} ({ctx['name']}),
write a punchy 200-word briefing covering:

1. Business — what does this company do (1 sentence)
2. Recent earnings track record — beats vs misses, EPS trajectory
3. Valuation — is fwd P/E reasonable vs growth
4. Analyst stance + price target context
5. Key risks or catalysts (from news headlines)
6. Bottom line — bull or bear case in one sentence

Be direct. Use markdown bullets. No hedging language ("could potentially", "may consider").

DATA:
{ctx}"""
    try:
        client = anthropic.Anthropic(api_key=api_key)
        msg = client.messages.create(
            model="claude-sonnet-4-5", max_tokens=700,
            messages=[{"role": "user", "content": prompt}],
        )
        return f"### 🤖 AI Earnings Brief — {ctx['ticker']}\n\n" + msg.content[0].text
    except Exception as e:
        return _deterministic_summary(ctx) + f"\n\n*LLM failed: {e}*"


def _deterministic_summary(ctx: dict) -> str:
    lines = [f"### {ctx['ticker']} — {ctx['name']}"]
    if ctx.get("business_summary"):
        lines.append(ctx["business_summary"][:400] + "…")

    lines.append("\n**Quick stats**")
    if ctx.get("price"): lines.append(f"- Price: ${ctx['price']:.2f}")
    if ctx.get("market_cap_b"): lines.append(f"- Market cap: ${ctx['market_cap_b']:.1f}B")
    if ctx.get("fwd_pe"): lines.append(f"- Forward P/E: {ctx['fwd_pe']:.1f}")
    if ctx.get("eps_growth"): lines.append(f"- EPS growth: {ctx['eps_growth']*100:+.0f}%")
    if ctx.get("rev_growth"): lines.append(f"- Revenue growth: {ctx['rev_growth']*100:+.0f}%")

    if ctx.get("analyst_target") and ctx.get("price"):
        upside = (ctx["analyst_target"] / ctx["price"] - 1) * 100
        lines.append(f"\n**Analyst consensus** ({ctx.get('analyst_count', 0)} analysts):")
        lines.append(f"- Mean target ${ctx['analyst_target']:.2f} ({upside:+.1f}% upside)")
        if ctx.get("recommendation"):
            lines.append(f"- Rating: {ctx['recommendation']:.1f} (1=Strong Buy, 5=Sell)")

    if ctx.get("earnings_history"):
        lines.append("\n**Recent earnings**")
        for e in ctx["earnings_history"][:4]:
            d = e.get("Date", "?")
            est = e.get("EPS Estimate", "—")
            act = e.get("EPS Actual", "—")
            sup = e.get("Surprise %", "—")
            lines.append(f"- {d}: est {est}, actual {act}, surprise {sup}")

    if ctx.get("recent_news"):
        lines.append("\n**Recent headlines**")
        for n in ctx["recent_news"][:3]:
            badge = "🟢" if n["sentiment"] > 0 else "🔴" if n["sentiment"] < 0 else "⚪"
            lines.append(f"- {badge} {n['title']}")

    return "\n".join(lines)
