#!/usr/bin/env bash
# Stop and remove the LaunchAgents.
set -e
TARGET_DIR="$HOME/Library/LaunchAgents"
DASHBOARD="com.portfolioanalyzer.dashboard"
WATCHER="com.portfolioanalyzer.watcher"

launchctl unload "$TARGET_DIR/$DASHBOARD.plist" 2>/dev/null || true
launchctl unload "$TARGET_DIR/$WATCHER.plist"   2>/dev/null || true
rm -f "$TARGET_DIR/$DASHBOARD.plist" "$TARGET_DIR/$WATCHER.plist"
echo "✓ Uninstalled. Files in ~/portfolio_tracker preserved."
