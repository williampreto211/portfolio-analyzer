"""
Replace the portfolio's holdings from a positions CSV.

Accepts:
  • Wealthsimple "Holdings report" exports (Symbol, Exchange, Quantity, Book Value …)
  • Any simple CSV with ticker/symbol, shares/quantity and (optionally) avg cost or book value

Flow: parse() → diff() → apply(). apply() backs up portfolio.json first.
"""
from __future__ import annotations

import io
import json
import shutil
from datetime import datetime
from pathlib import Path

import pandas as pd

import data as D

# Exchange name → Yahoo Finance suffix
EXCH_SUFFIX = {
    "TSX": ".TO", "XTSE": ".TO", "TORONTO": ".TO",
    "TSXV": ".V", "TSX-V": ".V", "XTSX": ".V", "VENTURE": ".V",
    "NEO": ".NE", "CBOE CANADA": ".NE", "NEOE": ".NE", "CBOE CA": ".NE",
    "CSE": ".CN", "XCNQ": ".CN",
    "NYSE": "", "NASDAQ": "", "ARCA": "", "NYSE ARCA": "", "BATS": "", "AMEX": "", "XNAS": "", "XNYS": "",
}
CAD_SUFFIXES = (".TO", ".V", ".NE", ".CN")
CRYPTO = {"BTC", "ETH", "SOL", "XRP", "DOGE", "ADA", "LTC", "AVAX", "DOT", "LINK", "MATIC", "SHIB"}


def _col(df: pd.DataFrame, *names):
    norm = {c: c.strip().lower().replace("_", " ") for c in df.columns}
    for n in names:
        for c, nc in norm.items():
            if nc == n:
                return c
    for n in names:                       # loose "starts with" match, e.g. "book value (cad)"
        for c, nc in norm.items():
            if nc.startswith(n):
                return c
    return None


