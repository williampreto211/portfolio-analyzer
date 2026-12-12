"""
Privacy & Security audit module.

Documents exactly what data leaves the user's machine and what stays local.
The whole app is designed to run **offline-capable** — only ticker symbols
ever leave the device, never personal/account/credential data.
"""
from __future__ import annotations

import json
from pathlib import Path

import portfolios as _PF


ROOT = Path(__file__).parent


# What data flows look like (transparently documented)
NETWORK_CALLS = [
    {
        "service": "Yahoo Finance (yfinance)",
        "purpose": "Live stock/ETF prices, dividends, options, news headlines",
        "data_sent": ["Ticker symbols (e.g. RY.TO, NVDA.NE)"],
        "data_NOT_sent": [
            "Your account login or credentials (none stored — never asked for)",
            "Number of shares you own",
            "Your cost basis or P&L",
            "Your name, address, SIN, banking info",
            "Anything from your Wealthsimple account",
        ],
        "required":   True,
        "can_disable": False,
        "endpoint":   "https://query1.finance.yahoo.com",
    },
    {
        "service": "Anthropic API (Claude)",
        "purpose": "AI-generated portfolio briefing (only if you opt in)",
        "data_sent": [
            "Aggregate portfolio summary (totals, sector %, recent moves)",
            "Smart alert metadata (ticker, severity, headline)",
            "Holdings ticker + weight (anonymized — no shares/dollar amounts in prompt)",
        ],
        "data_NOT_sent": [
            "Your personal info",
            "Your trade journal",
            "Your raw transaction history",
            "Your name or any identifier",
            "Wealthsimple anything",
        ],
        "required": False,
        "can_disable": True,
        "endpoint": "https://api.anthropic.com",
        "trigger": "Only when you click 'LLM' mode on the 🤖 AI Briefing page AND have added an API key in Settings",
    },
    {
        "service": "Telegram Bot API",
        "purpose": "Mobile notifications (only if you opt in)",
        "data_sent": [
            "Alert messages (e.g. 'BB.TO hit your sell target $11')",
        ],
        "data_NOT_sent": [
            "Your portfolio totals",
            "Your login credentials",
            "Wealthsimple data",
            "Your full holdings list",
        ],
        "required": False,
        "can_disable": True,
        "endpoint": "https://api.telegram.org",
        "trigger": "Only fires if you configured a bot token + chat ID in Settings",
    },
]


# Everything that stays 100% local
LOCAL_ONLY = [
    "Wealthsimple CSV files you upload — never leave this Mac",
    "Your portfolio holdings (shares, avg cost, dollar values)",
    "Your cash balance and deposit history",
    "Your trade journal entries (reasoning, conviction, outcomes)",
    "Your price targets and stop-losses",
    "Your transactions.csv (every buy/sell)",
    "Your accounts.json (TFSA/RRSP/FHSA contribution room)",
    "Your action history with prices and outcomes",
    "Your notes on each position",
    "Your settings (themes, dashboard layout, etc.)",
    "Your cached prices (price_cache.json — works offline as fallback)",
]


# Files containing user data — show their location for transparency
def user_data_files() -> list[dict]:
    """Return list of all files that contain user data + their location."""
    active = _PF.get_active()
    base = _PF.portfolio_path(active)
    files = [
        ("portfolio.json",       "Holdings (tickers, shares, avg cost)"),
        ("cash.json",            "Cash balance + deposits"),
        ("transactions.csv",     "Buy/sell history"),
        ("price_targets.json",   "Your buy/sell/stop targets"),
        ("watchlist.json",       "Tracked tickers"),
        ("alerts.json",          "Custom price alerts"),
        ("journal.csv",          "Trade decisions journal"),
        ("accounts.json",        "TFSA/RRSP/FHSA settings"),
        ("action_history.json",  "Logged action history"),
        ("price_cache.json",     "Local cached prices (offline fallback)"),
    ]
    out = []
    for fname, what in files:
        p = base / fname
        out.append({
            "file": fname, "contents": what,
            "exists": p.exists(),
            "size_bytes": p.stat().st_size if p.exists() else 0,
            "path": str(p),
        })
    settings = ROOT / "settings.json"
    out.append({
        "file": "settings.json (root-level)", "contents": "App settings (theme, mobile, private mode, API keys)",
        "exists": settings.exists(),
        "size_bytes": settings.stat().st_size if settings.exists() else 0,
        "path": str(settings),
    })
    return out


def check_api_keys_set() -> dict:
    """Return which optional services have API keys configured (without exposing the keys)."""
    settings_file = ROOT / "settings.json"
    if not settings_file.exists():
        return {"anthropic": False, "telegram": False}
    try:
        s = json.load(open(settings_file))
        return {
            "anthropic": bool(s.get("anthropic_api_key")),
            "telegram":  bool(s.get("telegram_bot_token") and s.get("telegram_chat_id")),
        }
    except Exception:
        return {"anthropic": False, "telegram": False}


def offline_mode_explainer() -> str:
    return (
        "**Offline-capable:** If you disconnect from internet, the app keeps working — "
        "the disk price cache (`price_cache.json`) serves last-known prices. "
        "Notifications + live updates pause until you reconnect, but all your data and "
        "analytics remain fully accessible. Nothing is server-dependent."
    )
