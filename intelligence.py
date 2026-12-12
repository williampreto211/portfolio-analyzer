"""
Intelligence layer: smart combined alerts + portfolio commentary.

Two modes for commentary:
  - rule_commentary()   — always works, no API key needed
  - ai_commentary()     — uses Anthropic API if ANTHROPIC_API_KEY is set in .env
"""
from __future__ import annotations

import json
import os
import urllib.request
import urllib.parse
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

import analysis as A
import data as D
import extras as EXTRAS
import news as NEWS
import patterns as PAT
import signals as SIG

ROOT = Path(__file__).parent
SETTINGS_FILE = ROOT / "settings.json"


ENV_FILE = ROOT / ".env"

# Secrets live in .env (git-ignored), never in settings.json.
# settings key -> environment variable name
SECRET_KEYS = {
    "anthropic_api_key":   "ANTHROPIC_API_KEY",
    "telegram_bot_token":  "TELEGRAM_BOT_TOKEN",
    "telegram_chat_id":    "TELEGRAM_CHAT_ID",
    "smtp_user":           "SMTP_USER",
    "smtp_pass":           "SMTP_PASS",
    "smtp_to":             "SMTP_TO",
    "webhook_discord_url": "WEBHOOK_DISCORD_URL",
    "webhook_slack_url":   "WEBHOOK_SLACK_URL",
    "webhook_generic_url": "WEBHOOK_GENERIC_URL",
}


def _read_env() -> dict:
    """Minimal .env parser (KEY=value per line, # comments)."""
    env = {}
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text().splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def _write_env(updates: dict):
    env = _read_env()
    env.update({k: v for k, v in updates.items() if v is not None})
    lines = ["# Local secrets for Portfolio Analyzer. Git-ignored: never commit this file."]
    lines += [f"{k}={v}" for k, v in env.items() if v != ""]
    ENV_FILE.write_text("\n".join(lines) + "\n")
    try:
        ENV_FILE.chmod(0o600)
    except Exception:
        pass


def load_settings() -> dict:
    s = {}
    if SETTINGS_FILE.exists():
        try:
            s = json.load(open(SETTINGS_FILE))
        except Exception:
            s = {}
    env = _read_env()
    for key, var in SECRET_KEYS.items():
        val = os.environ.get(var) or env.get(var)
        if val:
            s[key] = val
    return s


def save_settings(s: dict):
    s = dict(s)
    secrets = {var: s.pop(key) for key, var in SECRET_KEYS.items() if key in s}
    if secrets:
        _write_env(secrets)
    with open(SETTINGS_FILE, "w") as f:
        json.dump(s, f, indent=2)


# ─── Telegram bot integration ────────────────────────────────────────────────
def telegram_send(message: str) -> bool:
    """Send a notification via Telegram bot.
    Setup: create bot via @BotFather, send /start to your bot, get chat_id."""
    s = load_settings()
    token = s.get("telegram_bot_token")
    chat_id = s.get("telegram_chat_id")
    if not token or not chat_id:
        return False
    try:
        url = f"https://api.telegram.org/bot{token}/sendMessage"
        data = urllib.parse.urlencode({
            "chat_id": chat_id, "text": message, "parse_mode": "Markdown",
        }).encode()
        with urllib.request.urlopen(url, data=data, timeout=5) as r:
            return r.status == 200
    except Exception:
        return False


# ─── JSON API export (for external clients like menu bar apps) ───────────────
def portfolio_json_snapshot() -> dict:
    """Compact JSON snapshot for external consumers."""
    import data as D
    import extras as EXTRAS
    import health as HEALTH
    snap = D.portfolio_snapshot()
    totals = EXTRAS.portfolio_totals()
    hs = HEALTH.health_score()
    return {
        "ts": pd.Timestamp.now().isoformat(),
        "totals": {k: float(v) if isinstance(v, (int, float)) else v
                   for k, v in totals.items()},
        "health_score": hs.get("score", 0),
        "holdings": (snap[["Ticker", "Value CAD", "Day Δ %", "Gain %", "Weight %"]]
                     .round(2).to_dict("records") if not snap.empty else []),
        "n_alerts": len(smart_alerts()),
    }


