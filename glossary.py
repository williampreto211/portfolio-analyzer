"""
Investing glossary — searchable terms reference.
"""

GLOSSARY = {
    "AISC": "All-In Sustaining Cost. What it costs a miner to produce one ounce of metal, all-in (mining, refining, sustaining capex, G&A). Compare to spot price to see margin.",
    "Beta": "Sensitivity to market moves. Beta of 1 = moves with market. >1 = amplified. <1 = dampened. Negative beta = inverse.",
    "Bid-Ask Spread": "Difference between buy and sell quotes. Wider spread = less liquidity = more friction.",
    "Bollinger Bands": "Volatility bands plotted 2 standard deviations above/below a 20-day MA. Price hugging upper band = overextended; lower band = oversold.",
    "CAGR": "Compound Annual Growth Rate. Smoothed annualized return. CAGR of 10% over 5 years means it averaged 10%/yr compounded.",
    "Call Option": "Right (not obligation) to BUY 100 shares at strike price by expiration. Used for upside speculation or covered calls.",
    "Capitulation": "Forced selling at any price by exhausted/scared holders. Often marks a market bottom.",
    "CDR": "Canadian Depositary Receipt. Traded on Cboe Canada (.NE suffix). Represents fractional ownership of US stocks in CAD with built-in FX hedging.",
    "Covered Call": "Sell a call against shares you own. Collect premium; capped upside, no downside protection.",
    "CVaR": "Conditional Value at Risk (Expected Shortfall). Average loss in scenarios worse than VaR. More conservative than VaR.",
    "Day Trading": "Buying and selling same day. Wealthsimple doesn't enable margin/PDT, so this is hard. Statistically a losing game for retail.",
    "Dividend Yield": "Annual dividend / current price. 4% yield = $4 div on $100 stock.",
    "Doji": "Candle with open ≈ close (tiny body). Indecision. Reversal signal at end of strong trend.",
    "DRIP": "Dividend Reinvestment Plan. Dividends auto-buy more shares. Compounds nicely; tax-inefficient in non-registered.",
    "EBITDA": "Earnings Before Interest, Taxes, Depreciation, Amortization. Operating cash flow proxy.",
    "Engulfing": "Two-candle pattern where one fully covers the prior body. Bullish engulfing at bottom = strong reversal up.",
    "FCF": "Free Cash Flow. Operating cash flow − capex. The 'real' profit number. Use FCF/share growth.",
    "FHSA": "First Home Savings Account (Canada). $8k/year, $40k lifetime. Deductible going in + tax-free coming out — best of TFSA and RRSP combined.",
    "FIFO": "First-In-First-Out. CRA default tax-lot accounting method.",
    "Forward P/E": "P/E using next 12 months' expected earnings. < trailing P/E means earnings expansion expected.",
    "GAAP": "Generally Accepted Accounting Principles. Standardized reporting standards.",
    "Golden Cross": "50-day MA crossing above 200-day MA. Bullish long-term signal.",
    "HHI": "Herfindahl-Hirschman Index. Sum of squared weights. > 0.25 = highly concentrated; < 0.10 = diversified.",
    "Implied Volatility (IV)": "Market's expectation of future price swings, derived from option prices. High IV = expensive options.",
    "Insider Buying": "Officers/directors buying their own stock with personal money. Strong signal — they know more than us.",
    "Limit Order": "Buy/sell at a specific price or better. Doesn't execute if market doesn't reach price. Use this, not market orders.",
    "MACD": "Moving Average Convergence Divergence. Trend-following momentum indicator. Signal line crossover = entry/exit.",
    "Margin": "Borrowed money to invest. Amplifies gains AND losses. Wealthsimple doesn't offer this on Trade (only Premium).",
    "Market Cap": "Shares outstanding × price. Mega ($200B+), Large ($10-200B), Mid ($2-10B), Small ($300M-2B), Micro ($50-300M), Nano (<$50M).",
    "NAV": "Net Asset Value. For ETFs, total holdings value / shares outstanding. For miners, projected value of reserves.",
    "OTM/ATM/ITM": "Out-of-The-Money / At-The-Money / In-The-Money — for options, relative to current stock price.",
    "P/B": "Price-to-Book. Stock price / book value per share. <1 = trading below accounting net worth.",
    "P/E Ratio": "Price-to-Earnings. Lower = cheaper. Compare within sector. Tech 25-40 normal; banks 10-15 normal.",
    "PEG": "Price/Earnings to Growth. P/E divided by growth rate. <1 = potentially undervalued for growth.",
    "Pump and Dump": "Coordinated hyping of a low-volume stock then selling into the volume. Common in TSXV penny stocks.",
    "Put Option": "Right (not obligation) to SELL 100 shares at strike by expiration. Bearish bet or insurance on holdings.",
    "Quantitative Easing (QE)": "Central bank buying bonds to inject liquidity. Usually bullish for risk assets.",
    "RRSP": "Registered Retirement Savings Plan. Tax-deferred. Contribute to lower current tax bill; pay tax on withdrawal.",
    "RSI": "Relative Strength Index. 0-100. >70 = overbought, <30 = oversold. Mean-reversion signal.",
    "SMA": "Simple Moving Average. Average closing price over N days. Trend indicator.",
    "Sharpe Ratio": "Return per unit of risk. (Return − Risk-Free) / StDev. >1 = good, >2 = great, >3 = exceptional.",
    "Short Interest": "% of float sold short. High short interest = bearish bet OR squeeze setup if shorts get caught.",
    "Spread": "See Bid-Ask Spread.",
    "Stop-Loss": "Auto-sell order if price drops to set level. Limits downside but can trigger on noise. Use mental stops or trailing stops.",
    "Superficial Loss (CRA)": "Sell at loss + buy back same security within 30 days = loss disallowed. Switch to a different ETF/security.",
    "Swing Trading": "Hold for days to weeks targeting medium-term moves. Between day trading and investing.",
    "TFSA": "Tax-Free Savings Account. Lifetime $7k+/year (since age 18 since 2009). Growth + withdrawals tax-free.",
    "Trailing Stop": "Stop-loss that follows price up. Locks in gains while letting winners run.",
    "VaR": "Value at Risk. Max likely loss at given confidence over given timeframe. 'I won't lose more than $X 95% of the time over 1 day.'",
    "Volume Spike": "Today's volume >> average. Often confirms a real move (vs noise).",
    "Wash Trading": "Same person buys and sells to fake volume. Illegal. Common in crypto.",
    "Watchlist": "Tickers you follow but don't own. Use it instead of impulse-buying.",
    "Wheel Strategy": "Sell CSP → assigned → sell CC → called away → repeat. Income from premium on names you don't mind owning.",
    "Yield Curve": "Bond yields plotted by maturity. Inverted (short > long) = recession signal historically.",
}


def search(query: str) -> dict:
    """Case-insensitive substring search."""
    q = query.lower().strip()
    if not q: return GLOSSARY
    return {
        k: v for k, v in GLOSSARY.items()
        if q in k.lower() or q in v.lower()
    }
