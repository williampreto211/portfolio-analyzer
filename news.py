"""
News aggregator. Pulls yfinance news per ticker, tags headlines with a
simple bullish/bearish keyword sentiment, sorts by recency.
"""
from __future__ import annotations

import time
from datetime import datetime
from functools import lru_cache

import yfinance as yf

import data as D


BULL_WORDS = {
    "beats", "beat", "surges", "soars", "rallies", "jumps", "upgrade", "upgraded",
    "raises guidance", "record high", "raised target", "raised price", "outperform",
    "strong", "growth", "breakthrough", "expands", "expansion", "wins", "approval",
    "buy rating", "overweight", "bullish",
}
BEAR_WORDS = {
    "misses", "miss", "plunges", "sinks", "falls", "drops", "downgrade", "downgraded",
    "cuts guidance", "lowered target", "underperform", "weak", "loss", "lawsuit",
    "investigation", "probe", "fraud", "sell rating", "bearish", "warning",
    "delays", "recall", "layoffs",
}


def tag_sentiment(title: str) -> int:
    """+1 bullish, -1 bearish, 0 neutral."""
    t = (title or "").lower()
    bull = sum(1 for w in BULL_WORDS if w in t)
    bear = sum(1 for w in BEAR_WORDS if w in t)
    if bull > bear: return 1
    if bear > bull: return -1
    return 0


@lru_cache(maxsize=128)
def _news_for(ticker: str, ttl_key: int) -> tuple:
    """Cached per-ticker news (re-cached every 10 min via ttl_key change)."""
    try:
        items = yf.Ticker(ticker).news or []
    except Exception:
        items = []
    out = []
    for it in items[:10]:
        # yfinance schema shifted in 2024 — try new "content" shape first
        content = it.get("content") if isinstance(it, dict) else None
        if content:
            title  = content.get("title", "")
            link   = (content.get("canonicalUrl") or {}).get("url", "") \
                     or (content.get("clickThroughUrl") or {}).get("url", "")
            pub    = (content.get("provider") or {}).get("displayName", "")
            ts     = content.get("pubDate") or content.get("displayTime")
            summary = content.get("summary", "")
        else:
            title  = it.get("title", "")
            link   = it.get("link", "")
            pub    = it.get("publisher", "")
            ts     = it.get("providerPublishTime", 0)
            summary = it.get("summary", "")

        if isinstance(ts, (int, float)):
            when = datetime.fromtimestamp(ts) if ts else None
        else:
            try:
                when = datetime.fromisoformat(str(ts).replace("Z", "+00:00")) if ts else None
            except Exception:
                when = None
        out.append({
            "ticker": ticker, "title": title, "link": link,
            "publisher": pub, "when": when, "summary": summary,
            "sentiment": tag_sentiment(title),
        })
    return tuple(out)


def news_for_ticker(ticker: str) -> list[dict]:
    # Bucket cache key by 10-min window
    key = int(time.time() // 600)
    return list(_news_for(ticker, key))


def all_news(limit_per_ticker: int = 5) -> list[dict]:
    """Aggregate news across portfolio + watchlist, sorted by recency."""
    p = D.load_portfolio()
    wl = D.load_watchlist()
    tickers = list(p.keys()) + [w for w in wl if w not in p]
    all_items = []
    for t in tickers:
        if t in p and p[t].get("shares", 0) == 0:
            continue
        all_items.extend(news_for_ticker(t)[:limit_per_ticker])

    def sortkey(it):
        return it["when"].timestamp() if it["when"] else 0
    return sorted(all_items, key=sortkey, reverse=True)