# ─── Smart combined alerts ────────────────────────────────────────────────────
@dataclass
class SmartAlert:
    ticker: str
    severity: str          # "high" | "med" | "low"
    headline: str
    detail: str
    confluence: int        # # of confirming signals

def smart_alerts() -> list[SmartAlert]:
    """Cross-reference target hits + technical signals + news sentiment + patterns.
    Only fires when ≥2 confirming signals stack. Eliminates noise."""
    out: list[SmartAlert] = []
    p = D.load_portfolio()
    targets = SIG.load_targets()

    for ticker, h in p.items():
        if h.get("shares", 0) == 0: continue
        price = D.get_price(ticker) or 0
        if not price: continue

        confirms_bull = []
        confirms_bear = []

        # Signal/pattern
        sig = SIG.compute_signal(ticker, targets.get(ticker))
        if sig:
            if sig.score >= 2: confirms_bull.append(f"signal score +{sig.score} ({sig.tag})")
            if sig.score <= -2: confirms_bear.append(f"signal score {sig.score} ({sig.tag})")

        # Candle patterns
        hist = D.history(ticker, period="3mo")
        if not hist.empty:
            pats = PAT.detect_all(hist)
            for pp in pats:
                if pp.direction > 0 and pp.confidence >= 0.7:
                    confirms_bull.append(f"{pp.name} pattern")
                elif pp.direction < 0 and pp.confidence >= 0.7:
                    confirms_bear.append(f"{pp.name} pattern")

        # News sentiment
        try:
            articles = NEWS.news_for_ticker(ticker)[:5]
            bull_n = sum(1 for a in articles if a["sentiment"] > 0)
            bear_n = sum(1 for a in articles if a["sentiment"] < 0)
            if bull_n >= 2: confirms_bull.append(f"{bull_n} bullish headlines today")
            if bear_n >= 2: confirms_bear.append(f"{bear_n} bearish headlines today")
        except Exception:
            pass

        # Target hits — auto-high severity
        t = targets.get(ticker, {})
        if t.get("sell") and price >= float(t["sell"]):
            out.append(SmartAlert(ticker, "high",
                f"🔴 SELL target hit @ ${price:.2f}",
                f"Target ${float(t['sell']):.2f}. Notes: {t.get('notes', '')}. " +
                ("Confirmed by: " + "; ".join(confirms_bear) if confirms_bear else ""),
                len(confirms_bear) + 1))
            continue
        if t.get("entry") and price <= float(t["entry"]):
            out.append(SmartAlert(ticker, "high",
                f"🟢 BUY target hit @ ${price:.2f}",
                f"Target ${float(t['entry']):.2f}. Notes: {t.get('notes', '')}. " +
                ("Confirmed by: " + "; ".join(confirms_bull) if confirms_bull else ""),
                len(confirms_bull) + 1))
            continue
        if t.get("stop") and price <= float(t["stop"]):
            out.append(SmartAlert(ticker, "high",
                f"⛔ STOP-LOSS hit @ ${price:.2f}",
                f"Stop ${float(t['stop']):.2f}. Notes: {t.get('notes', '')}",
                1))
            continue

        # No target hit — fire on confluence
        if len(confirms_bull) >= 2:
            out.append(SmartAlert(ticker, "med",
                f"🟢 Bullish confluence on {ticker} @ ${price:.2f}",
                "Stacking signals: " + " + ".join(confirms_bull),
                len(confirms_bull)))
        elif len(confirms_bear) >= 2:
            out.append(SmartAlert(ticker, "med",
                f"🔴 Bearish confluence on {ticker} @ ${price:.2f}",
                "Stacking signals: " + " + ".join(confirms_bear),
                len(confirms_bear)))
    return sorted(out, key=lambda a: (-{"high":2,"med":1,"low":0}[a.severity], -a.confluence))


