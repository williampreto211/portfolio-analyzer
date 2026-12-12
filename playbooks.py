"""
Strategy playbooks — embedded strategy guides with entry/exit rules
and example screens against the current portfolio universe.
"""

PLAYBOOKS = {
    "🎡 The Wheel": """
### The Wheel Strategy
A repeatable income strategy: get paid to wait for a lower entry, then get paid to wait for a higher exit.

**1. Cash-Secured Put**
- Pick a quality name you'd be happy to own (think: large-cap dividend payers — RY, BMO, ENB, BCE).
- Sell a **30-45 DTE put** at a strike 5-10% below current price.
- Collect premium. Either:
  - Stock stays above strike → keep premium, repeat.
  - Stock drops below strike → assigned, you own it at strike − premium = discount entry.

**2. Covered Call**
- Once you own 100+ shares, sell a 30-45 DTE call 5-10% above current.
- Either:
  - Stock stays below strike → keep premium + shares, sell another call.
  - Stock above strike → shares called away, profit = strike − cost + premium. Back to step 1.

**Risk:** big drop after assignment. Pick names you genuinely want long-term.
**Suitable on:** RY.TO, BMO.TO, ENB.TO, SU.TO, NVDA, AAPL, MSFT — high-IV, liquid options.
""",

    "📈 Covered Call (income only)": """
### Covered Call Income
Generate 1-3% monthly yield on existing positions you don't want to sell yet.

**Setup:**
- Need 100+ shares per contract.
- Sell a **monthly OTM call** at delta ~0.20-0.30 (≈70-80% probability of staying OTM).
- Target: 1-2% premium / strike, annualized 12-25%.

**Exit rules:**
- If call goes deep ITM → roll out + up (avoid assignment).
- If stock craters → keep the premium, you wanted to hold anyway.

**Good candidates:**
- Positions of 100+ shares in liquid, large-cap names or ETFs you're happy to keep
- Skip penny stocks and thinly traded names — options are often unavailable or illiquid
- Check the option chain on the 🎲 Options page first
""",

    "💎 DGI (Dividend Growth Investing)": """
### Dividend Growth Investing
Buy quality businesses that consistently raise dividends. Reinvest. Hold forever.

**Selection criteria:**
- **20+ year** dividend growth streak (Dividend Aristocrat / King)
- Payout ratio **< 60%** (room to grow)
- Free cash flow growing faster than dividend
- Debt/equity **< 1.5**

**Canadian DGI core (you already own RY/TD/BMO — good start):**
- Banks: RY, TD, BMO, BNS, NA, CM
- Utilities: FTS, EMA, AQN, CU
- Energy: ENB, TRP, CNQ, SU
- Telecom: BCE, T, RCI-B
- Pipelines: PPL, KEY

**Entry rule:** buy when yield ≥ 5-year average yield. Use the 🔮 Outlook page to surface.
**Exit rule:** dividend cut. Period. Sell next morning.
""",

    "🚀 Growth at Reasonable Price (GARP)": """
### Growth at Reasonable Price
Buy growing companies trading at fair multiples (not the cheap junk, not the bubbly).

**Selection criteria:**
- Revenue growth **15-30%** (sustainable, not hype)
- Forward P/E **< 1.5× growth rate** (PEG ratio under 1.5)
- Margins expanding YoY
- Insider ownership **> 5%** or no recent insider sells

**Where to look in your portfolio:**
- Use the 🔮 Outlook page → focuses on analyst targets + earnings momentum
- NVDA, MSFT, GOOG, AMZN — the obvious mega-cap GARP candidates
- Smaller: PLTR, CRWD, DDOG, MELI

**Position size:** 3-5% max per name. Trim back to 5% if any balloons past 8%.
""",

    "📊 Value (Buffett-style)": """
### Classic Value Investing
Buy fractional ownership of great businesses at a discount to intrinsic value.

**Filter:**
- P/B **< 1.5** (or in line with peers)
- Trailing P/E **< 15** AND forward P/E < trailing P/E (improving)
- Return on Invested Capital (ROIC) **> 12%**
- Net debt / EBITDA **< 3**
- 10-year FCF growth positive

**Best fishing pools right now:** energy (CNQ already own), Canadian banks (during rate-cut fears), insurance (MFC, SLF).

**Holding period:** measured in years. Sell when:
- Thesis was wrong (admit it, move on)
- Stock has compounded 3-5×, now trading well above intrinsic value
- Better opportunity demands the capital
""",

    "💰 DCA (Dollar-Cost Averaging)": """
### Dollar-Cost Averaging
Buy a fixed dollar amount on a fixed schedule, regardless of price. Removes timing.

**Rules:**
- Pick **2-4 broad ETFs** — e.g., XEQT.TO (all-equity), VFV.TO (S&P 500), XIC.TO (TSX)
- Auto-deploy on the **1st and 15th** of each month
- Never skip a contribution, **never** "wait for the dip"
- Increase contribution by 5% each year

**Why it works:**
- You buy more units when cheap, fewer when expensive — math-favorable
- Removes the emotional dimension entirely
- Average investor returns < S&P because of mistimed entries/exits; DCA fixes this

**Use the 💵 Cash & Plan → DCA Planner** to generate a schedule.
""",

    "🎯 Momentum / Trend-Following": """
### Momentum Investing
Buy what's already going up. Sell when the trend breaks.

**Entry rules:**
- Price **above SMA200** (long-term uptrend confirmed)
- Price **above SMA50** AND SMA50 above SMA200 (golden cross or close)
- Relative strength: outperforming SPY/TSX over last 6-12 months
- 52-week high within last 30 days (not topping)

**Exit rules — pick ONE and stick:**
- **Stop loss:** -8% from entry, OR
- **Trailing stop:** below 50-day MA on weekly close, OR
- **Time-based:** review every 90 days, exit if momentum fades

**Books:** *Quantitative Momentum* (Gray), *Stocks on the Move* (Clenow).
""",
}
