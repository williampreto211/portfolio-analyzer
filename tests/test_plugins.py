"""Plugin loader tests."""


def test_discover_plugins():
    import plugin_loader as PL
    plugins = PL.discover_plugins()
    # We have ath_tracker + currency_converter at minimum
    assert "📈 Personal ATH Tracker" in plugins
    assert "💱 FX Converter" in plugins


def test_plugin_has_render_function():
    import plugin_loader as PL
    plugins = PL.discover_plugins()
    for name, info in plugins.items():
        assert callable(info["render"]), f"{name} render is not callable"


def test_underscore_plugins_skipped():
    """Files like _example.py should NOT be loaded."""
    import plugin_loader as PL
    plugins = PL.discover_plugins()
    for name in plugins:
        assert not name.startswith("_")
