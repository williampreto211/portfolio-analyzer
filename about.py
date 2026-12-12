"""
App version + changelog + FAQ content for About page.
"""

VERSION = "1.0.0"
TAGLINE = "A local-first portfolio tracker that pretends to be Bloomberg, but free, on your Mac."

CHANGELOG = """
### 1.0.0 — Launch (May 2026)
- Multi-portfolio support with namespaced storage
- 50+ pages: Dashboard, Action List, Edge, Risk Guards, Tax-Smart, Mining Desk, more
- Earnings-aware action engine (defers sells near earnings)
- Insider cluster detector, CDR arb, pre-market scanner, 52w breakouts
- Wealthsimple CSV import (multi-portfolio target)
- Drawdown circuit breaker, Kelly sizer, liquidity warnings
- Action history with outcome tracking, benchmark comparison
- macOS .app + iPhone PWA + menu bar widget
- 3 LaunchAgents (dashboard, watcher, menu bar)
- 6 themes, privacy mode, customizable dashboard
- Telegram + macOS notifications, scheduled briefs (pre-market, morning, close, Friday)
- 100% local — no cloud, no login, no third-party data sharing
"""

ROADMAP = """
- 🔜 Plaid Canada integration (auto-sync from broker when available)
- 🔜 Multi-currency cost basis (USD account tracking separate from CAD)
- 🔜 Real options flow integration (if data feed becomes affordable)
- 🔜 Browser extension for Wealthsimple page → one-click sync
- 🔜 Apple Watch complication
- 🔜 Tax document generation (T5008 helper)
"""

FAQ = [
    {
        "q": "Is this safe? Will it have access to my Wealthsimple login?",
        "a": "No. The app **never asks for your Wealthsimple login** and has zero ability to talk "
             "to Wealthsimple. You manually export a CSV from Wealthsimple and upload it. See the "
             "🔐 Privacy & Security page for full audit of every external call.",
    },
    {
        "q": "Where does my data live?",
        "a": "On this Mac, in `~/portfolio_tracker/portfolios/`. Nothing on any cloud. Delete with "
             "`rm -rf ~/portfolio_tracker/portfolios` if you ever want to wipe it.",
    },
    {
        "q": "Does it work offline?",
        "a": "Mostly yes — the disk price cache serves last-known prices when you're offline. "
             "Live updates and notifications pause, but the app stays usable.",
    },
    {
        "q": "What if I want to add more positions?",
        "a": "Three ways: 1) Holdings page → ➕ Add/Update form, 2) Import a Wealthsimple CSV "
             "via 📥 Import WS CSV, 3) Edit `portfolio.json` directly with any text editor.",
    },
    {
        "q": "Can I track my partner's portfolio separately?",
        "a": "Yes — 👥 Portfolios page → Create new → name it whatever. Each portfolio has its "
             "own holdings, journal, targets, accounts, action history. Switch between them with "
             "the sidebar dropdown.",
    },
    {
        "q": "Will it always be free?",
        "a": "Yes. It runs entirely on your machine using free data (yfinance). The only "
             "optional paid integration is Anthropic API for LLM commentary (your own key, ~$0.01/brief).",
    },
    {
        "q": "Why are some of my holdings priced as $0?",
        "a": "yfinance can't find the ticker. Common for TSXV/CSE penny stocks. Use the "
             "🩹 Manual Price Override tab on the Holdings page to hard-set a value, OR use the "
             "smart ticker resolver in 🩺 Health Check to find the right symbol.",
    },
    {
        "q": "How accurate are the buy/sell signals?",
        "a": "They're **mechanical signals** based on technical indicators (RSI, SMAs, candlestick "
             "patterns) and your user-set price targets. Not financial advice. Use the "
             "📜 Action History page to see how well past signals played out for your specific holdings.",
    },
    {
        "q": "Does it support options trading?",
        "a": "There's a 🎲 Options page that screens for covered-call and cash-secured-put "
             "opportunities. Wealthsimple supports options only on their Premium tier — the screener "
             "still works as a learning tool regardless.",
    },
    {
        "q": "What about taxes?",
        "a": "💼 Tax-Smart recommends optimal account placement (TFSA/RRSP/Taxable). "
             "💸 Realized P&L computes capital gains via CRA-compliant FIFO. "
             "♻️ Tax-Loss Harvest flags loss-taking opportunities with superficial-loss warnings.",
    },
    {
        "q": "Can I undo a change?",
        "a": "Use 💾 Backup & Restore (in Settings) to export a ZIP of everything before "
             "making big changes. Restore by uploading the ZIP back.",
    },
    {
        "q": "How do I uninstall everything?",
        "a": "Run `~/portfolio_tracker/uninstall.sh` — stops the LaunchAgents. Delete "
             "`~/portfolio_tracker/` to remove the code. Drag `~/Applications/Portfolio Tracker.app` "
             "to Trash for the desktop app.",
    },
]
