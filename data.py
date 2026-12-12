"""
Data layer: yfinance wrapper, FX conversion, caching.
All prices/values normalized to CAD for display (your reporting currency).
"""
from __future__ import annotations

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Optional

import pandas as pd
import yfinance as yf

ROOT = Path(__file__).parent

# Portfolio-aware paths (route through active portfolio)
import portfolios as _PF
_PF.migrate_legacy_files()

def PORTFOLIO_FILE():    return _PF.file_path("portfolio.json")
def TRANSACTIONS_FILE(): return _PF.file_path("transactions.csv")
def WATCHLIST_FILE():    return _PF.file_path("watchlist.json")
def ALERTS_FILE():       return _PF.file_path("alerts.json")
def CASH_FILE():         return _PF.file_path("cash.json")

REPORTING_CCY = "CAD"
FX_TICKER     = "CAD=X"        # USD -> CAD


# ─── JSON helpers ─────────────────────────────────────────────────────────────
def _load_json(path: Path, default):
    if path.exists():
        with open(path) as f:
            return json.load(f)
    return default

def _save_json(path: Path, data):
    with open(path, "w") as f:
        json.dump(data, f, indent=2)

SAMPLE_CSV = ROOT / "sample_portfolio.csv"


def using_sample() -> bool:
    """True when no personal portfolio exists yet, so the bundled sample is shown."""
    return not PORTFOLIO_FILE().exists() and SAMPLE_CSV.exists()


def load_portfolio() -> dict:
    """Your holdings from private/…/portfolio.json, or the bundled sample_portfolio.csv
    (read-only) until you import or save your own."""
    if using_sample():
        return _sample_portfolio()
    return _load_json(PORTFOLIO_FILE(), {})


@lru_cache(maxsize=1)
def _sample_portfolio_cached(mtime: float) -> tuple:
    df = pd.read_csv(SAMPLE_CSV)
    out = {}
    for _, r in df.iterrows():
        out[str(r["ticker"]).strip().upper()] = {
            "shares": float(r["shares"]), "avg_cost": float(r["avg_cost"]),
            "currency": str(r.get("currency", "USD")).strip().upper(),
            "name": str(r.get("name", "")), "sector": str(r.get("sector", "")),
        }
    return tuple(out.items())


def _sample_portfolio() -> dict:
    import copy
    return copy.deepcopy(dict(_sample_portfolio_cached(SAMPLE_CSV.stat().st_mtime)))
def save_portfolio(p: dict):    _save_json(PORTFOLIO_FILE(), p)
def load_watchlist() -> list:   return _load_json(WATCHLIST_FILE(), [])
def save_watchlist(w: list):    _save_json(WATCHLIST_FILE(), w)
def load_alerts() -> list:      return _load_json(ALERTS_FILE(), [])
def save_alerts(a: list):       _save_json(ALERTS_FILE(), a)
def load_cash() -> dict:        return _load_json(CASH_FILE(), {"cash_cad": 0, "total_deposits_cad": 0,
                                                              "inception_date": "", "reported_total_value_cad": 0,
                                                              "reported_all_time_return_pct": 0, "notes": ""})
def save_cash(c: dict):         _save_json(CASH_FILE(), c)


# ─── Transactions ─────────────────────────────────────────────────────────────
TX_COLS = ["date", "ticker", "action", "shares", "price", "currency", "fees", "notes"]

def load_transactions() -> pd.DataFrame:
    if TRANSACTIONS_FILE().exists():
        df = pd.read_csv(TRANSACTIONS_FILE())
        for c in TX_COLS:
            if c not in df.columns:
                df[c] = None
        return df[TX_COLS]
    return pd.DataFrame(columns=TX_COLS)

def save_transactions(df: pd.DataFrame):
    df.to_csv(TRANSACTIONS_FILE(), index=False)

def add_transaction(date, ticker, action, shares, price, currency="CAD", fees=0, notes=""):
    df = load_transactions()
    row = {
        "date": str(date), "ticker": ticker.upper(), "action": action.upper(),
        "shares": float(shares), "price": float(price), "currency": currency,
        "fees": float(fees or 0), "notes": notes or "",
    }
    df = pd.concat([df, pd.DataFrame([row])], ignore_index=True)
    save_transactions(df)
    return df


