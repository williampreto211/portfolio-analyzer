"""Technical indicator tests — pure math, no network."""
import numpy as np
import pandas as pd


def test_rsi_basic():
    import signals as SIG
    # Constant prices → RSI undefined (NaN) or 50
    s = pd.Series([100.0] * 30)
    r = SIG.rsi(s)
    assert r.isna().all() or r.iloc[-1] in (50, 0, 100) or pd.isna(r.iloc[-1])


def test_rsi_overbought():
    import signals as SIG
    # Steadily rising prices → RSI should be high (or NaN if all gains, no losses)
    s = pd.Series(range(100, 130)).astype(float)
    r = SIG.rsi(s)
    # Either NaN (pure uptrend, no down days) or high
    val = r.iloc[-1]
    assert pd.isna(val) or val > 60


def test_rsi_oversold():
    import signals as SIG
    s = pd.Series(range(130, 100, -1)).astype(float)
    r = SIG.rsi(s)
    val = r.iloc[-1]
    assert pd.isna(val) or val < 40


def test_sma():
    import signals as SIG
    s = pd.Series([float(x) for x in range(20)])
    m = SIG.sma(s, 5)
    assert m.iloc[-1] == 17  # mean of 15,16,17,18,19


def test_set_target_persists(isolated_portfolios):
    import signals as SIG
    SIG.set_target("NVDA", entry=100, sell=200, stop=80, notes="test")
    t = SIG.load_targets()
    assert "NVDA" in t
    assert t["NVDA"]["entry"] == 100
