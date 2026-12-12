"""
Plotly theme — matches the design system in app.py CSS.
Import and call `apply()` once at startup.
"""
from __future__ import annotations

import plotly.graph_objects as go
import plotly.io as pio

PALETTE = [
    "#2563eb", "#0f9d58", "#f29900", "#d93025", "#a142f4",
    "#06b6d4", "#ec4899", "#84cc16", "#f97316", "#6366f1",
]


def apply():
    """Register a custom plotly template + make it default."""
    tpl = go.layout.Template()
    tpl.layout = go.Layout(
        font=dict(
            family="-apple-system, BlinkMacSystemFont, 'SF Pro Text', "
                   "'Segoe UI', Roboto, sans-serif",
            size=12, color="#1a1d23",
        ),
        colorway=PALETTE,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=8, r=8, t=24, b=8),
        xaxis=dict(
            showgrid=True, gridcolor="rgba(0,0,0,0.06)",
            zerolinecolor="rgba(0,0,0,0.10)", zerolinewidth=1,
            ticklen=0, tickcolor="#8a90a0",
        ),
        yaxis=dict(
            showgrid=True, gridcolor="rgba(0,0,0,0.06)",
            zerolinecolor="rgba(0,0,0,0.10)", zerolinewidth=1,
            ticklen=0, tickcolor="#8a90a0",
        ),
        hoverlabel=dict(
            bgcolor="rgba(26, 31, 42, 0.95)", bordercolor="rgba(255,255,255,0.2)",
            font=dict(color="white", size=12),
        ),
        legend=dict(
            orientation="h", yanchor="bottom", y=1.02,
            xanchor="right", x=1, bgcolor="rgba(0,0,0,0)",
            bordercolor="rgba(0,0,0,0)",
        ),
        title=dict(font=dict(size=14, color="#1a1d23")),
        coloraxis=dict(
            colorbar=dict(thickness=10, len=0.75, outlinewidth=0,
                          tickfont=dict(size=10, color="#525866"))
        ),
    )
    pio.templates["portfolio"] = tpl
    pio.templates.default = "portfolio"


# Standard color helpers
GREEN  = "#0f9d58"
RED    = "#d93025"
AMBER  = "#f29900"
PRIMARY = "#2563eb"
MUTED  = "#8a90a0"

def color_for(v: float) -> str:
    """Color a number — green if positive, red if negative, muted if zero."""
    if v is None or v == 0: return MUTED
    return GREEN if v > 0 else RED

# Diverging colorscale for gain%, sector heatmaps
DIVERGING = [[0, RED], [0.5, "#f3f4f6"], [1, GREEN]]


# ─── Theme palettes ──────────────────────────────────────────────────────────
THEMES = {
    "Default Blue": {
        "primary": "#2563eb", "primary_soft": "rgba(37, 99, 235, 0.08)",
        "green": "#0f9d58", "red": "#d93025", "amber": "#f29900",
        "brief_grad": "linear-gradient(135deg, #1e40af 0%, #2563eb 60%, #3b82f6 100%)",
    },
    "Forest Green": {
        "primary": "#059669", "primary_soft": "rgba(5, 150, 105, 0.10)",
        "green": "#10b981", "red": "#dc2626", "amber": "#d97706",
        "brief_grad": "linear-gradient(135deg, #064e3b 0%, #047857 60%, #10b981 100%)",
    },
    "Sunset Orange": {
        "primary": "#ea580c", "primary_soft": "rgba(234, 88, 12, 0.10)",
        "green": "#16a34a", "red": "#dc2626", "amber": "#f59e0b",
        "brief_grad": "linear-gradient(135deg, #7c2d12 0%, #c2410c 60%, #f97316 100%)",
    },
    "Crimson": {
        "primary": "#be123c", "primary_soft": "rgba(190, 18, 60, 0.10)",
        "green": "#15803d", "red": "#dc2626", "amber": "#ca8a04",
        "brief_grad": "linear-gradient(135deg, #4c0519 0%, #9f1239 60%, #e11d48 100%)",
    },
    "Monochrome": {
        "primary": "#374151", "primary_soft": "rgba(55, 65, 81, 0.10)",
        "green": "#525866", "red": "#1a1d23", "amber": "#6b7280",
        "brief_grad": "linear-gradient(135deg, #111827 0%, #374151 60%, #6b7280 100%)",
    },
    "Cyber Purple": {
        "primary": "#7c3aed", "primary_soft": "rgba(124, 58, 237, 0.12)",
        "green": "#10b981", "red": "#f43f5e", "amber": "#fbbf24",
        "brief_grad": "linear-gradient(135deg, #4c1d95 0%, #7c3aed 60%, #a78bfa 100%)",
    },
}


def theme_override_css(theme_name: str) -> str:
    """Generate CSS that overrides the design system variables for a chosen theme."""
    t = THEMES.get(theme_name)
    if not t: return ""
    return f"""
    <style>
        :root {{
            --primary: {t['primary']} !important;
            --primary-soft: {t['primary_soft']} !important;
            --green: {t['green']} !important;
            --red: {t['red']} !important;
            --amber: {t['amber']} !important;
        }}
        .brief {{ background: {t['brief_grad']} !important; }}
        .pill-info {{ background: {t['primary_soft']} !important; color: {t['primary']} !important; }}
        .pill-good {{ background: {t['green']}22 !important; color: {t['green']} !important; }}
        .pill-bad  {{ background: {t['red']}22 !important;   color: {t['red']} !important; }}
        .pill-warn {{ background: {t['amber']}22 !important; color: {t['amber']} !important; }}
        .empty-action {{ color: {t['primary']} !important; }}
        .empty-action code {{ background: {t['primary_soft']} !important; }}
    </style>
    """
