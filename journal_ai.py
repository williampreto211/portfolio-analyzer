"""
AI Journal Review — uses Claude to analyze your trade journal for patterns.

Looks for:
  - Win rate by conviction level (do your "high conviction" trades actually win?)
  - Common reason-patterns in winners vs losers
  - Behavioral biases (chasing, anchoring, sunk-cost fallacy)
  - Recurring tickers (obsession vs disciplined cycling)
  - Time-of-week / time-of-month patterns

Falls back to rule-based analysis if no Anthropic API key.
"""
from __future__ import annotations

import json
import os

import pandas as pd

import journal as J
import intelligence as INTEL


def rule_based_review() -> dict:
    """Pattern analysis with no LLM — just stats."""
    df = J.load_journal()
    if df.empty:
        return {"note": "No journal entries yet. Start logging via Pre-Trade Checklist."}

    closed = df[df["outcome"].isin(["win", "loss", "breakeven"])]
    findings = []

    # Win rate by conviction
    if "conviction" in df.columns and len(closed) >= 5:
        for conv in ("low", "medium", "high"):
            sub = closed[closed["conviction"] == conv]
            if len(sub) >= 3:
                wins = (sub["outcome"] == "win").sum()
                wr = wins / len(sub) * 100
                findings.append({
                    "category": "Win rate by conviction",
                    "finding": f"**{conv.capitalize()} conviction:** {wr:.0f}% win rate ({wins}/{len(sub)})",
                    "verdict": ("✅ Good" if wr >= 55 else "⚠️ Below average") if wr > 0 else "🔴 Bad",
                })

    # Most-traded tickers
    if "ticker" in df.columns:
        top = df["ticker"].value_counts().head(3)
        if not top.empty:
            findings.append({
                "category": "Repeat tickers",
                "finding": "Most-traded tickers: " + ", ".join(f"{t}({n})" for t, n in top.items()),
                "verdict": "🟡 Watch for obsession" if top.iloc[0] >= 5 else "✅ Healthy diversification",
            })

    # Decision mix
    if "decision" in df.columns:
        mix = df["decision"].value_counts(normalize=True) * 100
        if "BUY" in mix and mix["BUY"] > 80:
            findings.append({
                "category": "Decision balance",
                "finding": f"{mix.get('BUY', 0):.0f}% of decisions are BUYs",
                "verdict": "⚠️ Almost no sells — do you actually rebalance?",
            })

    # Recent activity
    if len(df) >= 10:
        recent_30 = len(df[pd.to_datetime(df["date"]) > pd.Timestamp.now() - pd.Timedelta(days=30)])
        if recent_30 > 20:
            findings.append({
                "category": "Activity",
                "finding": f"{recent_30} decisions in last 30 days",
                "verdict": "🚩 Possibly over-trading. Best returns come from inaction.",
            })

    return {
        "n_total": len(df),
        "n_closed": len(closed),
        "win_rate_overall": ((closed["outcome"] == "win").sum() / len(closed) * 100) if len(closed) else 0,
        "findings": findings,
    }


def ai_review() -> str:
    """Uses Claude to do a richer review. Falls back to rule_based_review."""
    s = INTEL.load_settings()
    api_key = s.get("anthropic_api_key") or os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        return _format_rule_review(rule_based_review())

    df = J.load_journal()
    if df.empty:
        return "_No journal entries yet._"

    try:
        import anthropic
    except ImportError:
        return _format_rule_review(rule_based_review()) + \
               "\n\n_(Install `anthropic` to enable AI commentary.)_"

    # Compact context — last 50 entries
    context = df.tail(50).to_dict("records")
    prompt = f"""You are a no-nonsense trading coach. The user has logged the following trade decisions in their journal.

For each, they noted the ticker, action (BUY/SELL/TRIM/etc), price, reason/thesis, conviction (low/medium/high), and (where closed) the outcome (win/loss/breakeven).

Analyze in 350 words MAX:

1. **Win rate by conviction** — Are high-conviction trades actually winning?
2. **Recurring patterns in winners vs losers** — What's their thesis style work?
3. **Behavioral biases visible in the data** — chasing, anchoring, sunk-cost, FOMO
4. **One concrete behavioral change** to recommend

Be direct. Use markdown bullets. No hedging.

JOURNAL DATA:
{json.dumps(context, default=str, indent=2)}"""

    try:
        client = anthropic.Anthropic(api_key=api_key)
        msg = client.messages.create(
            model="claude-sonnet-4-5",
            max_tokens=1000,
            messages=[{"role": "user", "content": prompt}],
        )
        return "### 🤖 AI Journal Review\n\n" + msg.content[0].text
    except Exception as e:
        return _format_rule_review(rule_based_review()) + f"\n\n_AI fallback used: {e}_"


def _format_rule_review(r: dict) -> str:
    out = ["### 📋 Rule-based Journal Review\n"]
    if "note" in r:
        out.append(r["note"])
        return "\n".join(out)
    out.append(f"**Total entries:** {r['n_total']} · **Closed:** {r['n_closed']} · "
               f"**Overall win rate:** {r['win_rate_overall']:.0f}%\n")
    if r["findings"]:
        out.append("**Findings:**")
        for f in r["findings"]:
            out.append(f"- *{f['category']}:* {f['finding']} → {f['verdict']}")
    else:
        out.append("_Not enough data yet — need at least 5 closed trades to surface patterns._")
    out.append("\n*Add your `ANTHROPIC_API_KEY` to settings for richer LLM-powered review.*")
    return "\n".join(out)