# ─── Price + FX caching (in-memory + disk-persistent) ────────────────────────
def PRICE_CACHE_FILE(): return _PF.file_path("price_cache.json")
_PRICE_CACHE: dict[str, tuple[float, dict]] = {}
_CACHE_TTL = 300  # 5 minutes in-memory
_DISK_LOCK = threading.Lock()
_STALE_OK = 6 * 3600            # serve stale data up to 6h old while refreshing
_BG_POOL = ThreadPoolExecutor(max_workers=6)
_BG_PENDING: set = set()
_BG_LOCK = threading.Lock()
SEEN_TICKERS: set = set()       # every ticker any page asked about (the warmer refreshes these)


def _bg_refresh(key, fn, *args, **kw):
    """Run fn in the background once per key (deduped)."""
    with _BG_LOCK:
        if key in _BG_PENDING:
            return
        _BG_PENDING.add(key)

    def run():
        try:
            fn(*args, **kw)
        except Exception:
            pass
        finally:
            with _BG_LOCK:
                _BG_PENDING.discard(key)
    _BG_POOL.submit(run)
_POOL_WORKERS = 6
_RL_UNTIL = [0.0]               # Yahoo rate-limit backoff: skip network until this time
_RL_BACKOFF = 300
_FAIL_TTL = 600                 # remember failed/empty lookups this long


def rate_limited() -> bool:
    return time.time() < _RL_UNTIL[0]


def _note_error(e: Exception):
    if "RateLimit" in type(e).__name__ or "Too Many Requests" in str(e):
        _RL_UNTIL[0] = time.time() + _RL_BACKOFF


def _load_disk_cache() -> dict:
    if PRICE_CACHE_FILE().exists():
        try:
            return json.load(open(PRICE_CACHE_FILE()))
        except Exception:
            return {}
    return {}


def _save_disk_cache(cache: dict):
    try:
        json.dump(cache, open(PRICE_CACHE_FILE(), "w"))
    except Exception:
        pass


def _cached(ticker: str):
    hit = _PRICE_CACHE.get(ticker)
    if hit and time.time() - hit[0] < _CACHE_TTL:
        return hit[1]
    return None


def clear_cache():
    """Clear in-memory cache only — disk cache survives so we don't lose all data
    when Yahoo rate-limits us."""
    _PRICE_CACHE.clear()
    _SNAP_MEMO.clear() if "_SNAP_MEMO" in globals() else None


def clear_disk_cache():
    """Nuclear option — forces full re-fetch next call."""
    _PRICE_CACHE.clear()
    if PRICE_CACHE_FILE().exists():
        PRICE_CACHE_FILE().unlink()


def _is_valid_info(info: dict) -> bool:
    """Returns True if info has a usable price."""
    if not info: return False
    return bool(info.get("currentPrice") or info.get("regularMarketPrice")
                or info.get("previousClose"))


def get_info(ticker: str, force: bool = False) -> dict:
    """Get ticker info with 3-layer fallback:
       1. In-memory cache (5 min TTL)
       2. Live yfinance call
       3. Disk-persistent cache (survives rate limits, indefinite)
    """
    # Layer 1: in-memory cache
    SEEN_TICKERS.add(ticker)
    cached = None if force else _cached(ticker)
    if cached is not None and _is_valid_info(cached):
        return cached
    if not force:
        hit = _PRICE_CACHE.get(ticker)
        if hit and _is_valid_info(hit[1]) and time.time() - hit[0] < _STALE_OK:
            _bg_refresh(("info", ticker), get_info, ticker, force=True)
            return hit[1]

    # Layer 2: live yfinance (skipped while Yahoo is rate-limiting us)
    info = {}
    if not rate_limited():
        try:
            info = yf.Ticker(ticker).info or {}
        except Exception as e:
            _note_error(e)
            info = {}

    if _is_valid_info(info):
        _PRICE_CACHE[ticker] = (time.time(), info)
        # Persist to disk for future rate-limit fallback
        try:
          with _DISK_LOCK:
            disk = _load_disk_cache()
            # Store only essential fields to keep file small
            disk[ticker] = {
                "ts": time.time(),
                "currentPrice": info.get("currentPrice"),
                "regularMarketPrice": info.get("regularMarketPrice"),
                "regularMarketPreviousClose": info.get("regularMarketPreviousClose"),
                "previousClose": info.get("previousClose"),
                "dividendYield": info.get("dividendYield"),
                "fiftyTwoWeekHigh": info.get("fiftyTwoWeekHigh"),
                "fiftyTwoWeekLow": info.get("fiftyTwoWeekLow"),
                "trailingPE": info.get("trailingPE"),
                "forwardPE": info.get("forwardPE"),
                "marketCap": info.get("marketCap"),
                "beta": info.get("beta"),
                "currency": info.get("currency"),
                "shortName": info.get("shortName"),
                "longName": info.get("longName"),
                "sector": info.get("sector"),
                "shortPercentOfFloat": info.get("shortPercentOfFloat"),
                "shortRatio": info.get("shortRatio"),
            }
            _save_disk_cache(disk)
        except Exception:
            pass
        return info

    # Layer 3: disk fallback (rate-limited — return last good)
    disk = _load_disk_cache()
    if ticker in disk:
        cached_info = disk[ticker]
        # Keep stale data fresh in memory so we don't keep hitting disk
        _PRICE_CACHE[ticker] = (time.time(), cached_info)
        return cached_info

    # Nothing — empty dict
    return info or {}


