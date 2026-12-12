"""Trade journal tests."""


def test_empty_journal(isolated_portfolios):
    import journal as J
    df = J.load_journal()
    assert df.empty


def test_add_entry(isolated_portfolios):
    import journal as J
    J.add_entry("NVDA", "BUY", 100.0, shares=10, reason="test thesis")
    df = J.load_journal()
    assert len(df) == 1
    assert df.iloc[0]["ticker"] == "NVDA"
    assert df.iloc[0]["decision"] == "BUY"


def test_close_entry(isolated_portfolios):
    import journal as J
    J.add_entry("NVDA", "BUY", 100, shares=10)
    J.close_entry(0, "win", 120)
    df = J.load_journal()
    assert df.iloc[0]["outcome"] == "win"
    assert df.iloc[0]["outcome_price"] == 120.0


def test_stats_empty(isolated_portfolios):
    import journal as J
    s = J.stats()
    assert s["n"] == 0
