"""
Embedded lessons on reading candle charts.
"""

CANDLE_BASICS = """
### Anatomy of a Candle

Every candle compresses **four prices** for the period (1 day, 1 hour, etc.) into one shape:

- **Open** — first trade of the period
- **Close** — last trade of the period
- **High** — peak price
- **Low** — bottom price

The thick part is the **body** (open → close).
The thin lines above/below are **wicks** (or "shadows") — the high and low.

| Color | Meaning |
|---|---|
| 🟢 Green | Close > Open — buyers won the period |
| 🔴 Red   | Close < Open — sellers won the period |

**Wick length tells a story:**
A long lower wick = price dropped, then buyers stepped in and pushed it back up. That's rejection of lower prices — bullish.
A long upper wick = price spiked, then sellers slammed it back down. Bearish.
"""

TOPS_AND_BOTTOMS = """
### Spotting Tops & Bottoms

**Tops** (where to consider selling / trimming):
- Price within 3% of 52-week high
- RSI above 70 (overbought)
- **Shooting Star** or **Bearish Engulfing** appearing
- Volume rising on red days, falling on green days (distribution)
- Failed breakout — price pokes above resistance then closes back below

**Bottoms** (where to consider buying):
- Price within 5% of 52-week low
- RSI below 30 (oversold)
- **Hammer** or **Bullish Engulfing** appearing
- **Morning Star** (three-candle reversal)
- Volume spike on a green reversal day (accumulation)
- Higher low on the chart after a downtrend

⚠️ One signal alone is rarely enough. Look for **2-3 confirming clues** stacked together.
"""

KEY_PATTERNS = """
### Top Patterns to Know

#### 🟢 Bullish Reversals (look for at bottoms)

**Hammer** — small body at top, long lower wick. Buyers reject lower prices.

**Bullish Engulfing** — a big green candle that fully covers the previous red candle's body. Strong momentum shift.

**Morning Star** — three candles: big red → small indecision → big green. The classic bottom signal.

#### 🔴 Bearish Reversals (look for at tops)

**Shooting Star** — small body at bottom, long upper wick. Sellers reject higher prices.

**Bearish Engulfing** — a big red candle that fully covers the previous green candle's body. Strong momentum shift down.

**Evening Star** — three candles: big green → small indecision → big red. The classic top signal.

#### ⚪ Indecision

**Doji** — open ≈ close, tiny body. Neither side won. Often precedes a reversal *if* it appears at the end of a strong trend.
"""

VOLUME_LESSON = """
### Reading Volume

Volume is the **fuel** of a move. A price move on heavy volume is far more credible than the same move on low volume.

- **Breakout + volume spike** = real breakout
- **Breakout + low volume** = suspect, often fails
- **Up day + declining volume** = trend losing steam
- **Down day + huge volume** = capitulation (often near a bottom)

Rule of thumb: a volume bar **2.5× the 20-day average** is institutional interest.
The chart overlay tags these as **Volume Spike** patterns.
"""

TREND_LESSON = """
### Trend & Moving Averages

A simple moving average (SMA) shows the *average closing price* over N days.

- **SMA20** — short-term trend (≈1 month)
- **SMA50** — medium-term trend (≈2.5 months)
- **SMA200** — long-term trend (≈10 months)

**Trend states to watch:**

| Setup | Meaning |
|---|---|
| Price > SMA50 > SMA200 | Healthy uptrend |
| Price < SMA50 < SMA200 | Healthy downtrend — don't fight it |
| SMA50 crossing **above** SMA200 | "Golden Cross" — bullish for long-term |
| SMA50 crossing **below** SMA200 | "Death Cross" — bearish |
| Price pulling back to SMA50 in an uptrend | Common buying opportunity |

The dashed lines on the chart show these moving averages — color-coded.
"""

RISK_MANAGEMENT = """
### Risk Management (the part that actually makes you money)

**Position sizing**
- Single stock max: **5%** of portfolio for stable names, **3%** for small caps
- Sector max: **30%** — over that you're concentrated regardless of how many names
- Below $100k: keep total positions to **10-20** — over-diversification just adds friction

**Use stops**
Set a stop-loss when you buy. Common rules:
- **-8% from entry** for trades
- **-20% from entry** for investments
- Below the most recent swing low

**Take profits**
- **Trim winners** when one position grows >2× your average position size
- Re-deploy into laggards or new opportunities
- Letting one name balloon to 25% of portfolio means you've outsourced your destiny to one company

**The 2% rule**
Never risk more than 2% of total portfolio on a single trade idea. With $56k, that's $1,120 of risk max per position. If you buy at $50 with a $42 stop ($8 of risk per share), max shares = $1,120 / $8 = 140 shares.
"""

LESSONS = {
    "Anatomy of a Candle":         CANDLE_BASICS,
    "Spotting Tops & Bottoms":     TOPS_AND_BOTTOMS,
    "Key Patterns":                KEY_PATTERNS,
    "Reading Volume":              VOLUME_LESSON,
    "Trend & Moving Averages":     TREND_LESSON,
    "Risk Management":             RISK_MANAGEMENT,
}

QUICK_HINTS = [
    "🟢 **Green body** = close above open (buyers won). 🔴 Red = sellers won.",
    "📏 **Long wick** = rejection. Long lower wick is bullish, long upper wick is bearish.",
    "🔄 **Engulfing patterns** are stronger than single-candle signals.",
    "📊 **Always check volume** — a move on low volume is fragile.",
    "📈 **SMA50 > SMA200** = healthy uptrend; the reverse is a downtrend.",
    "🎯 **RSI > 70** = overbought (caution). **RSI < 30** = oversold (look for reversal).",
    "🏔 Within **3% of 52w high** + bearish pattern = top warning.",
    "🏞 Within **5% of 52w low** + bullish pattern = bottom opportunity.",
]