def is_ticker_valid(ticker: str) -> bool:
    """True if yfinance returns a usable price for this ticker."""
    info = get_info(ticker)
    if not info:
        return False
    return bool(info.get("currentPrice") or info.get("regularMarketPrice")
                or info.get("previousClose"))


_SUFFIX_FALLBACKS = ["", ".TO", ".V", ".NE", ".CN", ".VN"]
_RESOLVED_CACHE: dict[str, str] = {}

def resolve_ticker(ticker: str) -> str | None:
    """
    Try a ticker as-is, then with common Canadian exchange suffixes.
    Returns the first variant that yfinance can price, or None.
    """
    if ticker in _RESOLVED_CACHE:
        return _RESOLVED_CACHE[ticker]
    # If it already has a suffix, try as-is first; then strip and try alternates
    base = ticker
    for suf in (".TO", ".V", ".NE", ".CN", ".VN"):
        if base.upper().endswith(suf):
            base = base[: -len(suf)]
            break
    candidates = [ticker] + [base + s for s in _SUFFIX_FALLBACKS if (base + s) != ticker]
    seen = set()
    for cand in candidates:
        if cand in seen: continue
        seen.add(cand)
        if is_ticker_valid(cand):
            _RESOLVED_CACHE[ticker] = cand
            return cand
    _RESOLVED_CACHE[ticker] = None
    return None

def get_price(ticker: str) -> Optional[float]:
    info = get_info(ticker)
    return (info.get("currentPrice") or info.get("regularMarketPrice")
            or info.get("previousClose") or info.get("ask") or info.get("bid"))

def get_prev_close(ticker: str) -> Optional[float]:
    info = get_info(ticker)
    return info.get("regularMarketPreviousClose") or info.get("previousClose")

def get_ccy(ticker: str) -> str:
    info = get_info(ticker)
    return info.get("currency", "USD")


@lru_cache(maxsize=1)
def _fx_cached_ts():
    return [0.0, 1.37]   # [timestamp, rate]

def usd_to_cad() -> float:
    """Live USD→CAD rate, cached for 5 min."""
    ts_rate = _fx_cached_ts()
    if time.time() - ts_rate[0] < 300:
        return ts_rate[1]
    try:
        h = yf.Ticker(FX_TICKER).history(period="1d")
        rate = float(h["Close"].iloc[-1]) if len(h) else 1.37
    except Exception:
        rate = 1.37
    ts_rate[0] = time.time()
    ts_rate[1] = rate
    return rate

def to_cad(amount: float, ccy: str) -> float:
    if amount is None: return 0.0
    if ccy == "CAD": return float(amount)
    if ccy == "USD": return float(amount) * usd_to_cad()
    return float(amount)


def normalize_yield(raw) -> float:
    """Normalize yfinance dividendYield to PERCENT format.

    Recent yfinance always returns percent (3.75 = 3.75%), but older versions
    returned decimal (0.0375 = 3.75%). The cleanest fix is to trust the raw
    value as percent — and cap absurd values (>50%) as suspicious.
    """
    if raw is None or raw == 0:
        return 0.0
    try:
        v = float(raw)
    except (ValueError, TypeError):
        return 0.0
    # Cap absurd values (real div yields rarely exceed ~25%; >50% = data error)
    if v > 50:
        return 0.0
    return v


# ─── History ──────────────────────────────────────────────────────────────────
_HIST_CACHE: dict = {}          # (ticker, period, interval) -> (ts, DataFrame)
_HIST_TTL = 900                 # 15 min; the background warmer refreshes before expiry
_PERIOD_DAYS = {"5d": 7, "1mo": 31, "3mo": 92, "6mo": 183, "1y": 366, "2y": 731}


