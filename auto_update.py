"""
Auto-update checker — non-intrusive, opt-in.

Polls GitHub releases ~once per day. If a newer version exists, shows a
dismissible banner with upgrade instructions. Never downloads anything
automatically — user always controls.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from pathlib import Path

import about

ROOT = Path(__file__).parent
CACHE_FILE = ROOT / ".update_check.json"

# Update this to your real repo when published
GITHUB_REPO = "yourname/portfolio-tracker"
CHECK_INTERVAL_SECONDS = 24 * 3600


def _load_cache() -> dict:
    if CACHE_FILE.exists():
        try: return json.load(open(CACHE_FILE))
        except Exception: return {}
    return {}


def _save_cache(d: dict):
    json.dump(d, open(CACHE_FILE, "w"))


def _version_tuple(v: str) -> tuple:
    """Convert '1.2.3' → (1, 2, 3) for comparison."""
    try:
        return tuple(int(x) for x in v.lstrip("v").split("."))
    except Exception:
        return (0, 0, 0)


def check_for_updates(force: bool = False) -> dict:
    """Returns dict with `current_version`, `latest_version`, `update_available`, `release_url`.
    Caches result; only hits GitHub once per 24h unless force=True."""
    cache = _load_cache()
    now = time.time()

    if not force and cache.get("last_check_ts"):
        if now - cache["last_check_ts"] < CHECK_INTERVAL_SECONDS:
            return cache.get("result") or _no_update()

    try:
        url = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
        req = urllib.request.Request(url, headers={"User-Agent": "portfolio-tracker"})
        with urllib.request.urlopen(req, timeout=4) as r:
            data = json.loads(r.read())
        latest = data.get("tag_name", "").lstrip("v")
        url    = data.get("html_url", "")
    except Exception:
        cache["last_check_ts"] = now
        cache["result"] = _no_update()
        _save_cache(cache)
        return cache["result"]

    current = about.VERSION
    update_available = _version_tuple(latest) > _version_tuple(current)
    result = {
        "current_version":  current,
        "latest_version":   latest,
        "update_available": update_available,
        "release_url":      url,
    }
    cache["last_check_ts"] = now
    cache["result"] = result
    _save_cache(cache)
    return result


def _no_update() -> dict:
    return {
        "current_version":  about.VERSION,
        "latest_version":   about.VERSION,
        "update_available": False,
        "release_url":      "",
    }


def dismiss_until(version: str):
    """User clicked 'dismiss' — don't re-show for this version."""
    cache = _load_cache()
    cache["dismissed_version"] = version
    _save_cache(cache)


def is_dismissed(version: str) -> bool:
    return _load_cache().get("dismissed_version") == version
