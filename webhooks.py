"""
Webhook integrations — Discord, Slack, generic POST.

Configured per-channel in .env (WEBHOOK_*_URL):
    webhook_discord_url: "https://discord.com/api/webhooks/..."
    webhook_slack_url:   "https://hooks.slack.com/services/..."
    webhook_generic_url: "https://your-server.com/portfolio-alert"

When configured, all alerts go to those URLs in addition to macOS/Telegram.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request

import intelligence as INTEL


def _post(url: str, payload: dict, timeout: int = 5) -> bool:
    try:
        req = urllib.request.Request(
            url, data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status in (200, 201, 204)
    except Exception:
        return False


def send_discord(title: str, message: str, color: int = 0x2563eb) -> bool:
    """Discord embed format."""
    s = INTEL.load_settings()
    url = s.get("webhook_discord_url")
    if not url: return False
    payload = {
        "embeds": [{
            "title":       title[:256],
            "description": message[:2000],
            "color":       color,
        }]
    }
    return _post(url, payload)


def send_slack(title: str, message: str) -> bool:
    """Slack incoming-webhook format."""
    s = INTEL.load_settings()
    url = s.get("webhook_slack_url")
    if not url: return False
    payload = {
        "text": f"*{title}*\n{message}",
        "blocks": [
            {"type": "header",  "text": {"type": "plain_text", "text": title[:150]}},
            {"type": "section", "text": {"type": "mrkdwn",     "text": message[:2500]}},
        ],
    }
    return _post(url, payload)


def send_generic(title: str, message: str, kind: str = "alert", extra: dict | None = None) -> bool:
    """Generic POST with a flat JSON payload."""
    s = INTEL.load_settings()
    url = s.get("webhook_generic_url")
    if not url: return False
    payload = {
        "kind":      kind,
        "title":     title,
        "message":   message,
        "source":    "portfolio-tracker",
        **(extra or {}),
    }
    return _post(url, payload)


def send_all(title: str, message: str, kind: str = "alert", color: int = 0x2563eb) -> dict:
    """Fire to all configured webhooks. Returns dict of which succeeded."""
    return {
        "discord": send_discord(title, message, color=color),
        "slack":   send_slack(title, message),
        "generic": send_generic(title, message, kind=kind),
    }


def test_all() -> dict:
    """Send a test message to every configured webhook."""
    return send_all(
        "🧪 Portfolio Tracker — test ping",
        "If you can see this, the webhook is working.",
        kind="test",
    )