# Canadian Depositary Receipts (Cboe Canada) have almost no history on Yahoo.
# They track the US share (currency-hedged), so for charts/signals we use the US
# history scaled to the CDR's price. Returns, RSI, trends, drawdowns are unchanged.
CDR_PROXY = {
    "NVDA.NE": "NVDA", "AMZN.NE": "AMZN", "GOOG.NE": "GOOG", "GOOGL.NE": "GOOGL",
    "MSFT.NE": "MSFT", "AMD.NE": "AMD", "AVGO.NE": "AVGO", "MU.NE": "MU",
    "PLTR.NE": "PLTR", "LRCX.NE": "LRCX", "ANET.NE": "ANET", "NOWS.NE": "NOW",
    "RDDT.NE": "RDDT", "SNDK.NE": "SNDK", "VRT.NE": "VRT", "AAPL.NE": "AAPL",
    "META.NE": "META", "TSLA.NE": "TSLA", "NFLX.NE": "NFLX", "COST.NE": "COST",
    "JPM.NE": "JPM", "UNH.NE": "UNH", "CRM.NE": "CRM", "ADBE.NE": "ADBE",
    "BRK.NE": "BRK-B", "UBER.NE": "UBER", "SHOP.NE": "SHOP", "IBM.NE": "IBM",
    "INTC.NE": "INTC", "CSCO.NE": "CSCO", "ORCL.NE": "ORCL", "QCOM.NE": "QCOM",
    "TSM.NE": "TSM", "ASML.NE": "ASML", "SOFI.NE": "SOFI", "COIN.NE": "COIN",
}


def proxy_of(ticker: str):
    return CDR_PROXY.get(ticker)


def history(ticker: str, period: str = "1y", interval: str = "1d",
            force: bool = False) -> pd.DataFrame:
    h = _history_raw(ticker, period, interval, force)
    proxy = CDR_PROXY.get(ticker)
    if proxy and len(h) < 60:
        ph = _history_raw(proxy, period, interval, force)
        if not ph.empty:
            info = get_info(ticker)
            px = (h["Close"].iloc[-1] if not h.empty else
                  (info.get("currentPrice") or info.get("regularMarketPrice") or info.get("previousClose")))
            if px:
                ratio = float(px) / float(ph["Close"].iloc[-1])
                ph = ph.copy()
                for c in ("Open", "High", "Low", "Close"):
                    if c in ph:
                        ph[c] = ph[c] * ratio
                ph.attrs["proxy"] = proxy
                return ph
    return h


def _history_raw(ticker: str, period: str = "1y", interval: str = "1d",
                 force: bool = False) -> pd.DataFrame:
    """Daily history, memory-cached. Short periods are sliced from a cached 2y series."""
    key = (ticker, period, interval)
    now = time.time()
    if interval == "1d":
        SEEN_TICKERS.add(ticker)
    if not force:
        hit = _HIST_CACHE.get(key)
        if hit and now - hit[0] < _HIST_TTL:
            return hit[1].copy()
        if interval == "1d" and period in _PERIOD_DAYS and period != "2y":
            big = _HIST_CACHE.get((ticker, "2y", "1d"))
            if big and not big[1].empty and now - big[0] < _STALE_OK:
                if now - big[0] >= _HIST_TTL:
                    _bg_refresh(("hist", ticker, "2y"), _history_raw, ticker, "2y", force=True)
                cut = big[1].index[-1] - pd.Timedelta(days=_PERIOD_DAYS[period])
                return big[1][big[1].index > cut].copy()
        if hit and now - hit[0] < _STALE_OK:
            _bg_refresh(("hist",) + key, _history_raw, ticker, period, interval, force=True)
            return hit[1].copy()
        if interval == "1d" and period in _PERIOD_DAYS and period != "2y":
            # Fetch the 2y series once; every shorter period is sliced from it.
            big = _history_raw(ticker, "2y", "1d", force=True)
            if not big.empty:
                cut = big.index[-1] - pd.Timedelta(days=_PERIOD_DAYS[period])
                return big[big.index > cut].copy()
    hit = _HIST_CACHE.get(key)
    if hit is not None and hit[1].empty and now - hit[0] < _FAIL_TTL and not force:
        return pd.DataFrame()               # known-empty: don't hammer Yahoo
    if rate_limited():
        return hit[1].copy() if hit else pd.DataFrame()
    try:
        h = yf.Ticker(ticker).history(period=period, interval=interval, auto_adjust=True)
        if h.empty:
            if not (hit and not hit[1].empty):
                _HIST_CACHE[key] = (now, pd.DataFrame())
            return hit[1].copy() if hit else pd.DataFrame()
        h.index = pd.to_datetime(h.index).tz_localize(None)
        _HIST_CACHE[key] = (now, h)
        return h.copy()
    except Exception as e:
        _note_error(e)
        return hit[1].copy() if hit else pd.DataFrame()   # stale beats nothing


