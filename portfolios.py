"""
Multi-portfolio infrastructure.

Each portfolio lives in its own subfolder under `portfolios/` with the same
file layout as the original single-portfolio app:

  portfolios/main/
    portfolio.json
    cash.json
    transactions.csv
    price_targets.json
    watchlist.json
    alerts.json
    journal.csv
    accounts.json
    action_history.json

The active portfolio name is stored in `active_portfolio.json` at the repo root.
On first load, migrate existing root-level files into `portfolios/main/`.

`data.py` and other modules route file access through `current_path(name)`.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import os

ROOT = Path(__file__).parent
# Personal data lives in private/ (git-ignored). Override with PORTFOLIO_DATA_DIR.
DATA_DIR       = Path(os.environ.get("PORTFOLIO_DATA_DIR", ROOT / "private")).expanduser()
PORTFOLIOS_DIR = DATA_DIR / "portfolios"
ACTIVE_FILE    = DATA_DIR / "active_portfolio.json"

# Files that belong to a single portfolio (relative names)
PORTFOLIO_FILES = [
    "portfolio.json", "cash.json", "transactions.csv",
    "price_targets.json", "watchlist.json", "alerts.json",
    "journal.csv", "accounts.json", "action_history.json",
]


def _ensure_dirs():
    PORTFOLIOS_DIR.mkdir(parents=True, exist_ok=True)


def list_portfolios() -> list[str]:
    _ensure_dirs()
    return sorted([p.name for p in PORTFOLIOS_DIR.iterdir() if p.is_dir()])


def get_active() -> str:
    if ACTIVE_FILE.exists():
        try:
            return json.load(open(ACTIVE_FILE)).get("active", "main")
        except Exception:
            return "main"
    return "main"


def set_active(name: str):
    json.dump({"active": name}, open(ACTIVE_FILE, "w"))


def portfolio_path(name: str | None = None) -> Path:
    name = name or get_active()
    p = PORTFOLIOS_DIR / name
    p.mkdir(parents=True, exist_ok=True)
    return p


def file_path(filename: str, portfolio: str | None = None) -> Path:
    """Return path to a portfolio-namespaced file."""
    return portfolio_path(portfolio) / filename


def create_portfolio(name: str, copy_from: str | None = None) -> bool:
    """Create a new empty portfolio (or duplicate from an existing one)."""
    _ensure_dirs()
    new = PORTFOLIOS_DIR / name
    if new.exists(): return False
    new.mkdir()
    if copy_from:
        src = PORTFOLIOS_DIR / copy_from
        if src.exists():
            for f in PORTFOLIO_FILES:
                if (src / f).exists():
                    shutil.copy2(src / f, new / f)
    return True


def delete_portfolio(name: str) -> bool:
    """Delete a portfolio. Can't delete the active one."""
    if name == get_active(): return False
    p = PORTFOLIOS_DIR / name
    if p.exists():
        shutil.rmtree(p)
        return True
    return False


def migrate_legacy_files() -> bool:
    """One-time migration: if root has files but portfolios/main is empty,
    move the root files into portfolios/main."""
    main = PORTFOLIOS_DIR / "main"
    if main.exists() and any(main.iterdir()):
        return False     # already migrated
    main.mkdir(parents=True, exist_ok=True)
    moved = False
    for f in PORTFOLIO_FILES:
        root_file = ROOT / f
        target = main / f
        if root_file.exists() and not target.exists():
            shutil.move(str(root_file), str(target))
            moved = True
    return moved


def portfolio_summary(name: str) -> dict:
    """Lightweight summary for the portfolios list view."""
    try:
        pjson = file_path("portfolio.json", name)
        cjson = file_path("cash.json", name)
        n_holdings = 0
        if pjson.exists():
            data = json.load(open(pjson))
            n_holdings = sum(1 for h in data.values() if h.get("shares", 0) > 0)
        cash = 0
        reported = 0
        if cjson.exists():
            c = json.load(open(cjson))
            cash = float(c.get("cash_cad", 0))
            reported = float(c.get("reported_total_value_cad", 0))
        return {
            "name": name, "holdings": n_holdings,
            "cash": cash, "reported_total": reported,
        }
    except Exception:
        return {"name": name, "holdings": 0, "cash": 0, "reported_total": 0}
