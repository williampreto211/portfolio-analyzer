"""
Local-only usage analytics. NO external service, NO telemetry leaving the device.

Just a simple counter of page visits + last-used pages, stored in a local JSON file.
Useful for: "which pages do I actually use?" / "what hasn't been opened in 30 days?"
"""
from __future__ import annotations

import json
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).parent
STATS_FILE = ROOT / "local_usage.json"


def _load() -> dict:
    if STATS_FILE.exists():
        try: return json.load(open(STATS_FILE))
        except Exception: return {}
    return {"page_visits": {}, "last_visit": {}, "first_seen": {}, "daily_opens": {}}


def _save(d: dict):
    json.dump(d, open(STATS_FILE, "w"), indent=2)


def log_page_visit(page: str):
    d = _load()
    d.setdefault("page_visits", {})
    d.setdefault("last_visit", {})
    d.setdefault("first_seen", {})
    d.setdefault("daily_opens", {})
    today = date.today().isoformat()
    d["page_visits"][page] = d["page_visits"].get(page, 0) + 1
    d["last_visit"][page] = datetime.now().isoformat()
    if page not in d["first_seen"]:
        d["first_seen"][page] = datetime.now().isoformat()
    d["daily_opens"][today] = d["daily_opens"].get(today, 0) + 1
    _save(d)


def page_stats() -> list[dict]:
    d = _load()
    visits = d.get("page_visits", {})
    last   = d.get("last_visit", {})
    out = []
    today = date.today()
    for p, n in sorted(visits.items(), key=lambda x: -x[1]):
        last_iso = last.get(p, "")
        days_ago = None
        if last_iso:
            try:
                days_ago = (today - datetime.fromisoformat(last_iso).date()).days
            except Exception:
                pass
        out.append({
            "Page": p, "Visits": n,
            "Last visit": last_iso[:10] if last_iso else "—",
            "Days ago": days_ago if days_ago is not None else 0,
        })
    return out


def usage_streak() -> dict:
    """Compute consecutive-day usage streak (gamification)."""
    d = _load()
    days = sorted(d.get("daily_opens", {}).keys(), reverse=True)
    if not days: return {"current_streak": 0, "longest_streak": 0, "total_days": 0}
    today = date.today()
    streak = 0
    cur = today
    for d_str in days:
        try:
            day = date.fromisoformat(d_str)
        except Exception: continue
        if day == cur:
            streak += 1
            cur = cur - timedelta(days=1)
        else:
            break
    # Longest streak (any window)
    longest = 0; current = 0
    prev = None
    for d_str in reversed(days):
        try:
            day = date.fromisoformat(d_str)
        except Exception: continue
        if prev is None or day - prev == timedelta(days=1):
            current += 1
            longest = max(longest, current)
        else:
            current = 1
        prev = day
    return {
        "current_streak": streak,
        "longest_streak": longest,
        "total_days":     len(days),
    }


def unused_pages(threshold_days: int = 30) -> list[str]:
    """Pages not visited in N+ days — candidates to hide from sidebar."""
    d = _load()
    today = date.today()
    out = []
    for p, last_iso in d.get("last_visit", {}).items():
        try:
            days = (today - datetime.fromisoformat(last_iso).date()).days
            if days >= threshold_days:
                out.append(p)
        except Exception:
            continue
    return out
