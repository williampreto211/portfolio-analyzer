"""
Example plugin — copy this file, rename it (no underscore prefix), customize.

To activate: rename `_example.py` → `my_plugin.py` and restart the dashboard.
The page will appear in the sidebar automatically under the chosen group.
"""

PAGE_NAME     = "🧩 Example Plugin"
SIDEBAR_GROUP = "💡 Ideas"     # any existing group, or omit for "🧩 Plugins"


def render():
    """Called by app.py when this plugin's page is selected."""
    import streamlit as st
    import data as D

    st.title("🧩 Example Plugin")
    st.caption("This plugin demonstrates the plugin system. Edit plugins/_example.py to see how.")

    snap = D.portfolio_snapshot()
    if not snap.empty:
        st.subheader("Your top holding")
        top = snap.nlargest(1, "Value CAD").iloc[0]
        st.metric(top["Ticker"], f"${top['Value CAD']:,.0f}", f"{top['Gain %']:+.1f}%")

    st.markdown("""
    **To create your own plugin:**
    1. Copy this file → `plugins/your_plugin.py` (no leading underscore)
    2. Edit `PAGE_NAME` and the `render()` function
    3. Restart the dashboard — your plugin appears in the sidebar
    """)
