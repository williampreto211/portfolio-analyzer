"""Smoke tests — every module imports without error."""
import importlib

MODULES = [
    "data", "portfolios", "signals", "patterns", "actions",
    "ideas", "extras", "health", "journal", "accounts",
    "tax", "tax_smart", "stress", "playbooks", "edge",
    "guards", "intraday", "risk", "mining", "glossary",
    "benchmark", "action_history", "privacy",
    "onboarding", "backup", "about", "auto_update",
    "local_analytics", "plugin_loader", "ui", "theme",
    "charts", "news", "options", "importer", "report",
    "simulator", "regime", "intelligence", "email_digest",
    "education", "sentiment", "transcripts",
    "journal_ai", "cashflow", "custom_indicators", "exports",
    "snapshots", "webhooks", "swap", "attribution", "api_server",
    "analysis", "conviction", "conviction_backtest", "crisis_radar", "holdings_upload", "insights", "warmer",
]


def test_all_modules_import():
    for m in MODULES:
        try:
            importlib.import_module(m)
        except Exception as e:
            raise AssertionError(f"Module {m} failed to import: {e}")


def test_module_count():
    """If we add modules to MODULES list, this catches forgotten registrations."""
    import os
    py_files = [f.replace(".py", "") for f in os.listdir(".")
                if f.endswith(".py") and not f.startswith("_")
                and f not in ("app.py", "menubar.py", "watcher.py", "gen_icons.py",
                              "fix_tickers.py", "setup.py")]
    # Allow icon_b64 generated file
    py_files = [f for f in py_files if f != "icon_b64"]
    assert len(MODULES) >= len(py_files) - 1, \
        f"MODULES list ({len(MODULES)}) is missing some .py files ({len(py_files)})"
