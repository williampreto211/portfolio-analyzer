"""
2007 Crisis Radar — a "Danger Index" built from the warning signs that
preceded the 2007-09 Global Financial Crisis.

Each factor is scored 0 (calm) … 100 (2007-style stress) as a daily time
series, so the same code produces today's reading AND a full backtest.

Factor                     Why it mattered in 2007
───────────────────────────────────────────────────────────────────────────────
Yield curve   (^TNX−^IRX)  Inverted 2006-07; the crash came after it re-steepened
Credit stress (HYG/LQD)    Junk bonds cracked vs investment grade from mid-2007
Financials    (XLF/SPY)    Banks lagged the market for a year before the top
Housing       (ITB)        Homebuilders peaked in 2005 and were −60% by late 2007
Volatility    (^VIX)       VIX doubled from ~10 to 20+ during 2007
Trend         (^GSPC)      S&P lost its 200-day SMA / death-crossed in Dec 2007
Breadth       (RSP/SPY)    Equal-weight lagged cap-weight — a narrowing market

The index is a STRESS score, not a calibrated probability. `hit_rates()`
measures how often a bear market actually followed each score band in
history so you can see how much weight it deserves.
"""
from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np
import pandas as pd
import yfinance as yf

START = "2004-01-01"
SYMBOLS = ["^GSPC", "SPY", "RSP", "XLF", "ITB", "HYG", "LQD", "^VIX", "^TNX", "^IRX"]

FACTORS = {
    #  key          label                       weight
    "curve":      ("Yield curve (10y − 3m)",     0.20),
    "credit":     ("Credit stress (HYG/LQD)",    0.18),
    "financials": ("Banks vs market (XLF/SPY)",  0.17),
    "vix":        ("Volatility (VIX)",           0.13),
    "housing":    ("Housing (ITB homebuilders)", 0.12),
    "trend":      ("S&P 500 trend",              0.12),
    "breadth":    ("Breadth (RSP/SPY)",          0.08),
}

# Reference dates for the 2007 comparison
REF_DATES = {
    "Jul 2007 (credit cracks)": "2007-07-16",
    "Oct 2007 (market top)":    "2007-10-09",
    "Sep 2008 (Lehman)":        "2008-09-15",
}

BANDS = [
    (0, 25, "Low", "🟢"),
    (25, 45, "Moderate", "🔵"),
    (45, 65, "Elevated", "🟡"),
    (65, 80, "High", "🟠"),
    (80, 101, "Severe", "🔴"),
]

_CACHE: dict = {}
_TTL = 3600


