"""
Trade journal — log every decision with reason, target, outcome.
Helps you spot patterns in your own behavior.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).parent
import portfolios as _PF
def JOURNAL_FILE(): return _PF.file_path("journal.csv")

COLS = ["date", "ticker", "decision", "price", "shares", "reason",
        "target", "stop", "conviction", "outcome", "outcome_price", "outcome_date"]


def load_journal() -> pd.DataFrame:
    if JOURNAL_FILE().exists():
        df = pd.read_csv(JOURNAL_FILE())
        for c in COLS:
            if c not in df.columns: df[c] = None
        return df[COLS]
    return pd.DataFrame(columns=COLS)


def save_journal(df: pd.DataFrame):
    df.to_csv(JOURNAL_FILE(), index=False)


def add_entry(ticker, decision, price, shares=0, reason="", target=None, stop=None,
              conviction="medium"):
    df = load_journal()
    row = {
        "date": date.today().isoformat(),
        "ticker": ticker.upper(), "decision": decision.upper(),
        "price": float(price) if price else None,
        "shares": float(shares) if shares else None,
        "reason": reason, "target": target, "stop": stop,
        "conviction": conviction,
        "outcome": "open", "outcome_price": None, "outcome_date": None,
    }
    df = pd.concat([df, pd.DataFrame([row])], ignore_index=True)
    save_journal(df)
    return df


def close_entry(idx: int, outcome: str, outcome_price: float):
    df = load_journal()
    if idx >= len(df): return df
    df.at[idx, "outcome"] = outcome
    df.at[idx, "outcome_price"] = float(outcome_price)
    df.at[idx, "outcome_date"] = date.today().isoformat()
    save_journal(df)
    return df


def stats() -> dict:
    df = load_journal()
    if df.empty: return {"n": 0}
    closed = df[df["outcome"].isin(["win", "loss", "breakeven"])]
    return {
        "n_total":     len(df),
        "n_open":      (df["outcome"] == "open").sum(),
        "n_closed":    len(closed),
        "n_wins":      (closed["outcome"] == "win").sum(),
        "n_losses":    (closed["outcome"] == "loss").sum(),
        "win_rate":    (closed["outcome"] == "win").sum() / len(closed) * 100 if len(closed) else 0,
        "by_decision": df["decision"].value_counts().to_dict(),
        "by_conviction": df.groupby("conviction")["outcome"].value_counts().to_dict() if "conviction" in df else {},
    }
