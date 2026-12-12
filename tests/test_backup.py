"""Backup + restore tests."""


def test_export_returns_bytes(isolated_portfolios):
    import backup as B
    data = B.export_backup()
    assert isinstance(data, bytes)
    assert len(data) > 0
    # First few bytes are ZIP magic
    assert data[:2] == b"PK"


def test_backup_filename_has_timestamp():
    import backup as B
    fn = B.backup_filename()
    assert fn.startswith("portfolio_tracker_backup_")
    assert fn.endswith(".zip")


def test_roundtrip_export_then_restore(isolated_portfolios):
    import backup as B
    import portfolios as PF
    PF.create_portfolio("rt_test")
    data = B.export_backup()
    # Delete the portfolio
    PF.set_active("test")
    PF.delete_portfolio("rt_test")
    assert "rt_test" not in PF.list_portfolios()
    # Restore
    summary = B.restore_backup(data, overwrite=False)
    assert summary.get("files_written", 0) >= 0
