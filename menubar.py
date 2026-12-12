"""
macOS menu bar widget showing portfolio total + day P&L.

Lightweight: no Streamlit dependency, just pyobjc/rumps.
Reads from intelligence.portfolio_json_snapshot() so it stays in sync.

Install:
    pip install rumps
Run:
    python menubar.py
Or as LaunchAgent — see launchagents/com.portfolioanalyzer.menubar.plist
"""
from __future__ import annotations

import sys

try:
    import rumps
except ImportError:
    print("Install rumps: pip install rumps")
    sys.exit(1)

import intelligence as INTEL


class PortfolioMenuBar(rumps.App):
    def __init__(self):
        super().__init__("📊 $—", quit_button=None)
        self.menu = ["Refresh", "Open Dashboard", None, "Quit"]
        self.update_title(None)

    @rumps.timer(60)   # refresh every 60s
    def update_title(self, _):
        try:
            snap = INTEL.portfolio_json_snapshot()
            total = snap["totals"]["total_value"]
            day_chg = sum(h["Day Δ %"] * h["Value CAD"] / 100
                          for h in snap["holdings"])
            day_pct = day_chg / total * 100 if total else 0
            arrow = "📈" if day_pct >= 0 else "📉"
            self.title = f"{arrow} ${total/1000:.1f}k {day_pct:+.1f}%"
        except Exception as e:
            self.title = f"📊 err: {str(e)[:20]}"

    @rumps.clicked("Refresh")
    def refresh(self, _):
        self.update_title(None)

    @rumps.clicked("Open Dashboard")
    def open_dash(self, _):
        import subprocess
        subprocess.Popen(["open", "http://localhost:8501"])

    @rumps.clicked("Quit")
    def quit_app(self, _):
        rumps.quit_application()


if __name__ == "__main__":
    PortfolioMenuBar().run()
