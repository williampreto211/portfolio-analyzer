"""
Canadian account types + contribution room tracker.
Supports TFSA, RRSP, FHSA, Taxable (non-registered).
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

ROOT = Path(__file__).parent
import portfolios as _PF
def ACCOUNTS_FILE(): return _PF.file_path("accounts.json")

# ─── CRA contribution limits ──────────────────────────────────────────────────
# TFSA annual limits (CRA): 2009-2025
TFSA_ANNUAL_LIMITS = {
    2009: 5000, 2010: 5000, 2011: 5000, 2012: 5000,
    2013: 5500, 2014: 5500,
    2015: 10000,
    2016: 5500, 2017: 5500, 2018: 5500,
    2019: 6000, 2020: 6000, 2021: 6000, 2022: 6000,
    2023: 6500,
    2024: 7000,
    2025: 7000,
    2026: 7000,  # estimate
}

# RRSP: 18% of prior year's earned income, max:
RRSP_ANNUAL_MAX = {
    2023: 30780, 2024: 31560, 2025: 32490, 2026: 33000,
}

# FHSA: $8,000/yr, $40,000 lifetime
FHSA_ANNUAL_LIMIT = 8000
FHSA_LIFETIME_LIMIT = 40000


def cumulative_tfsa_room(birth_year: int, today: date | None = None) -> int:
    """Lifetime TFSA contribution room since user turned 18, ignoring contributions."""
    today = today or date.today()
    start = max(2009, birth_year + 18)
    return sum(v for y, v in TFSA_ANNUAL_LIMITS.items() if start <= y <= today.year)


def load_accounts() -> dict:
    if ACCOUNTS_FILE().exists():
        return json.load(open(ACCOUNTS_FILE()))
    return default_accounts()

def save_accounts(d: dict):
    json.dump(d, open(ACCOUNTS_FILE(), "w"), indent=2)


def default_accounts() -> dict:
    return {
        "TFSA": {
            "type": "TFSA",
            "birth_year": 2000,
            "lifetime_room_used_cad": 0,
            "current_balance_cad": 0,
            "tickers": [],
            "notes": "Tax-Free Savings Account",
        },
        "RRSP": {
            "type": "RRSP",
            "deduction_limit_cad": 0,
            "current_balance_cad": 0,
            "tickers": [],
            "notes": "Use prior year's CRA Notice of Assessment for deduction limit",
        },
        "FHSA": {
            "type": "FHSA",
            "opened_year": None,
            "lifetime_room_used_cad": 0,
            "current_balance_cad": 0,
            "tickers": [],
            "notes": "First Home Savings Account — $8k/yr, $40k lifetime",
        },
        "Taxable": {
            "type": "Taxable",
            "current_balance_cad": 0,
            "tickers": [],
            "notes": "Non-registered. Realized gains are taxable; losses claimable.",
        },
    }


def contribution_summary(accounts: dict) -> list[dict]:
    """All numeric columns must be uniformly numeric for Arrow/Streamlit.
    Use 0 (not '—') for N/A so st.dataframe doesn't crash."""
    today = date.today()
    out = []
    for name, a in accounts.items():
        if a["type"] == "TFSA":
            total = cumulative_tfsa_room(a.get("birth_year", 2000), today)
            used  = float(a.get("lifetime_room_used_cad", 0))
            avail = total - used
            out.append({"Account": name, "Type": "TFSA",
                        "Lifetime Room": float(total), "Used": used, "Available": float(avail),
                        "Note": "Withdraw + recontribute next calendar year"})
        elif a["type"] == "RRSP":
            limit = float(a.get("deduction_limit_cad", 0))
            out.append({"Account": name, "Type": "RRSP",
                        "Lifetime Room": 0.0, "Used": 0.0, "Available": limit,
                        "Note": f"Year {today.year} new max: ${RRSP_ANNUAL_MAX.get(today.year, 33000):,}"})
        elif a["type"] == "FHSA":
            used = float(a.get("lifetime_room_used_cad", 0))
            avail = float(FHSA_LIFETIME_LIMIT) - used
            out.append({"Account": name, "Type": "FHSA",
                        "Lifetime Room": float(FHSA_LIFETIME_LIMIT), "Used": used,
                        "Available": float(min(avail, FHSA_ANNUAL_LIMIT)),
                        "Note": "8k/yr · 40k lifetime · use for 1st home"})
        else:
            out.append({"Account": name, "Type": a["type"],
                        "Lifetime Room": 0.0, "Used": 0.0, "Available": 0.0,
                        "Note": "Realized gains taxable; 50% inclusion rate (CA)"})
    return out
