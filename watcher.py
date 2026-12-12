"""
Background watcher daemon.
- Polls prices every WATCH_INTERVAL seconds (default 300s = 5 min).
- Checks user-set price targets (entry/sell/stop) for every holding.
- Checks active alerts from alerts.json.
- Fires macOS notifications via osascript when conditions trigger.
- Dedupes so it doesn't spam: tracks last-fired state in watcher_state.json.
- Writes a rolling log to watcher.log.

Run manually:        python watcher.py
Run continuously:    handled by LaunchAgent (see launchagents/)
"""
from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import data as D
import signals as S
import intelligence as INTEL
import intraday as INTRA
import edge as EDGE
import guards as GUARDS
import webhooks as WH

ROOT = Path(__file__).parent
STATE_FILE = ROOT / "watcher_state.json"
LOG_FILE   = ROOT / "watcher.log"

WATCH_INTERVAL = int(os.environ.get("WATCH_INTERVAL", "300"))   # seconds

logging.basicConfig(
    filename=LOG_FILE, level=logging.INFO,
    format="%(asctime)s  %(levelname)s  %(message)s",
)
log = logging.getLogger("watcher")


# ─── macOS notifications ──────────────────────────────────────────────────────
def notify(title: str, message: str, subtitle: str = ""):
    """Fire a macOS notification banner + optional Telegram."""
    safe = lambda s: s.replace('"', "'").replace("\\", "")
    script = (
        f'display notification "{safe(message)}" '
        f'with title "{safe(title)}" '
        f'subtitle "{safe(subtitle)}" '
        f'sound name "Glass"'
    )
    try:
        subprocess.run(["osascript", "-e", script], check=False, timeout=5)
        log.info(f"notify: {title} — {message}")
    except Exception as e:
        log.error(f"notify failed: {e}")

    # Telegram (silent if not configured)
    try:
        INTEL.telegram_send(f"*{title}*\n{message}" + (f"\n_{subtitle}_" if subtitle else ""))
    except Exception:
        pass

    # Webhooks — Discord/Slack/generic (all silent if not configured)
    try:
        WH.send_all(title, message + (f"\n_{subtitle}_" if subtitle else ""))
    except Exception:
        pass


# ─── State (dedupe) ───────────────────────────────────────────────────────────
def load_state() -> dict:
    if STATE_FILE.exists():
        with open(STATE_FILE) as f:
            return json.load(f)
    return {}

def save_state(s: dict):
    with open(STATE_FILE, "w") as f:
        json.dump(s, f, indent=2)


# ─── Checks ───────────────────────────────────────────────────────────────────
def check_targets(state: dict) -> dict:
    """Check user-set price targets per holding."""
    p = D.load_portfolio()
    targets = S.load_targets()
    for ticker, holding in p.items():
        if holding.get("shares", 0) == 0:
            continue
        t = targets.get(ticker)
        if not t:
            continue
        price = D.get_price(ticker)
        if not price:
            continue
        key = ticker

        sell = t.get("sell")
        entry = t.get("entry")
        stop = t.get("stop")

        last = state.get(key, {})

        if sell is not None and price >= float(sell) and not last.get("sell_fired"):
            notify("SELL target hit 🔴", f"{ticker} @ ${price:.2f} (target ${float(sell):.2f})",
                   t.get("notes") or "")
            last["sell_fired"] = True
        elif sell is not None and price < float(sell) * 0.97:
            last["sell_fired"] = False   # reset if it backs off >3%

        if entry is not None and price <= float(entry) and not last.get("entry_fired"):
            notify("BUY target hit 🟢", f"{ticker} @ ${price:.2f} (target ${float(entry):.2f})",
                   t.get("notes") or "")
            last["entry_fired"] = True
        elif entry is not None and price > float(entry) * 1.03:
            last["entry_fired"] = False

        if stop is not None and price <= float(stop) and not last.get("stop_fired"):
            notify("STOP-LOSS hit ⛔", f"{ticker} @ ${price:.2f} (stop ${float(stop):.2f})",
                   t.get("notes") or "")
            last["stop_fired"] = True

        state[key] = last
    return state


def check_alerts(state: dict) -> dict:
    """Check ad-hoc alerts.json items."""
    alerts = D.load_alerts()
    for i, a in enumerate(alerts):
        ticker = a["ticker"]
        cond   = a["cond"]
        target = float(a["target"])
        price  = D.get_price(ticker)
        if not price:
            continue
        triggered = (cond == "above" and price >= target) or \
                    (cond == "below" and price <= target)
        key = f"alert:{i}:{ticker}:{cond}:{target}"
        if triggered and not state.get(key):
            notify(f"Alert: {ticker} {cond} ${target}",
                   f"Current price ${price:.2f}", "")
            state[key] = True
        elif not triggered:
            state[key] = False
    return state


def check_big_moves(state: dict, threshold_pct: float = 5.0) -> dict:
    """Notify on any holding moving >threshold% intraday."""
    p = D.load_portfolio()
    for ticker, holding in p.items():
        if holding.get("shares", 0) == 0:
            continue
        info = D.get_info(ticker)
        price = info.get("currentPrice") or info.get("regularMarketPrice")
        prev  = info.get("regularMarketPreviousClose") or info.get("previousClose")
        if not price or not prev:
            continue
        pct = (price / prev - 1) * 100
        today_key = f"bigmove:{ticker}:{datetime.now().strftime('%Y-%m-%d')}"
        if abs(pct) >= threshold_pct and not state.get(today_key):
            arrow = "📈" if pct > 0 else "📉"
            notify(f"{arrow} {ticker} {pct:+.1f}% today",
                   f"@ ${price:.2f} (was ${prev:.2f})",
                   holding.get("name", ""))
            state[today_key] = True
    return state


