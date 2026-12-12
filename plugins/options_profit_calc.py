"""
Options profit calculator — quickly model covered-call vs cash-secured-put
profit/loss diagrams for any holding.
"""
PAGE_NAME     = "🎲 Options Profit Calc"
SIDEBAR_GROUP = "💡 Ideas"


def render():
    import streamlit as st
    import numpy as np
    import plotly.graph_objects as go
    import ui as UI

    UI.hero("Options Profit Calculator",
            "Visualize P/L on covered calls and cash-secured puts at expiry")

    c1, c2, c3 = st.columns(3)
    strategy = c1.radio("Strategy", ["Covered Call", "Cash-Secured Put"], horizontal=True)
    spot     = c2.number_input("Current spot price",  value=100.0, step=1.0)
    strike   = c3.number_input("Strike price",         value=110.0 if strategy == "Covered Call" else 90.0, step=1.0)

    c4, c5, c6 = st.columns(3)
    premium  = c4.number_input("Premium received",     value=2.50, step=0.05)
    days     = c5.number_input("Days to expiry",       value=30, min_value=1)
    contracts = c6.number_input("Contracts",           value=1, min_value=1, step=1)

    # P/L at expiry over range of underlying prices
    shares = contracts * 100
    price_range = np.linspace(spot * 0.7, spot * 1.3, 100)

    if strategy == "Covered Call":
        # Long stock + short call
        # P/L = min(strike, S) - cost + premium
        # Assuming cost basis = spot (current price)
        pl_per_share = np.minimum(strike, price_range) - spot + premium
        max_profit = (strike - spot + premium) * shares
        max_loss   = (-spot + premium) * shares    # if stock goes to 0
        breakeven  = spot - premium
        title = f"Covered Call · {contracts} contract(s) · {shares} shares"
    else:
        # Short put
        # P/L = premium - max(0, strike - S)
        pl_per_share = premium - np.maximum(0, strike - price_range)
        max_profit = premium * shares
        max_loss   = (premium - strike) * shares
        breakeven  = strike - premium
        title = f"Cash-Secured Put · {contracts} contract(s) · ${strike * shares:,.0f} collateral"

    pl_total = pl_per_share * shares

    fig = go.Figure()
    fig.add_trace(go.Scatter(x=price_range, y=pl_total, line=dict(color="#2563eb", width=2.5)))
    fig.add_hline(y=0,         line=dict(color="#888", dash="dash"))
    fig.add_vline(x=spot,      line=dict(color="#0f9d58", dash="dot"), annotation_text=f"Spot ${spot:.0f}")
    fig.add_vline(x=strike,    line=dict(color="#f29900", dash="dot"), annotation_text=f"Strike ${strike:.0f}")
    fig.add_vline(x=breakeven, line=dict(color="#d93025", dash="dot"), annotation_text=f"BE ${breakeven:.2f}")
    fig.update_layout(title=title, height=420, margin=dict(l=0, r=0, t=40, b=0),
                      yaxis_title="P/L at expiry (CAD)", xaxis_title="Underlying price at expiry")
    st.plotly_chart(fig, width="stretch")

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Max Profit",      f"${max_profit:+,.0f}")
    m2.metric("Max Loss",        f"${max_loss:+,.0f}")
    m3.metric("Breakeven",       f"${breakeven:.2f}")
    m4.metric("Annualized yield", f"{(premium/spot)*(365/days)*100:.1f}%",
              help="(premium / spot) × (365 / days)")
