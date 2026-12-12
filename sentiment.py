"""
Social sentiment — Reddit public JSON (no API key required).

Subreddits monitored:
  - wallstreetbets, stocks, investing, StockMarket
  - CanadianInvestor, PersonalFinanceCanada (Canadian angle)
  - weedstocks (small-cap mining cross-over)
"""
from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request
from functools import lru_cache

import news as NEWS

SUBREDDITS = [
    "wallstreetbets", "stocks", "investing", "StockMarket",
    "CanadianInvestor", "PersonalFinanceCanada",
    "weedstocks", "pennystocks",
]


def _strip_suffix(ticker: str) -> str:
    return re.sub(r"\.(TO|V|NE|CN|VN)$", "", ticker, flags=re.IGNORECASE)


@lru_cache(maxsize=128)
def _fetch_reddit(query: str, subreddit: str = "", limit: int = 25, ttl_key: int = 0) -> tuple:
    """Fetch Reddit search results. ttl_key flips every hour for cache bust."""
    url = (
        f"https://www.reddit.com/r/{subreddit}/search.json"
        if subreddit else "https://www.reddit.com/search.json"
    )
    params = urllib.parse.urlencode({
        "q": query, "restrict_sr": "true" if subreddit else "false",
        "sort": "new", "limit": limit, "t": "week",
    })
    req = urllib.request.Request(
        f"{url}?{params}",
        headers={"User-Agent": "portfolio-tracker/1.0 (local)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            data = json.loads(r.read())
        posts = data.get("data", {}).get("children", [])
        out = []
        for p in posts:
            d = p.get("data", {})
            title = d.get("title", "")
            out.append({
                "title": title,
                "subreddit": d.get("subreddit", subreddit),
                "score": d.get("score", 0),
                "n_comments": d.get("num_comments", 0),
                "url": "https://reddit.com" + d.get("permalink", ""),
                "created": d.get("created_utc", 0),
                "sentiment": NEWS.tag_sentiment(title),
            })
        return tuple(out)
    except Exception:
        return tuple()


def search_ticker(ticker: str, max_per_sub: int = 5) -> list[dict]:
    """Search Reddit for ticker mentions across all monitored subreddits."""
    base = _strip_suffix(ticker)
    ttl_key = int(time.time() // 3600)
    out = []
    for sr in SUBREDDITS:
        # Search both with $ prefix (common) and without
        results = _fetch_reddit(f"${base} OR {base}", sr, max_per_sub, ttl_key)
        out.extend(list(results)[:max_per_sub])
        time.sleep(0.5)  # polite rate limit
    # Dedupe by URL
    seen = set()
    deduped = []
    for r in out:
        if r["url"] in seen: continue
        seen.add(r["url"])
        deduped.append(r)
    return sorted(deduped, key=lambda r: -r["created"])


def sentiment_summary(ticker: str) -> dict:
    """Aggregate sentiment + mention count for a ticker."""
    posts = search_ticker(ticker, max_per_sub=8)
    if not posts:
        return {"n_posts": 0, "n_bullish": 0, "n_bearish": 0, "net_score": 0,
                "buzz_score": 0, "total_engagement": 0, "posts": []}
    bull = sum(1 for p in posts if p["sentiment"] > 0)
    bear = sum(1 for p in posts if p["sentiment"] < 0)
    total_engagement = sum((p["score"] or 0) + (p["n_comments"] or 0) * 2 for p in posts)
    # Buzz = posts per day × upvote-weighted sentiment
    buzz = total_engagement / max(1, len(posts))
    return {
        "n_posts": len(posts),
        "n_bullish": bull, "n_bearish": bear,
        "net_score": bull - bear,
        "buzz_score": round(buzz, 0),
        "total_engagement": total_engagement,
        "posts": posts[:15],
    }


def trending_in_portfolio(top_n: int = 5) -> list[dict]:
    """Find your holdings with the most Reddit chatter this week."""
    import data as D
    p = D.load_portfolio()
    held = [t for t, h in p.items() if h.get("shares", 0) > 0]
    rows = []
    for t in held[:20]:    # cap to avoid abuse
        s = sentiment_summary(t)
        if s["n_posts"] > 0:
            rows.append({"ticker": t, **s})
    return sorted(rows, key=lambda r: -r["buzz_score"])[:top_n]
