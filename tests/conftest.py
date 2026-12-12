"""
Pytest config — isolate tests from real user data by pointing the portfolios
directory at a temp folder.
"""
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


@pytest.fixture(autouse=True)
def isolated_portfolios(monkeypatch, tmp_path):
    """Every test gets a clean sandboxed portfolios folder."""
    import portfolios as PF
    monkeypatch.setattr(PF, "PORTFOLIOS_DIR", tmp_path / "portfolios")
    monkeypatch.setattr(PF, "ACTIVE_FILE",    tmp_path / "active_portfolio.json")
    # Create a default "test" portfolio
    (tmp_path / "portfolios" / "test").mkdir(parents=True, exist_ok=True)
    PF.set_active("test")
    yield tmp_path


@pytest.fixture
def sample_portfolio():
    """A minimal valid portfolio for tests."""
    return {
        "VFV.TO": {"shares": 10, "avg_cost": 100, "currency": "CAD",
                   "name": "Vanguard S&P 500", "sector": "ETF"},
        "RY.TO":  {"shares": 5,  "avg_cost": 120, "currency": "CAD",
                   "name": "Royal Bank", "sector": "Financials"},
    }


@pytest.fixture
def saved_portfolio(sample_portfolio, isolated_portfolios):
    """Portfolio fixture that's already written to disk."""
    import data as D
    D.save_portfolio(sample_portfolio)
    return sample_portfolio