# ─── Data ─────────────────────────────────────────────────────────────────────
def load_prices(force: bool = False) -> pd.DataFrame:
    hit = _CACHE.get("px")
    if hit and not force and time.time() - hit[0] < _TTL:
        return hit[1]
    cols = {}

    def _one(s):
        try:
            h = yf.Ticker(s).history(start=START, auto_adjust=True)
            if not h.empty:
                idx = pd.to_datetime(h.index).tz_localize(None).normalize()
                return s, pd.Series(h["Close"].values, index=idx)
        except Exception:
            pass
        return s, None

    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=8) as ex:
        for s, ser in ex.map(_one, SYMBOLS):
            if ser is not None:
                cols[s] = ser
    if len(cols) < max(3, len(SYMBOLS) // 2):
        # Yahoo failed / rate-limited: keep the last good data instead of caching garbage.
        if hit:
            return hit[1]
        disk = _load_px_disk()
        if disk is not None:
            _CACHE["px"] = (time.time() - _TTL + 300, disk)   # retry in ~5 min
            return disk
    px = pd.DataFrame(cols).sort_index()
    px = px[~px.index.duplicated(keep="last")]
    if "^GSPC" in px:
        px = px[px["^GSPC"].notna()]
    px = px.ffill(limit=5)
    _CACHE["px"] = (time.time(), px)
    _save_px_disk(px)
    return px


def _px_file():
    import portfolios as _PF
    return _PF.file_path("danger_prices.pkl")


def _save_px_disk(px):
    try:
        px.to_pickle(_px_file())
    except Exception:
        pass


def _load_px_disk():
    try:
        f = _px_file()
        return pd.read_pickle(f) if f.exists() else None
    except Exception:
        return None


def _c(x):
    """Clip a series to 0..1."""
    return x.clip(lower=0, upper=1)


# ─── Factor scores (each returns a 0–100 Series) ──────────────────────────────
def f_curve(px):
    if "^TNX" not in px or "^IRX" not in px:
        return None
    spread = px["^TNX"] - px["^IRX"]                # percentage points
    was_inverted = spread.rolling(504, min_periods=60).min() < 0
    inverted = 70 + _c(-spread / 1.0) * 30
    # After an inversion, the curve re-steepening is historically the
    # dangerous phase (2007, 2001). Fades as the inversion ages out.
    last_inv = spread.where(spread < 0).notna()
    days_since = (~last_inv).groupby(last_inv.cumsum()).cumcount()
    resteep = 90 - _c(days_since / 504) * 40
    flat = _c((1.0 - spread) / 1.0) * 50
    out = np.where(spread < 0, inverted, np.where(was_inverted, resteep, flat))
    return pd.Series(out, index=px.index).where(spread.notna())


def f_credit(px):
    if "HYG" not in px or "LQD" not in px:
        return None
    r = px["HYG"] / px["LQD"]
    chg3 = r / r.shift(63) - 1
    gap = r / r.rolling(200).mean() - 1
    return (_c(-chg3 / 0.06) * 60 + _c(-gap / 0.03) * 40).where(r.shift(63).notna())


def f_financials(px):
    r = px["XLF"] / px["SPY"]
    chg6 = r / r.shift(126) - 1
    gap = r / r.rolling(200).mean() - 1
    return (_c(-chg6 / 0.15) * 60 + _c(-gap / 0.05) * 40).where(r.shift(126).notna())


def f_housing(px):
    h = px["ITB"]
    dd = h / h.rolling(252, min_periods=60).max() - 1
    below = (h < h.rolling(200).mean()).astype(float)
    return (_c(-dd / 0.40) * 70 + below * 30).where(dd.notna())


def f_vix(px):
    v = px["^VIX"]
    v50 = v.rolling(50).mean()
    rising = _c((v50 / v50.shift(126) - 1) / 0.5)
    return (_c((v - 14) / 16) * 70 + rising * 30).where(v50.shift(126).notna())


def f_trend(px):
    s = px["^GSPC"]
    s50, s200 = s.rolling(50).mean(), s.rolling(200).mean()
    pct = s / s200 - 1
    death = (s50 < s200).astype(float)
    return (_c((0.03 - pct) / 0.13) * 75 + death * 25).clip(upper=100).where(s200.notna())


def f_breadth(px):
    r = px["RSP"] / px["SPY"]
    chg6 = r / r.shift(126) - 1
    return (_c(-chg6 / 0.08) * 100).where(r.shift(126).notna())


_FUNCS = {
    "curve": f_curve, "credit": f_credit, "financials": f_financials,
    "housing": f_housing, "vix": f_vix, "trend": f_trend, "breadth": f_breadth,
}


def factor_frame(px: pd.DataFrame | None = None) -> pd.DataFrame:
    """Daily DataFrame of every factor score + the weighted composite."""
    hit = _CACHE.get("ff")
    if px is None and hit and time.time() - hit[0] < _TTL:
        return hit[1]
    px = px if px is not None else load_prices()
    out = {}
    for k, fn in _FUNCS.items():
        try:
            s = fn(px)
            if s is not None:
                out[k] = s.astype(float)
        except KeyError:
            pass
    ff = pd.DataFrame(out, index=px.index)
    w = pd.Series({k: FACTORS[k][1] for k in ff.columns})
    avail = ff.notna()
    wsum = avail.mul(w, axis=1).sum(axis=1)
    ff["composite"] = (ff.fillna(0).mul(w, axis=1).sum(axis=1) / wsum).where(wsum >= 0.5)
    ff["coverage"] = wsum
    ff = ff.dropna(subset=["composite"])
    _CACHE["ff"] = (time.time(), ff)
    return ff


# ─── Reading ──────────────────────────────────────────────────────────────────
def band(score: float):
    for lo, hi, name, emoji in BANDS:
        if lo <= score < hi:
            return name, emoji
    return "Unknown", "⚪"


@dataclass
class DangerReading:
    score: float
    band: str
    emoji: str
    as_of: str
    change_1m: float
    similarity_2007: float      # 0–100, how closely today's factor mix matches Oct 2007
    factors: pd.DataFrame       # Factor | Today | Jul 2007 | Oct 2007 | Sep 2008 | Weight
    drivers: list


def _nearest(ff: pd.DataFrame, date: str) -> pd.Series:
    i = ff.index.searchsorted(pd.Timestamp(date))
    return ff.iloc[min(i, len(ff) - 1)]


def current() -> DangerReading:
    ff = factor_frame()
    today = ff.iloc[-1]
    month_ago = ff.iloc[-22] if len(ff) > 22 else ff.iloc[0]
    keys = [k for k in FACTORS if k in ff.columns]

    rows = []
    for k in keys:
        row = {"Factor": FACTORS[k][0], "Weight": FACTORS[k][1] * 100,
               "Today": today[k]}
        for lbl, d in REF_DATES.items():
            row[lbl] = _nearest(ff, d)[k]
        rows.append(row)
    table = pd.DataFrame(rows)

    # Similarity to the Oct-2007 top: 100 − weighted mean abs difference.
    ref = _nearest(ff, REF_DATES["Oct 2007 (market top)"])
    pairs = [(today[k], ref[k], FACTORS[k][1]) for k in keys
             if pd.notna(today[k]) and pd.notna(ref[k])]
    if pairs:
        wd = sum(abs(a - b) * w for a, b, w in pairs) / sum(w for *_, w in pairs)
        sim = max(0.0, 100 - wd)
    else:
        sim = float("nan")

    drivers = sorted(
        [(FACTORS[k][0], today[k], today[k] * FACTORS[k][1]) for k in keys if pd.notna(today[k])],
        key=lambda x: -x[2])
    drivers = [f"{n}: {v:.0f}/100" for n, v, _ in drivers[:3] if v >= 30]

    name, emoji = band(today["composite"])
    return DangerReading(
        score=float(today["composite"]), band=name, emoji=emoji,
        as_of=str(ff.index[-1].date()),
        change_1m=float(today["composite"] - month_ago["composite"]),
        similarity_2007=sim, factors=table, drivers=drivers,
    )


# ─── Validation: how often did a bear market follow each score band? ─────────
def forward_drawdown(px: pd.DataFrame, days: int = 252) -> pd.Series:
    """Worst S&P drawdown from each day's close over the next `days` sessions."""
    s = px["^GSPC"].dropna()
    fwd_min = s[::-1].rolling(days, min_periods=20).min()[::-1].shift(-1)
    return (fwd_min / s - 1)


def hit_rates(threshold: float = -0.15, days: int = 252) -> pd.DataFrame:
    """For each danger band: share of days followed by a ≥15% S&P drop within a year."""
    px = load_prices()
    ff = factor_frame()
    fdd = forward_drawdown(px, days).reindex(ff.index)
    # Exclude the last `days` sessions — their future isn't known yet.
    valid = ff.index <= px.index[-1] - pd.Timedelta(days=int(days * 1.45))
    df = pd.DataFrame({"score": ff["composite"], "fdd": fdd})[valid].dropna()
    rows = []
    for lo, hi, name, emoji in BANDS:
        sub = df[(df.score >= lo) & (df.score < hi)]
        rows.append({
            "Band": f"{emoji} {name} ({lo}–{min(hi, 100)})",
            "Days in band": len(sub),
            f"P(≥{abs(threshold)*100:.0f}% drop in 1y)": (sub.fdd <= threshold).mean() * 100 if len(sub) else np.nan,
            "Avg worst drop": sub.fdd.mean() * 100 if len(sub) else np.nan,
        })
    return pd.DataFrame(rows)


def likelihood_for(score: float, threshold: float = -0.15) -> float | None:
    """Historical frequency of a ≥15% drop within a year at today's band."""
    hr = hit_rates(threshold)
    name, _ = band(score)
    row = hr[hr["Band"].str.contains(name)]
    if row.empty:
        return None
    v = row.iloc[0, 2]
    return None if pd.isna(v) else float(v)
