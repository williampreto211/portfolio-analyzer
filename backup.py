"""
Backup & restore — one-click ZIP of all portfolios + settings.
"""
from __future__ import annotations

import io
import json
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).parent
import portfolios as _PF
PORTFOLIOS_DIR = _PF.PORTFOLIOS_DIR
SETTINGS_FILE  = ROOT / "settings.json"
ACTIVE_FILE    = ROOT / "active_portfolio.json"
ONBOARDING_FILE = ROOT / "onboarding_state.json"


def export_backup() -> bytes:
    """Return a ZIP archive (bytes) of all portfolios + settings."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        # Manifest
        manifest = {
            "exported_at": datetime.now().isoformat(),
            "version":     "1.0",
            "portfolios":  [],
            "files":       [],
        }
        # All portfolio folders
        if PORTFOLIOS_DIR.exists():
            for pdir in PORTFOLIOS_DIR.iterdir():
                if not pdir.is_dir(): continue
                manifest["portfolios"].append(pdir.name)
                for f in pdir.iterdir():
                    if f.is_file():
                        arc = f"portfolios/{pdir.name}/{f.name}"
                        zf.write(f, arc)
                        manifest["files"].append(arc)
        # Top-level config files
        for f in (SETTINGS_FILE, ACTIVE_FILE, ONBOARDING_FILE):
            if f.exists():
                zf.write(f, f.name)
                manifest["files"].append(f.name)
        zf.writestr("manifest.json", json.dumps(manifest, indent=2))
    return buf.getvalue()


def restore_backup(zip_bytes: bytes, overwrite: bool = False) -> dict:
    """Restore a backup ZIP. Returns summary of what was restored."""
    buf = io.BytesIO(zip_bytes)
    summary = {"portfolios_added": [], "portfolios_skipped": [], "files_written": 0}
    try:
        with zipfile.ZipFile(buf, "r") as zf:
            try:
                manifest = json.loads(zf.read("manifest.json"))
                portfolios_in_backup = manifest.get("portfolios", [])
            except Exception:
                portfolios_in_backup = []

            for arc in zf.namelist():
                if arc == "manifest.json": continue
                target = ROOT / arc
                # Don't blow away existing portfolios unless overwrite=True
                if arc.startswith("portfolios/") and target.exists() and not overwrite:
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(arc) as src, open(target, "wb") as dst:
                    dst.write(src.read())
                summary["files_written"] += 1

            # Tally portfolios
            from portfolios import list_portfolios
            current = set(list_portfolios())
            for p in portfolios_in_backup:
                if p in current:
                    summary["portfolios_added" if (ROOT / f"portfolios/{p}").exists() else "portfolios_skipped"].append(p)
        return summary
    except Exception as e:
        return {"error": str(e)}


def backup_filename() -> str:
    return f"portfolio_tracker_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.zip"
