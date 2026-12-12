"""
Quality screener — filters holdings + watchlist by Buffett-style metrics:
  - ROIC (Return on Invested Capital)
  - ROE (Return on Equity)
  - Profit margin
  - Debt/Equity ratio

High-quality businesses tend to outperform over long horizons.
"""
PAGE_NAME     = "💎 Quality Screener"
SIDEBAR_GROUP = "🔬 Research"


def render():
    import streamlit as st
    import pandas as pd
    import data as D
    import ui as UI

    UI.hero("Quality Screener",
            "Buffett-style ROIC / ROE / margin / debt filters across your holdings")

    p = D.load_portfolio()
    wl = D.load_watchlist()
    tickers = sorted([t for t, h in p.items() if h.get("shares", 0) > 0] + wl)

    if not tickers:
        UI.empty_state("💎", "No holdings", "Add positions first.")
        return

    c1, c2, c3, c4 = st.columns(4)
    min_roe    = c1.number_input("Min ROE %",     value=12.0)
    min_margin = c2.number_input("Min Profit %",  value=10.0)
    max_de     = c3.number_input("Max Debt/Eq",   value=2.0)
    min_growth = c4.number_input("Min Rev growth %", value=5.0)

    if st.button("Scan", type="primary"):
        rows = []
        with st.spinner(f"Scanning {len(tickers)} tickers…"):
            for t in tickers:
                info = D.get_info(t)
                roe   = (info.get("returnOnEquity") or 0) * 100
                marg  = (info.get("profitMargins") or 0) * 100
                de    = info.get("debtToEquity") or 0
                rev_g = (info.get("revenueGrowth") or 0) * 100
                # All filters must pass
                passes = (roe >= min_roe and marg >= min_margin
                          and de <= max_de and rev_g >= min_growth)
                rows.append({
                    "Ticker": t, "Pass": "✅" if passes else "",
                    "ROE %":   round(roe, 1),
                    "Margin %": round(marg, 1),
                    "Debt/Eq": round(de, 2),
                    "Rev Growth %": round(rev_g, 1),
                    "P/E": info.get("trailingPE") or 0,
                    "Beta": info.get("beta") or 0,
                })
        df = pd.DataFrame(rows).sort_values("Pass", ascending=False)
        passers = df[df["Pass"] == "✅"]
        st.success(f"**{len(passers)}** of {len(df)} tickers pass quality screen.")
        st.dataframe(df, hide_index=True, width="stretch",
                     column_config={
                         "P/E":          st.column_config.NumberColumn(format="%.1f"),
                         "Beta":         st.column_config.NumberColumn(format="%.2f"),
                         "ROE %":        st.column_config.NumberColumn(format="%.1f%%"),
                         "Margin %":     st.column_config.NumberColumn(format="%.1f%%"),
                         "Rev Growth %": st.column_config.NumberColumn(format="%+.1f%%"),
                         "Debt/Eq":      st.column_config.NumberColumn(format="%.2f"),
                     })
