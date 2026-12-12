"""
Onboarding helpers — first-launch detection + welcome wizard state.
"""
from __future__ import annotations

import json
from pathlib import Path

import portfolios as _PF

ROOT = Path(__file__).parent
ONBOARDING_FILE = ROOT / "onboarding_state.json"


def is_first_launch() -> bool:
    """True if no portfolios have any holdings AND onboarding hasn't been marked done."""
    if ONBOARDING_FILE.exists():
        try:
            d = json.load(open(ONBOARDING_FILE))
            if d.get("completed"): return False
        except Exception:
            pass
    for name in _PF.list_portfolios():
        try:
            p = _PF.file_path("portfolio.json", name)
            if p.exists():
                data = json.load(open(p))
                if any(h.get("shares", 0) > 0 for h in data.values()):
                    return False
        except Exception:
            continue
    return True


def mark_completed():
    json.dump({"completed": True}, open(ONBOARDING_FILE, "w"))


def reset():
    if ONBOARDING_FILE.exists():
        ONBOARDING_FILE.unlink()


# ─── Demo data ───────────────────────────────────────────────────────────────
DEMO_PORTFOLIO = {
    "VFV.TO":   {"shares": 30, "avg_cost": 110.00, "currency": "CAD",
                 "name": "Vanguard S&P 500 Index ETF", "sector": "ETF"},
    "XIC.TO":   {"shares": 50, "avg_cost": 32.50,  "currency": "CAD",
                 "name": "iShares Core S&P/TSX Capped Composite", "sector": "ETF"},
    "RY.TO":    {"shares": 20, "avg_cost": 130.00, "currency": "CAD",
                 "name": "Royal Bank of Canada", "sector": "Financials"},
    "ENB.TO":   {"shares": 100, "avg_cost": 48.00, "currency": "CAD",
                 "name": "Enbridge Inc", "sector": "Energy"},
    "NVDA.NE":  {"shares": 15, "avg_cost": 50.00,  "currency": "CAD",
                 "name": "NVIDIA (CDR)", "sector": "Technology"},
    "ZAG.TO":   {"shares": 40, "avg_cost": 14.50,  "currency": "CAD",
                 "name": "BMO Aggregate Bond Index ETF", "sector": "ETF"},
}

DEMO_CASH = {
    "cash_cad": 5000,
    "total_deposits_cad": 35000,
    "inception_date": "2023-01-01",
    "reported_total_value_cad": 42000,
    "reported_all_time_return_pct": 20.0,
    "notes": "Demo data — replace with your own holdings.",
}


def load_demo_portfolio(name: str = "demo") -> bool:
    """Create a demo portfolio + populate with sample holdings."""
    if name in _PF.list_portfolios():
        return False
    _PF.create_portfolio(name)
    _PF.set_active(name)
    import data as D
    D.save_portfolio(DEMO_PORTFOLIO)
    D.save_cash(DEMO_CASH)
    return True