def HIST_DISK_FILE(): return _PF.file_path("history_cache.pkl")


def save_history_cache():
    """Persist 2y daily histories so restarts / Yahoo outages still load instantly."""
    try:
        import pickle
        keep = {k: v for k, v in list(_HIST_CACHE.items())
                if k[1] == "2y" and k[2] == "1d" and not v[1].empty}
        tmp = HIST_DISK_FILE().with_suffix(".tmp")
        with open(tmp, "wb") as f:
            pickle.dump(keep, f, protocol=pickle.HIGHEST_PROTOCOL)
        tmp.replace(HIST_DISK_FILE())
    except Exception:
        pass


def load_history_cache():
    """Load persisted histories as *stale* entries (served instantly, refreshed in background)."""
    try:
        import pickle
        if HIST_DISK_FILE().exists():
            with open(HIST_DISK_FILE(), "rb") as f:
                data = pickle.load(f)
            for k, (ts, df) in data.items():
                if k not in _HIST_CACHE:
                    _HIST_CACHE[k] = (min(ts, time.time() - _HIST_TTL), df)
                    SEEN_TICKERS.add(k[0])
    except Exception:
        pass


def prefetch_info(tickers, force: bool = False):
    """Fetch quote info for many tickers in parallel (fills the caches)."""
    tickers = [t for t in dict.fromkeys(tickers) if t]
    if not tickers:
        return
    with ThreadPoolExecutor(max_workers=_POOL_WORKERS) as ex:
        list(ex.map(lambda t: get_info(t, force=force), tickers))


def prefetch_history(tickers, period: str = "2y", force: bool = False):
    """Fetch daily history for many tickers in parallel (fills the cache)."""
    tickers = [t for t in dict.fromkeys(tickers) if t]
    if not tickers:
        return
    tickers = list(dict.fromkeys(tickers + [CDR_PROXY[t] for t in tickers if t in CDR_PROXY]))
    with ThreadPoolExecutor(max_workers=_POOL_WORKERS) as ex:
        list(ex.map(lambda t: _history_raw(t, period=period, force=force), tickers))


def held_tickers() -> list:
    return [t for t, h in load_portfolio().items()
            if float(h.get("shares", 0) or 0) and h.get("manual_value_cad") is None]


# ─── Portfolio analytics ──────────────────────────────────────────────────────
_SNAP_MEMO: dict = {}
_SNAP_TTL = 60


def portfolio_snapshot(fresh: bool = False) -> pd.DataFrame:
    """Memoized for 60s (keyed on the holdings file) — dozens of modules call this."""
    import os
    try:
        key = (_PF.get_active(), os.path.getmtime(PORTFOLIO_FILE()))
    except Exception:
        key = (_PF.get_active(), 0)
    hit = _SNAP_MEMO.get(key)
    if hit and not fresh and time.time() - hit[0] < _SNAP_TTL:
        return hit[1].copy()
    df = _portfolio_snapshot_uncached()
    _SNAP_MEMO.clear()
    _SNAP_MEMO[key] = (time.time(), df)
    return df.copy()


