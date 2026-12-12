"""Multi-portfolio infrastructure tests."""


def test_create_portfolio(isolated_portfolios):
    import portfolios as PF
    assert PF.create_portfolio("my_test")
    assert "my_test" in PF.list_portfolios()


def test_create_duplicate_returns_false(isolated_portfolios):
    import portfolios as PF
    PF.create_portfolio("dup")
    assert not PF.create_portfolio("dup")


def test_active_portfolio(isolated_portfolios):
    import portfolios as PF
    PF.create_portfolio("active_test")
    PF.set_active("active_test")
    assert PF.get_active() == "active_test"


def test_delete_portfolio_cannot_delete_active(isolated_portfolios):
    import portfolios as PF
    PF.create_portfolio("p1")
    PF.set_active("p1")
    assert not PF.delete_portfolio("p1")
    assert "p1" in PF.list_portfolios()


def test_file_path_includes_portfolio_name(isolated_portfolios):
    import portfolios as PF
    PF.create_portfolio("xyz")
    p = PF.file_path("portfolio.json", "xyz")
    assert "xyz" in str(p)
    assert p.name == "portfolio.json"


def test_portfolio_summary_empty(isolated_portfolios):
    import portfolios as PF
    PF.create_portfolio("empty")
    s = PF.portfolio_summary("empty")
    assert s["holdings"] == 0
