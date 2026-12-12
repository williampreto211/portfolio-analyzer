"""
All-Time-High tracker plugin.

Tracks the highest price each holding has hit since you bought it,
and shows how much you're down from that personal ATH.
Useful for setting trailing stops.
"""
PAGE_NAME     = "📈 Personal ATH Tracker"
SIDEBAR_GROUP = "📈 Analyze"


def render():
    import streamlit as st
    import pandas as pd
    import data as D
    import ui as UI

    UI.hero("Personal ATH Tracker",
            "How far each holding has dropped from its highest price since you bought it")

    snap = D.portfolio_snapshot()
    if snap.empty:
        UI.empty_state("📈", "No holdings", "Add positions first.")
        return

    rows = []
    with st.spinner("Computing personal ATHs…"):
        for _, h in snap.iterrows():
            ticker = h["Ticker"]
            try:
                hist = D.history(ticker, period="2y")
                if hist.empty: continue
                ath_2y = float(hist["High"].max())
                ath_date = hist["High"].idxmax().strftime("%Y-%m-%d")
                price = h["Price"]
                from_ath_pct = (price / ath_2y - 1) * 100
                rows.append({
                    "Ticker": ticker,
                    "Current": round(price, 2),
                    "2Y ATH": round(ath_2y, 2),
                    "ATH Date": ath_date,
                    "From ATH %": round(from_ath_pct, 2),
                    "Trailing Stop Suggest (5%)": round(ath_2y * 0.95, 2),
                    "Position Value": round(h["Value CAD"], 0),
                })
            except Exception:
                continue
    if not rows:
        UI.empty_state("📈", "No data", "Could not pull histories.")
        return

    df = pd.DataFrame(rows).sort_values("From ATH %")
    st.dataframe(df, hide_index=True, width="stretch",
                 column_config={
                     "Current":   st.column_config.NumberColumn(format="$%.2f"),
                     "2Y ATH":    st.column_config.NumberColumn(format="$%.2f"),
                     "From ATH %": st.column_config.NumberColumn(format="%+.2f%%"),
                     "Trailing Stop Suggest (5%)": st.column_config.NumberColumn(format="$%.2f"),
                     "Position Value": st.column_config.NumberColumn(format="$%,.0f"),
                 })

    near_ath = df[df["From ATH %"] > -5]
    if not near_ath.empty:
        st.info(f"🚨 {len(near_ath)} position(s) within 5% of 2-year ATH — consider trailing stops.")
