"""
Background cache warmer.

Runs in a daemon thread inside the Streamlit server. Every few minutes it
refreshes quotes and price history for every holding (in parallel), plus the
market-danger inputs, so page loads hit warm caches instead of waiting on Yahoo.
"""
from __future__ import annotations

import copy
import os
import threading
import time

import data as D
import portfolios as PF

INTERVAL = 240          # seconds — shorter than the 5-min quote cache
_started = False
_last_seen = 0.0
_lock = threading.Lock()
last_run: dict = {"ts": 0.0, "secs": 0.0, "error": ""}


# ─── Stale-while-revalidate cache ───────────────────────────────────────────
# Returns the last result instantly; if it's older than `ttl`, recomputes in a
# background thread. Keys include the active portfolio + holdings/cash file
# mtimes, so editing holdings invalidates everything automatically.
_SWR: dict = {}
_JOBS: dict = {}            # name -> (ttl, fn, args) — re-run by the warmer loop
_inflight: set = set()
_events: dict = {}          # key -> Event set when an in-flight compute finishes
_swr_lock = threading.Lock()


def _ctx() -> tuple:
    def mt(n):
        try:
            return os.path.getmtime(PF.file_path(n))
        except Exception:
            return 0
    return (PF.get_active(), mt("portfolio.json"), mt("cash.json"))


def _copy(v):
    try:
        return v.copy() if hasattr(v, "copy") and hasattr(v, "columns") else copy.deepcopy(v)
    except Exception:
        return v


def _compute(key, fn, args):
    try:
        val = fn(*args)
        empty = val is None or (hasattr(val, "empty") and hasattr(val, "columns") and val.empty)
        if not empty or key not in _SWR:   # never replace good data with a failed result
            if val is not None:
                # empty results are stored as already-stale so they're retried next visit
                _SWR[key] = (0.0 if empty else time.time(), val)
    finally:
        with _swr_lock:
            _inflight.discard(key)
            ev = _events.pop(key, None)
        if ev:
            ev.set()


def swr(name: str, ttl: float, fn, *args):
    key = (name, _ctx(), args)
    _JOBS[(name, args)] = (ttl, fn, args)
    hit = _SWR.get(key)
    if hit is not None:
        if time.time() - hit[0] > ttl:
            with _swr_lock:
                go = key not in _inflight
                _inflight.add(key)
            if go:
                threading.Thread(target=_compute, args=(key, fn, args), daemon=True).start()
        return _copy(hit[1])
    with _swr_lock:
        busy = key in _inflight
        if busy:
            ev = _events.setdefault(key, threading.Event())
        else:
            _inflight.add(key)
    if busy:                      # someone (usually the warmer) is already computing it
        ev.wait(timeout=120)
        hit = _SWR.get(key)
        if hit is not None:
            return _copy(hit[1])
        with _swr_lock:
            _inflight.add(key)
    _compute(key, fn, args)
    hit = _SWR.get(key)
    return _copy(hit[1]) if hit else None


def invalidate():
    """Drop every SWR result (used by 'Refresh prices')."""
    _SWR.clear()


def _run_jobs():
    for (name, args), (ttl, fn, _) in list(_JOBS.items()):
        key = (name, _ctx(), args)
        hit = _SWR.get(key)
        if hit is None or time.time() - hit[0] > ttl * 0.8:
            with _swr_lock:
                if key in _inflight:
                    continue
                _inflight.add(key)
            try:
                _compute(key, fn, args)
            except Exception:
                pass


def warm(force: bool = True):
    global _last_seen
    t0 = time.time()
    try:
        if D.rate_limited():
            last_run.update(ts=time.time(), secs=0.0, error="Yahoo rate-limited — serving cached data")
            return
        tickers = D.held_tickers()
        D.usd_to_cad()
        D.prefetch_info(tickers, force=force)
        D.prefetch_history(tickers, period="2y", force=force)
        # Everything else pages have asked about (watchlist, idea universe…):
        # refresh less often to stay friendly with Yahoo's rate limits.
        if time.time() - _last_seen > 1800 and not D.rate_limited():
            held = set(tickers)
            others = [t for t in list(D.SEEN_TICKERS) if t not in held]
            D.prefetch_info(others, force=True)
            D.prefetch_history(others, period="2y", force=True)
            _last_seen = time.time()
        D.portfolio_snapshot(fresh=True)
        try:
            import crisis_radar as CR
            CR.load_prices()          # own 1h TTL — cheap when fresh
        except Exception:
            pass
        D.save_history_cache()
        last_run.update(ts=time.time(), secs=time.time() - t0, error="")
    except Exception as e:            # never let the thread die
        last_run.update(ts=time.time(), secs=time.time() - t0, error=str(e))


def _loop():
    while True:
        warm(force=True)
        for fn in list(_PRIMERS):
            try:
                fn()
            except Exception:
                pass
        _run_jobs()                   # pre-compute page results so visits are instant
        time.sleep(INTERVAL)


_PRIMERS: list = []


def prime(fn):
    """Register a callable the warmer runs each cycle (e.g. to pre-build page data)."""
    _PRIMERS.append(fn)
    return fn


def start():
    """Idempotent: starts the warmer thread once per process."""
    global _started
    with _lock:
        if _started:
            return
        _started = True
    D.load_history_cache()            # instant first paint from the last session
    threading.Thread(target=_loop, name="cache-warmer", daemon=True).start()