def _num(x):
    if pd.isna(x):
        return None
    s = str(x).replace("$", "").replace(",", "").replace("CAD", "").replace("USD", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


def _yahoo_symbol(sym: str, exch: str | None, sec_type: str | None) -> str:
    sym = sym.strip().upper().replace(" ", "")
    if sec_type and "crypto" in sec_type.lower() or (not exch and sym in CRYPTO):
        return f"{sym}-CAD" if "-" not in sym else sym
    if "." in sym and sym.rsplit(".", 1)[1] in ("TO", "V", "NE", "CN", "L"):
        return sym
    if exch:
        suf = EXCH_SUFFIX.get(exch.strip().upper())
        if suf is not None:
            return sym.replace(".", "-") + suf    # e.g. BBD.B on TSX → BBD-B.TO
    return sym


def parse(file_bytes: bytes) -> pd.DataFrame:
    """Return one row per holding: Ticker, Shares, Avg cost, Currency, Name."""
    text = file_bytes.decode("utf-8-sig", errors="replace")
    # Wealthsimple sometimes adds title/footer lines; find the header row.
    lines = text.splitlines()
    start = next((i for i, l in enumerate(lines[:15])
                  if any(k in l.lower() for k in ("symbol", "ticker"))), 0)
    raw = pd.read_csv(io.StringIO("\n".join(lines[start:])), skip_blank_lines=True)
    raw = raw.dropna(how="all")

    c_sym = _col(raw, "symbol", "ticker")
    if not c_sym:
        raise ValueError("Couldn't find a Symbol or Ticker column. Columns found: " + ", ".join(raw.columns))
    c_qty = _col(raw, "quantity", "shares", "qty", "units")
    if not c_qty:
        raise ValueError("Couldn't find a Quantity or Shares column.")
    c_exch = _col(raw, "exchange")
    c_type = _col(raw, "security type", "type")
    c_name = _col(raw, "name", "description", "security name")
    c_avg = _col(raw, "avg cost", "average cost", "average price", "avg price", "cost per share", "acb per share")
    c_book = _col(raw, "book value (market)", "book value", "total cost", "cost basis")
    c_bccy = _col(raw, "book value currency (market)", "book value currency")
    c_ccy = _col(raw, "market price currency", "currency")

    rows = []
    for _, r in raw.iterrows():
        sym = str(r[c_sym]) if pd.notna(r[c_sym]) else ""
        qty = _num(r[c_qty])
        if not sym or sym.lower() in ("nan", "total", "cash") or not qty:
            continue
        tk = _yahoo_symbol(sym, r[c_exch] if c_exch and pd.notna(r[c_exch]) else None,
                           str(r[c_type]) if c_type and pd.notna(r[c_type]) else None)
        avg = _num(r[c_avg]) if c_avg else None
        if avg is None and c_book:
            bv = _num(r[c_book])
            avg = bv / qty if bv else None
        ccy = None
        for c in (c_bccy, c_ccy):
            if c and pd.notna(r[c]) and str(r[c]).strip().upper() in ("CAD", "USD"):
                ccy = str(r[c]).strip().upper()
                break
        if not ccy:
            ccy = "CAD" if tk.endswith(CAD_SUFFIXES) or tk.endswith("-CAD") else "USD"
        rows.append({"Ticker": tk, "Shares": qty, "Avg cost": avg, "Currency": ccy,
                     "Name": str(r[c_name]) if c_name and pd.notna(r[c_name]) else ""})
    if not rows:
        raise ValueError("No holdings found in the file.")
    df = pd.DataFrame(rows)
    # Same ticker in several accounts (TFSA + RRSP…) → combine, weighted avg cost.
    df["_cost"] = df["Avg cost"].fillna(0) * df["Shares"]
    g = df.groupby("Ticker", as_index=False).agg(
        Shares=("Shares", "sum"), _cost=("_cost", "sum"), Currency=("Currency", "first"),
        Name=("Name", "first"), _hasavg=("Avg cost", lambda s: s.notna().any()))
    g["Avg cost"] = [c / s if h and s else None for c, s, h in zip(g._cost, g.Shares, g._hasavg)]
    return g[["Ticker", "Shares", "Avg cost", "Currency", "Name"]]


def diff(new: pd.DataFrame, current: dict | None = None) -> pd.DataFrame:
    cur = current if current is not None else D.load_portfolio()
    rows = []
    newmap = new.set_index("Ticker").to_dict("index")
    for tk, n in newmap.items():
        if tk not in cur:
            rows.append({"Change": "➕ New", "Ticker": tk, "Old shares": None, "New shares": n["Shares"],
                         "Avg cost": n["Avg cost"]})
        else:
            old = float(cur[tk].get("shares", 0) or 0)
            ch = "✏️ Changed" if abs(old - n["Shares"]) > 1e-6 else "· Same"
            rows.append({"Change": ch, "Ticker": tk, "Old shares": old, "New shares": n["Shares"],
                         "Avg cost": n["Avg cost"]})
    for tk, p in cur.items():
        if tk not in newmap:
            rows.append({"Change": "➖ Removed", "Ticker": tk, "Old shares": float(p.get("shares", 0) or 0),
                         "New shares": 0.0, "Avg cost": p.get("avg_cost")})
    order = {"➕ New": 0, "➖ Removed": 1, "✏️ Changed": 2, "· Same": 3}
    return pd.DataFrame(rows).sort_values(["Change", "Ticker"], key=lambda s: s.map(order) if s.name == "Change" else s)


def apply(new: pd.DataFrame, remove_missing: bool = True) -> Path:
    """Write the new holdings. Returns the backup path."""
    src = Path(D.PORTFOLIO_FILE())
    bdir = src.parent / "backups"
    bdir.mkdir(exist_ok=True)
    backup = bdir / f"portfolio_{datetime.now():%Y%m%d_%H%M%S}.json"
    if src.exists():
        shutil.copy2(src, backup)
    cur = D.load_portfolio()
    out = {} if remove_missing else dict(cur)
    for _, r in new.iterrows():
        rec = dict(cur.get(r.Ticker, {}))          # keep name/sector/targets etc.
        rec["shares"] = float(r.Shares)
        if pd.notna(r["Avg cost"]) and r["Avg cost"]:
            rec["avg_cost"] = round(float(r["Avg cost"]), 4)
        rec.setdefault("avg_cost", 0.0)
        rec.setdefault("currency", r.Currency)
        if r.Name and not rec.get("name"):
            rec["name"] = r.Name
        out[r.Ticker] = rec
    D.save_portfolio(out)
    return backup


def restore(backup: Path):
    shutil.copy2(backup, D.PORTFOLIO_FILE())


def list_backups() -> list[Path]:
    bdir = Path(D.PORTFOLIO_FILE()).parent / "backups"
    return sorted(bdir.glob("portfolio_*.json"), reverse=True) if bdir.exists() else []
