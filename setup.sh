#!/usr/bin/env bash
# Portfolio Tracker — one-click setup for fresh Mac install.
# Run with: bash setup.sh
set -e

ROOT="$(cd "$(dirname "$0")" && pwd)"
echo ""
echo "📊 Portfolio Tracker — Setup"
echo "════════════════════════════════════════════"
echo ""

# 1. Python check
if ! command -v python3 &> /dev/null; then
    echo "❌ Python 3 not found. Install via: brew install python3"
    exit 1
fi
PY_VERSION=$(python3 --version)
echo "✓ $PY_VERSION"

# 2. Create venv
if [ ! -d "$ROOT/.venv" ]; then
    echo "→ Creating virtualenv…"
    python3 -m venv "$ROOT/.venv"
fi
source "$ROOT/.venv/bin/activate"
echo "✓ Virtualenv ready"

# 3. Install dependencies
echo "→ Installing Python packages…"
pip install -q --upgrade pip
pip install -q -r "$ROOT/requirements.txt"
echo "✓ Dependencies installed"

# 4. Generate app icons
if [ ! -f "$ROOT/icons/AppIcon.icns" ]; then
    echo "→ Generating app icons…"
    python "$ROOT/gen_icons.py" > /dev/null 2>&1 || echo "  (icon generation skipped — non-fatal)"
fi

# 5. Build .app bundle
if [ ! -d "$ROOT/Portfolio Tracker.app" ]; then
    echo "→ Building macOS .app bundle…"
    mkdir -p "$ROOT/Portfolio Tracker.app/Contents/MacOS" "$ROOT/Portfolio Tracker.app/Contents/Resources"
    # plist already in repo
    [ -f "$ROOT/icons/AppIcon.icns" ] && cp "$ROOT/icons/AppIcon.icns" "$ROOT/Portfolio Tracker.app/Contents/Resources/"
fi

# 6. Install to ~/Applications
APP_DIR="$HOME/Applications"
mkdir -p "$APP_DIR"
if [ ! -e "$APP_DIR/Portfolio Tracker.app" ]; then
    echo "→ Installing app to ~/Applications…"
    cp -R "$ROOT/Portfolio Tracker.app" "$APP_DIR/"
    /System/Library/Frameworks/CoreServices.framework/Versions/A/Frameworks/LaunchServices.framework/Versions/A/Support/lsregister -f "$APP_DIR/Portfolio Tracker.app" 2>/dev/null || true
fi
echo "✓ App installed at: $APP_DIR/Portfolio Tracker.app"

# 7. Install LaunchAgents (auto-start dashboard + watcher + menu bar)
LA_DIR="$HOME/Library/LaunchAgents"
mkdir -p "$LA_DIR"
for agent in dashboard watcher menubar; do
    label="com.portfolioanalyzer.$agent"
    src="$ROOT/launchagents/$label.plist"
    dst="$LA_DIR/$label.plist"
    if [ -f "$src" ]; then
        sed "s#__ROOT__#$ROOT#g" "$src" > "$dst"
        launchctl unload "$dst" 2>/dev/null || true
        launchctl load "$dst" 2>/dev/null || true
        echo "  ✓ LaunchAgent: $agent"
    fi
done

# 8. Desktop shortcut
ln -sfn "$APP_DIR/Portfolio Tracker.app" "$HOME/Desktop/Portfolio Tracker.app"
echo "✓ Desktop shortcut created"

# 9. Done
echo ""
echo "════════════════════════════════════════════"
echo "✅ Setup complete!"
echo ""
echo "  Dashboard: http://localhost:8501"
echo "  iPhone:    http://$(ipconfig getifaddr en0 2>/dev/null || echo 'YOUR_LAN_IP'):8501"
echo ""
echo "  Launch:    Double-click 'Portfolio Tracker' on your Desktop"
echo "             OR run: open -a 'Portfolio Tracker'"
echo "             OR visit: http://localhost:8501"
echo ""
echo "  Menu bar:  📊 \$X.Xk in your top-right (within ~60 sec)"
echo ""
echo "  Uninstall: bash uninstall.sh"
echo "════════════════════════════════════════════"
