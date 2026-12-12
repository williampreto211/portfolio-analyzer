"""
Walk-forward backtest of the conviction engine.

For each ticker we replay history: every `step` sessions, run
conviction.analyze() on ONLY the data available that day (no look-ahead),
record the verdict, then measure what the stock did next.

Key output — per verdict:
    fwd 20d / 60d return, % of times the stock fell, average worst drawdown,
    and EXCESS return vs that ticker's normal forward return over the same
    period (so a SELL is judged against "just holding", not against zero).

Results are cached to backtest_cache/ because a full run takes a minute or two.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import yfinance as yf

import conviction as C

CACHE_DIR = Path(__file__).parent / "backtest_cache"
ORDER = ["STRONG SELL", "SELL", "TRIM", "SELL ON BOUNCE", "HOLD", "ADD", "STRONG BUY"]

# A broad, mostly-survivor-neutral control set (indexes, sectors, megacaps,
# Canadian banks/energy/rails, commodities) so results don't hinge on your
# own picks alone.
BROAD = [
    "SPY", "QQQ", "IWM", "DIA", "EFA", "EEM", "XLF", "XLE", "XLK", "XLV", "XLI",
    "XLY", "XLP", "XLU", "XLB", "GLD", "SLV", "TLT",
    "AAPL", "MSFT", "AMZN", "GOOGL", "META", "NVDA", "JPM", "XOM", "JNJ", "PG",
    "INTC", "BA", "DIS", "PFE", "T", "WMT", "KO", "CSCO",
    "XIC.TO", "RY.TO", "TD.TO", "BNS.TO", "ENB.TO", "CNQ.TO", "CNR.TO", "SU.TO",
    "ABX.TO", "SHOP.TO", "BCE.TO",
]


def _history(ticker: str, years: int) -> pd.DataFrame:
    try:
        h = yf.Ticker(ticker).history(period=f"{years + 2}y", auto_adjust=True)
        if h.empty:
            return pd.DataFrame()
        h.index = pd.to_datetime(h.index).tz_localize(None)
        return h.dropna(subset=["Close"])
    except Exception:
        return pd.DataFrame()


def replay(ticker: str, years: int = 5, step: int = 5, window: int = 504) -> pd.DataFrame:
    """Verdicts on every `step`-th session over the last `years`, with forward outcomes."""
    h = _history(ticker, years)
    if len(h) < window + 80:
        return pd.DataFrame()
    close = h["Close"]
    start = max(window, len(h) - years * 252)
    rows = []
    for i in range(start, len(h) - 1, step):
        sl = h.iloc[i - window + 1: i + 1]
        c = C.analyze(ticker, hist=sl)
        if c is None:
            continue
        p0 = close.iloc[i]
        row = {"ticker": ticker, "date": h.index[i], "verdict": c.verdict, "score": c.score,
               **{f"c_{k}": v for k, v in c.components.items()},
               "rsi": c.rsi, "stretch": c.stretch_pct, "risk": c.drop_risk}
        for n in (20, 60):
            j = i + n
            if j < len(h):
                row[f"fwd{n}"] = close.iloc[j] / p0 - 1
                row[f"mdd{n}"] = close.iloc[i + 1: j + 1].min() / p0 - 1
        rows.append(row)
    return pd.DataFrame(rows)


def run(tickers: list[str], years: int = 5, step: int = 5, progress=None) -> pd.DataFrame:
    frames = []
    for k, t in enumerate(tickers):
        if progress:
            progress(k / len(tickers), t)
        df = replay(t, years, step)
        if not df.empty:
            frames.append(df)
    if not frames:
        return pd.DataFrame()
    out = pd.concat(frames, ignore_index=True)
    # Excess vs the ticker's own average forward return across the sample:
    for n in (20, 60):
        col = f"fwd{n}"
        out[f"xs{n}"] = out[col] - out.groupby("ticker")[col].transform("mean")
    return out


def summarize(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame()
    rows = []
    for v in ORDER:
        s = df[df.verdict == v]
        if s.empty:
            continue
        rows.append({
            "Verdict": v,
            "Signals": len(s),
            "Avg 20d %": s.fwd20.mean() * 100,
            "Avg 60d %": s.fwd60.mean() * 100,
            "vs normal 60d %": s.xs60.mean() * 100,
            "Fell within 60d %": (s.fwd60 < 0).mean() * 100,
            "Avg worst dip 60d %": s.mdd60.mean() * 100,
            "Big drop (≥10%) %": (s.mdd60 <= -0.10).mean() * 100,
        })
    return pd.DataFrame(rows)


def score_correlation(df: pd.DataFrame) -> float:
    """Spearman rank correlation of score vs 60-day excess return."""
    d = df.dropna(subset=["xs60"])
    if len(d) < 30:
        return float("nan")
    return float(d["score"].rank().corr(d["xs60"].rank()))


# ─── Disk cache ──────────────────────────────────────────────────────────────
def _dir(name: str) -> Path:
    """Backtests of your own holdings are personal → private/; market-wide ones are shared."""
    if name == "holdings":
        import portfolios as PF
        return PF.DATA_DIR / "backtest_cache"
    return CACHE_DIR


def save(name: str, df: pd.DataFrame):
    d = _dir(name)
    d.mkdir(parents=True, exist_ok=True)
    df.to_csv(d / f"{name}.csv", index=False)
    (d / f"{name}.meta.json").write_text(json.dumps({"ts": time.time()}))


def load(name: str, max_age_days: float = 7):
    f = _dir(name) / f"{name}.csv"
    m = _dir(name) / f"{name}.meta.json"
    if not f.exists() or not m.exists():
        return None, None
    ts = json.loads(m.read_text())["ts"]
    if (time.time() - ts) / 86400 > max_age_days:
        return None, ts
    return pd.read_csv(f, parse_dates=["date"]), ts


RISK_BANDS = [(0, 20, "Low"), (20, 40, "Moderate"), (40, 60, "Elevated"), (60, 101, "High")]


def risk_calibration(df: pd.DataFrame) -> pd.DataFrame:
    """How often each Drop-Risk band was followed by a ≥10% fall within 60 days."""
    if df.empty or "risk" not in df:
        return pd.DataFrame()
    d = df.dropna(subset=["mdd60"])
    rows = []
    for lo, hi, name in RISK_BANDS:
        s = d[(d.risk >= lo) & (d.risk < hi)]
        if s.empty:
            continue
        rows.append({
            "Drop risk": f"{name} ({lo}–{min(hi, 100)})",
            "Signals": len(s),
            "≥10% drop within 60d %": (s.mdd60 <= -0.10).mean() * 100,
            "≥20% drop within 60d %": (s.mdd60 <= -0.20).mean() * 100,
            "Avg worst dip %": s.mdd60.mean() * 100,
        })
    return pd.DataFrame(rows)
