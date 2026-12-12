"""
Plugin loader — discover .py files in plugins/ and expose them to app.py.

Skips files starting with `_` (treated as drafts/examples).
Each plugin must define PAGE_NAME and a render() function.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).parent
PLUGINS_DIR = ROOT / "plugins"


def discover_plugins() -> dict[str, dict]:
    """Returns {page_name: {render: fn, group: group_name}}."""
    out = {}
    if not PLUGINS_DIR.exists(): return out
    for f in PLUGINS_DIR.glob("*.py"):
        if f.name.startswith("_") or f.name == "__init__.py": continue
        try:
            spec = importlib.util.spec_from_file_location(f"plugins.{f.stem}", f)
            mod  = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            page = getattr(mod, "PAGE_NAME", None)
            render = getattr(mod, "render", None)
            if page and callable(render):
                out[page] = {
                    "render": render,
                    "group":  getattr(mod, "SIDEBAR_GROUP", "🧩 Plugins"),
                }
        except Exception as e:
            print(f"[plugin loader] {f.name} failed: {e}")
    return out