def _portfolio_snapshot_uncached() -> pd.DataFrame:
    """Rich snapshot of every holding with live prices, all in CAD.

    Honors per-holding overrides:
      - manual_price        — use this price (in holding's currency) instead of yfinance
      - manual_value_cad    — hard-set CAD market value, bypasses price calculation entirely
    """
    p = load_portfolio()
    fx = usd_to_cad()
    prefetch_info([t for t, h in p.items() if float(h.get("shares", 0) or 0)])
    rows = []
    for ticker, h in p.items():
        shares    = float(h.get("shares", 0))
        if shares == 0:
            continue
        avg_cost  = float(h.get("avg_cost", 0))
        ccy       = h.get("currency", "CAD")
        info      = get_info(ticker)
        price_raw = (info.get("currentPrice") or info.get("regularMarketPrice")
                     or info.get("previousClose") or 0)
        prev      = info.get("regularMarketPreviousClose") or info.get("previousClose") or price_raw
        native_ccy = info.get("currency", ccy)

        # Manual price override (in holding's currency)
        manual_price = h.get("manual_price")
        if manual_price not in (None, 0, "", "0"):
            try:
                price = float(manual_price)
                prev_price = price
                override_used = True
            except (ValueError, TypeError):
                override_used = False
        else:
            override_used = False

        if not override_used:
            # Convert yfinance price to user's stored currency (matches avg_cost basis)
            if native_ccy == "USD" and ccy == "CAD":
                price = price_raw * fx
                prev_price = prev * fx
            elif native_ccy == "CAD" and ccy == "USD":
                price = price_raw / fx
                prev_price = prev / fx
            else:
                price = price_raw
                prev_price = prev

        # Hard value override (CAD)
        manual_value_cad = h.get("manual_value_cad")
        if manual_value_cad not in (None, 0, "", "0"):
            try:
                forced_value_cad = float(manual_value_cad)
                # Back-compute implied price from forced value
                if shares:
                    if ccy == "USD":
                        price = (forced_value_cad / fx) / shares
                    else:
                        price = forced_value_cad / shares
                    prev_price = price
            except (ValueError, TypeError):
                pass

        value_native  = price * shares
        cost_native   = avg_cost * shares
        gain_native   = value_native - cost_native
        pct           = (gain_native / cost_native * 100) if cost_native else 0
        day_chg_native = (price - prev_price) * shares

        # Normalize to CAD for totals
        value_cad     = to_cad(value_native, ccy)
        cost_cad      = to_cad(cost_native, ccy)
        gain_cad      = value_cad - cost_cad
        day_chg_cad   = to_cad(day_chg_native, ccy)

        rows.append({
            "Ticker": ticker,
            "Name": h.get("name") or info.get("shortName") or ticker,
            "Sector": h.get("sector") or info.get("sector") or "—",
            "Currency": ccy,
            "Shares": shares,
            "Avg Cost": avg_cost,
            "Price": price,
            "Prev Close": prev_price,
            "Day Δ $": day_chg_native,
            "Day Δ %": ((price / prev_price - 1) * 100) if prev_price else 0,
            "Value": value_native,
            "Cost Basis": cost_native,
            "Gain $": gain_native,
            "Gain %": pct,
            "Value CAD": value_cad,
            "Cost CAD": cost_cad,
            "Gain CAD": gain_cad,
            "Day Δ CAD": day_chg_cad,
            "Div Yield %": float(h["manual_div_yield"]) if h.get("manual_div_yield") not in (None, "", "0") else (
                0.0 if h.get("manual_value_cad") not in (None, 0, "", "0")
                else normalize_yield(info.get("dividendYield"))
            ),
            "Beta": info.get("beta") or 0,
            "P/E": info.get("trailingPE") or 0,
            "Mkt Cap $B": (info.get("marketCap") or 0) / 1e9,
            "52W High": info.get("fiftyTwoWeekHigh") or 0,
            "52W Low": info.get("fiftyTwoWeekLow") or 0,
            "Short %": (info.get("shortPercentOfFloat") or 0) * 100,
            "Short Ratio": info.get("shortRatio") or 0,
        })

    df = pd.DataFrame(rows)
    if not df.empty:
        df["Weight %"] = df["Value CAD"] / df["Value CAD"].sum() * 100
    return df


def portfolio_history(period: str = "1y") -> pd.DataFrame:
    """Aggregate portfolio value over time in CAD using current holdings."""
    p = load_portfolio()
    fx = usd_to_cad()
    held = [t for t, h in p.items() if float(h.get("shares", 0) or 0)]
    prefetch_info(held)
    prefetch_history(held, period=period if period in ("2y", "5y", "max") else "2y")
    series = {}
    for ticker, h in p.items():
        shares = float(h.get("shares", 0))
        if shares == 0: continue
        hist = history(ticker, period=period)
        if hist.empty: continue
        close = hist["Close"]
        ccy = h.get("currency", "CAD")
        native_ccy = get_ccy(ticker)
        if native_ccy == "USD" and ccy == "CAD":
            close = close * fx
        elif native_ccy == "CAD" and ccy == "USD":
            close = close / fx
        # Convert position value to CAD
        value = close * shares
        if ccy == "USD":
            value = value * fx
        series[ticker] = value

    if not series: return pd.DataFrame()
    df = pd.DataFrame(series).ffill()
    df["Portfolio"] = df.sum(axis=1)
    return df