# ─── Rule-based commentary (always available) ────────────────────────────────
def rule_commentary() -> str:
    snap = D.portfolio_snapshot()
    totals = EXTRAS.portfolio_totals()
    findings = A.recommendations(snap) if not snap.empty else []
    alerts = smart_alerts()

    lines = []
    lines.append(f"### Portfolio Briefing — {pd.Timestamp.now().strftime('%B %d, %Y')}\n")

    # Overall stance
    lines.append(f"**Stance:** ${totals['total_value']:,.0f} total "
                 f"({totals['all_time_pct']:+.2f}% all-time vs ${totals['deposits']:,.0f} deposited). "
                 f"Cash buffer: ${totals['cash']:,.0f} ({totals['cash_pct_of_total']:.1f}%).\n")

    if not snap.empty:
        day_chg = snap["Day Δ CAD"].sum()
        winners = snap[snap["Day Δ %"] > 0]
        losers  = snap[snap["Day Δ %"] < 0]
        lines.append(f"**Today:** {len(winners)} green vs {len(losers)} red. "
                     f"Net day P&L ${day_chg:+,.0f}.\n")

    # High-conviction alerts
    high = [a for a in alerts if a.severity == "high"]
    if high:
        lines.append("**🎯 Action items (target hits):**")
        for a in high[:5]:
            lines.append(f"- {a.headline} — {a.detail}")
        lines.append("")

    # Medium confluence
    med = [a for a in alerts if a.severity == "med"]
    if med:
        lines.append("**📡 Confluence signals (worth watching):**")
        for a in med[:5]:
            lines.append(f"- {a.headline} — {a.detail}")
        lines.append("")

    # Top findings
    if findings:
        lines.append("**🔍 Structural notes:**")
        sev_order = {"high": 0, "med": 1, "low": 2, "good": 3}
        for f in sorted(findings, key=lambda x: sev_order.get(x.severity, 9))[:5]:
            emoji = {"high":"🔴","med":"🟡","low":"🔵","good":"🟢"}.get(f.severity,"⚪")
            lines.append(f"- {emoji} **{f.title}** — {f.detail}")
        lines.append("")

    # Closing
    lines.append("\n*Rule-based commentary. For LLM-powered commentary, "
                 "add your `ANTHROPIC_API_KEY` to `.env`.*")
    return "\n".join(lines)


# ─── Optional LLM commentary ─────────────────────────────────────────────────
def ai_commentary() -> str:
    """If API key available, use Claude to generate richer commentary."""
    s = load_settings()
    api_key = s.get("anthropic_api_key") or os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        return rule_commentary()

    try:
        import anthropic
    except ImportError:
        return rule_commentary() + "\n\n*Install `anthropic` package to enable AI commentary: `pip install anthropic`*"

    snap = D.portfolio_snapshot()
    totals = EXTRAS.portfolio_totals()
    alerts = smart_alerts()

    # Compact context for the LLM
    context = {
        "totals": {k: v for k, v in totals.items() if isinstance(v, (int, float, str))},
        "holdings_summary": (
            snap[["Ticker", "Sector", "Value CAD", "Weight %", "Gain %", "Day Δ %"]]
                .round(2).to_dict("records") if not snap.empty else []
        ),
        "smart_alerts": [
            {"ticker": a.ticker, "severity": a.severity,
             "headline": a.headline, "detail": a.detail, "confluence": a.confluence}
            for a in alerts[:10]
        ],
    }

    prompt = f"""You are a no-nonsense portfolio analyst. Review this snapshot and write a punchy briefing for the user — 250 words max.

Cover:
1. Overall stance (winning/losing/neutral, key drivers)
2. The 2-3 most important action items today
3. One structural concern about the portfolio
4. One specific opportunity (be concrete — name + reason)

Be direct. Use markdown formatting with bullets. Don't hedge or disclaim. Skip pleasantries.

DATA:
{json.dumps(context, default=str, indent=2)}"""

    try:
        client = anthropic.Anthropic(api_key=api_key)
        msg = client.messages.create(
            model="claude-sonnet-4-5",
            max_tokens=800,
            messages=[{"role": "user", "content": prompt}],
        )
        return "### 🤖 AI Briefing\n\n" + msg.content[0].text
    except Exception as e:
        return rule_commentary() + f"\n\n*AI commentary failed: {e}*"
