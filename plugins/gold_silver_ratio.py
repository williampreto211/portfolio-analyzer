"""
Gold/Silver Ratio tracker — a classic indicator for precious-metals investors.
Historical mean ≈ 60-65. Ratio >80 suggests silver is cheap vs gold.
Ratio <50 suggests silver is rich.
"""
PAGE_NAME     = "🥇 Gold/Silver Ratio"
SIDEBAR_GROUP = "📈 Analyze"


def render():
    import streamlit as st
    import yfinance as yf
    import plotly.graph_objects as go
    import ui as UI

    UI.hero("Gold/Silver Ratio",
            "Mean ≈ 60-65 historically. >80 = silver cheap vs gold · <50 = silver rich")

    try:
        gold = yf.Ticker("GC=F").history(period="2y")
        silver = yf.Ticker("SI=F").history(period="2y")
        if gold.empty or silver.empty:
            UI.empty_state("🥇", "No data", "Could not fetch futures data.")
            return
        ratio = gold["Close"] / silver["Close"]
    except Exception as e:
        st.error(f"Error: {e}")
        return

    cur = float(ratio.iloc[-1])
    avg = float(ratio.mean())
    high = float(ratio.max())
    low  = float(ratio.min())

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Current ratio",  f"{cur:.1f}")
    c2.metric("2Y average",     f"{avg:.1f}")
    c3.metric("2Y high",        f"{high:.1f}")
    c4.metric("2Y low",         f"{low:.1f}")

    if cur > 80:
        st.warning("📉 Ratio elevated — historically silver outperforms gold from here.")
    elif cur < 55:
        st.info("📈 Ratio compressed — historically gold tends to catch up.")
    else:
        st.success("✅ Ratio near historical norm.")

    fig = go.Figure()
    fig.add_trace(go.Scatter(x=ratio.index, y=ratio.values, line=dict(color="#f29900", width=2)))
    fig.add_hline(y=avg,  line=dict(color="#888",   dash="dash"), annotation_text=f"Mean {avg:.0f}")
    fig.add_hline(y=80,   line=dict(color="#0f9d58", dash="dot"),  annotation_text="80 (silver cheap)")
    fig.add_hline(y=50,   line=dict(color="#d93025", dash="dot"),  annotation_text="50 (silver rich)")
    fig.update_layout(height=400, margin=dict(l=0, r=0, t=10, b=0),
                      yaxis_title="oz Gold per oz Silver", xaxis_title=None)
    st.plotly_chart(fig, width="stretch")

    st.caption("**How to use:** when ratio is extended (>80), some investors rotate gold → silver. "
               "When compressed (<55), they rotate silver → gold. Mean-reversion play.")
