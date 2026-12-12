"""
Quick currency converter plugin.

Live FX rates for the currencies most relevant to your portfolio.
Useful before making cross-border buys.
"""
PAGE_NAME     = "💱 FX Converter"
SIDEBAR_GROUP = "🛠 Manage"


def render():
    import streamlit as st
    import yfinance as yf
    import ui as UI

    UI.hero("FX Converter", "Live cross-rates for common portfolio currencies")

    PAIRS = {
        "USD→CAD": "CAD=X",
        "CAD→USD": "CADUSD=X",
        "EUR→CAD": "EURCAD=X",
        "GBP→CAD": "GBPCAD=X",
        "JPY→CAD": "JPYCAD=X",
        "AUD→CAD": "AUDCAD=X",
        "BTC→CAD": "BTC-CAD",
        "ETH→CAD": "ETH-CAD",
    }

    rates = {}
    for label, ticker in PAIRS.items():
        try:
            r = yf.Ticker(ticker).history(period="1d")
            if not r.empty:
                rates[label] = float(r["Close"].iloc[-1])
        except Exception:
            continue

    c1, c2, c3 = st.columns([1, 1, 2])
    amount = c1.number_input("Amount", min_value=0.0, value=1000.0, step=100.0)
    from_ccy = c2.selectbox("From", list(PAIRS.keys()))
    if from_ccy in rates:
        converted = amount * rates[from_ccy]
        c3.metric(f"= {from_ccy.split('→')[1]}", f"{converted:,.2f}",
                  help=f"Rate: {rates[from_ccy]:.4f}")

    st.divider()
    st.subheader("Live FX Table")
    import pandas as pd
    df = pd.DataFrame([{"Pair": k, "Rate": v} for k, v in rates.items()])
    st.dataframe(df, hide_index=True, width="stretch",
                 column_config={"Rate": st.column_config.NumberColumn(format="%.4f")})