# ─── Main loop ────────────────────────────────────────────────────────────────
def check_smart_alerts(state: dict) -> dict:
    """Combined-signal alerts — fire when ≥2 confirming signals align."""
    try:
        alerts = INTEL.smart_alerts()
    except Exception as e:
        log.error(f"smart_alerts failed: {e}")
        return state
    today = datetime.now().strftime("%Y-%m-%d")
    for a in alerts:
        key = f"smart:{today}:{a.ticker}:{a.severity}"
        if a.severity == "high" or not state.get(key):
            notify(a.headline, a.detail[:160] + ("…" if len(a.detail) > 160 else ""),
                   f"Confluence x{a.confluence}")
            state[key] = True
    return state


def check_intraday(state: dict) -> dict:
    """Intraday actionable signals — only during market hours.
    4-hour cooldown per ticker+signal to avoid spam."""
    if not INTRA.is_market_open():
        return state
    try:
        sigs = INTRA.scan_portfolio(top_n=25, max_alerts=5)
    except Exception as e:
        log.error(f"intraday scan failed: {e}")
        return state
    now = datetime.now()
    for s in sigs:
        key = f"intra:{s.ticker}:{s.kind}"
        last_fire = state.get(key, 0)
        if isinstance(last_fire, bool): last_fire = 0
        # 4-hour cooldown unless STOP (always fire)
        cooldown = 0 if s.kind == "STOP" else 4 * 3600
        if now.timestamp() - last_fire < cooldown:
            continue
        notify(s.headline, s.detail, f"{s.ticker} · {s.kind}")
        state[key] = now.timestamp()
    return state


def check_scheduled_briefs(state: dict) -> dict:
    """Fire morning brief at ~9:35 ET, closing at ~16:05 ET. Once per day."""
    now = datetime.now()
    today = now.strftime("%Y-%m-%d")
    t = now.time()

    # Morning brief 9:30-9:45
    if dtime_in_range(t, (9, 30), (9, 45)) and not state.get(f"brief:morning:{today}"):
        try:
            msg = INTRA.morning_brief()
            if msg:
                notify("☀️ Morning Brief", msg[:200] + "…" if len(msg) > 200 else msg,
                       "Daily summary")
                INTEL.telegram_send(msg)
                state[f"brief:morning:{today}"] = True
        except Exception as e:
            log.error(f"morning brief failed: {e}")

    # Closing brief 16:00-16:15
    if dtime_in_range(t, (16, 0), (16, 15)) and not state.get(f"brief:closing:{today}"):
        try:
            msg = INTRA.closing_brief()
            if msg:
                notify("🌙 Closing Brief", msg[:200] + "…" if len(msg) > 200 else msg,
                       "EOD summary")
                INTEL.telegram_send(msg)
                state[f"brief:closing:{today}"] = True
        except Exception as e:
            log.error(f"closing brief failed: {e}")

    # Pre-market brief 8:30-8:45 (assumes Eastern TZ on the Mac)
    if dtime_in_range(t, (8, 30), (8, 45)) and not state.get(f"brief:premarket:{today}"):
        try:
            msg = EDGE.morning_scorecard()
            if msg:
                notify("🌅 Pre-Market Brief", msg[:200] + "…" if len(msg) > 200 else msg,
                       "Overnight gaps + earnings today")
                INTEL.telegram_send(msg)
                state[f"brief:premarket:{today}"] = True
        except Exception as e:
            log.error(f"premarket brief failed: {e}")

    # Friday scorecard at 16:30 (after closing brief)
    if now.weekday() == 4 and dtime_in_range(t, (16, 30), (16, 45)) and not state.get(f"brief:friday:{today}"):
        try:
            msg = GUARDS.friday_scorecard()
            if msg:
                notify("📊 Friday Scorecard", "Week wrap — check the app", "Friday close")
                INTEL.telegram_send(msg)
                state[f"brief:friday:{today}"] = True
        except Exception as e:
            log.error(f"friday scorecard failed: {e}")
    return state


def dtime_in_range(t, lo: tuple, hi: tuple) -> bool:
    from datetime import time as dtt
    return dtt(*lo) <= t <= dtt(*hi)


def run_once():
    log.info("--- watcher tick ---")
    # Don't blow away the cache every tick — that hammers yfinance.
    # The 5-min TTL inside data.get_info already keeps things fresh enough.
    state = load_state()
    state = check_targets(state)
    state = check_alerts(state)
    state = check_big_moves(state, threshold_pct=5.0)
    state = check_smart_alerts(state)
    state = check_intraday(state)
    state = check_scheduled_briefs(state)
    save_state(state)
    session = INTRA.market_session()
    log.info(f"tick done [session={session}]; next in {WATCH_INTERVAL}s")


def run_forever():
    log.info(f"watcher starting; interval={WATCH_INTERVAL}s")
    while True:
        try:
            run_once()
        except Exception as e:
            log.exception(f"tick failed: {e}")
        time.sleep(WATCH_INTERVAL)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "once":
        run_once()
    else:
        run_forever()
