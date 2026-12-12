#!/usr/bin/env bash
# Install LaunchAgents so dashboard + watcher run permanently
# and auto-start at login (and restart on crash).
set -e

ROOT="$(cd "$(dirname "$0")" && pwd)"
TARGET_DIR="$HOME/Library/LaunchAgents"
mkdir -p "$TARGET_DIR"

DASHBOARD="com.portfolioanalyzer.dashboard"
WATCHER="com.portfolioanalyzer.watcher"

echo "→ Ensuring venv + deps..."
cd "$ROOT"
if [ ! -d ".venv" ]; then
  python3 -m venv .venv
fi
source .venv/bin/activate
pip install -q -r requirements.txt
deactivate

echo "→ Copying LaunchAgents to $TARGET_DIR..."
sed "s#__ROOT__#$ROOT#g" "$ROOT/launchagents/$DASHBOARD.plist" > "$TARGET_DIR/$DASHBOARD.plist"
sed "s#__ROOT__#$ROOT#g" "$ROOT/launchagents/$WATCHER.plist" > "$TARGET_DIR/$WATCHER.plist"

# Unload first (in case already loaded) then load
echo "→ Loading LaunchAgents..."
launchctl unload "$TARGET_DIR/$DASHBOARD.plist" 2>/dev/null || true
launchctl unload "$TARGET_DIR/$WATCHER.plist"   2>/dev/null || true
launchctl load   "$TARGET_DIR/$DASHBOARD.plist"
launchctl load   "$TARGET_DIR/$WATCHER.plist"

echo ""
echo "✓ Installed."
echo "  Dashboard:  http://localhost:8501  (auto-starts at login, restarts on crash)"
echo "  Watcher:    every 5 min, sends macOS notifications on target hits"
echo ""
echo "Logs:"
echo "  $ROOT/dashboard.log"
echo "  $ROOT/watcher.log"
echo ""
echo "Manage:"
echo "  launchctl list | grep portfolioanalyzer"
echo "  ./uninstall.sh                  # to remove"
echo "  tail -f $ROOT/watcher.log       # to watch alerts live"
