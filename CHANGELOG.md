# Changelog

## v1.0.0 — Launch (May 2026)

### Core
- Multi-portfolio support with isolated storage per portfolio (`portfolios/<name>/`)
- Auto-migration from legacy single-portfolio file layout
- Disk-persistent price cache (`price_cache.json`) — survives Yahoo rate limits
- Smart ticker resolver with `.TO/.V/.NE/.CN` fallback

### Dashboard & navigation
- 50+ pages in 8 sidebar groups with quick-nav search
- Hot Actions banner showing top-3 urgent items above the fold
- Daily Brief banner
- Customizable dashboard sections (9 toggleable blocks)
- 6 color themes (Default Blue, Forest Green, Sunset Orange, Crimson, Monochrome, Cyber Purple)
- Keyboard shortcuts (`g`+letter for nav, `/` for search, `?` for help)
- Floating eye toggle (top-right) for privacy mode blur

### Buy/sell guidance
- 🎯 Action List — prioritized BUY/SELL/TRIM/STOP with earnings-awareness
- Earnings-aware deferrals (no SELL signal within 7d of earnings)
- 📡 Intraday alert engine (breakouts, breakdowns, bounces, parabolic, pullbacks)
- 6 scheduled briefs/day (pre-market, morning, lunch, close, Friday)

### Information edge
- 👥 Insider cluster detector
- 📅 Earnings drift analyzer (historical post-earnings reactions)
- 🪞 CDR arbitrage tracker
- 🚀 52-week breakout scanner
- 💰 Dividend ex-date calendar

### Risk management
- 🛑 Drawdown circuit breaker
- 🧊 Cooling-off detector
- 🎲 Kelly position sizer
- 💧 Liquidity warnings
- ⚠️ Value at Risk (historical + parametric)
- 🌪 Stress test (2008/2020/2022 historical scenarios)

### Tax (Canadian)
- 🏦 TFSA/RRSP/FHSA contribution-room tracker (CRA 2009-2026)
- 💼 Asset-location recommendations
- 💸 FIFO realized P&L
- ♻️ Tax-loss harvest pairs with superficial-loss warnings

### Analytics
- 📈 Performance vs benchmarks (S&P 500 / TSX / All-Equity / 60-40 / All-Bond)
- 🩺 Composite Portfolio Health Score
- 🧬 Correlation matrix
- 🌡️ Sector rotation heatmap
- 🌊 Volatility regime detector
- 📊 Calendar heatmap of daily returns
- 📐 3D risk/return/weight scatter

### Discipline
- 📓 Trade journal with conviction tracking
- ✅ Pre-Trade Checklist (8-question form, red-flag detection)
- 📜 Action history with outcome computation 7d+ later

### Integration
- Wealthsimple CSV import with multi-portfolio target
- macOS notifications (LaunchAgent)
- Telegram bot integration
- Optional Anthropic Claude API for LLM briefings
- JSON API endpoint for menu bar / external clients

### Apps
- macOS `.app` bundle (Chrome app-mode launcher)
- iPhone PWA (Add to Home Screen)
- macOS menu bar widget (`rumps`)

### Distribution
- One-click `setup.sh` for fresh-Mac install
- Plugin system (`plugins/` folder auto-loaded)
- Auto-update check (polls GitHub releases)
- Backup/restore (ZIP all portfolios)
- Local-only usage analytics

### Privacy
- 🔐 Privacy & Security audit page documents every external call
- Zero login, zero cloud, zero data sharing
- Optional integrations off by default
- Verifiable via Little Snitch / source code grep
