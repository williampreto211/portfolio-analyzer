"""Data layer tests — caching, FX, snapshot logic (no network where possible)."""
import pytest


def test_save_and_load_portfolio(isolated_portfolios, sample_portfolio):
    import data as D
    D.save_portfolio(sample_portfolio)
    loaded = D.load_portfolio()
    assert loaded == sample_portfolio


def test_save_and_load_cash(isolated_portfolios):
    import data as D
    cash = {"cash_cad": 100.0, "total_deposits_cad": 1000.0,
            "inception_date": "2024-01-01",
            "reported_total_value_cad": 1100.0,
            "reported_all_time_return_pct": 10.0,
            "notes": "test"}
    D.save_cash(cash)
    assert D.load_cash() == cash


def test_normalize_yield_handles_percent():
    import data as D
    assert D.normalize_yield(3.5) == 3.5      # 3.5%
    assert D.normalize_yield(0.85) == 0.85    # 0.85% (low-yield ETF)


def test_normalize_yield_caps_absurd():
    import data as D
    assert D.normalize_yield(75) == 0          # >50% = bad data
    assert D.normalize_yield(None) == 0
    assert D.normalize_yield("garbage") == 0


def test_to_cad_passthrough():
    import data as D
    assert D.to_cad(100, "CAD") == 100
    # USD conversion uses live FX which we don't mock — just sanity-check it returns a number
    usd_to_cad = D.to_cad(100, "USD")
    assert isinstance(usd_to_cad, float)
    assert 100 <= usd_to_cad <= 200    # reasonable range
