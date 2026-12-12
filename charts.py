"""
Interactive candle chart renderer. Plotly figures with toggleable overlays
and pattern annotations.
"""
from __future__ import annotations

from typing import Optional

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

import data as D
import patterns as PAT
import signals as SIG


# ─── Overlay computations ─────────────────────────────────────────────────────
def bollinger(close: pd.Series, period: int = 20, n_std: float = 2.0):
    mid = close.rolling(period).mean()
    sd  = close.rolling(period).std()
    return mid - n_std * sd, mid, mid + n_std * sd


def build_chart(
    ticker: str,
    period: str = "6mo",
    interval: str = "1d",
    show_sma20: bool = True,
    show_sma50: bool = True,
    show_sma200: bool = True,
    show_bb: bool = False,
    show_volume: bool = True,
    show_rsi: bool = True,
    show_patterns: bool = True,
    show_targets: bool = True,
    show_avg_cost: bool = True,
) -> Optional[go.Figure]:
    hist = D.history(ticker, period=period, interval=interval)
    if hist.empty or len(hist) < 5:
        return None

    rows = 1 + int(show_volume) + int(show_rsi)
    row_heights = [0.65] + ([0.15] if show_volume else []) + ([0.20] if show_rsi else [])

    fig = make_subplots(
        rows=rows, cols=1, shared_xaxes=True, vertical_spacing=0.03,
        row_heights=row_heights,
        specs=[[{"type": "candlestick"}]] + [[{"type": "bar"}]] * (rows - 1),
    )

    # Candle
    fig.add_trace(go.Candlestick(
        x=hist.index, open=hist["Open"], high=hist["High"],
        low=hist["Low"], close=hist["Close"],
        increasing_line_color="#0f9d58", decreasing_line_color="#d93025",
        name="OHLC",
    ), row=1, col=1)

    close = hist["Close"]

    # SMAs
    if show_sma20 and len(close) >= 20:
        fig.add_trace(go.Scatter(x=hist.index, y=close.rolling(20).mean(),
            line=dict(width=1.2, color="#fbbc04"), name="SMA20"), row=1, col=1)
    if show_sma50 and len(close) >= 50:
        fig.add_trace(go.Scatter(x=hist.index, y=close.rolling(50).mean(),
            line=dict(width=1.2, color="#4285f4"), name="SMA50"), row=1, col=1)
    if show_sma200 and len(close) >= 200:
        fig.add_trace(go.Scatter(x=hist.index, y=close.rolling(200).mean(),
            line=dict(width=1.2, color="#a142f4"), name="SMA200"), row=1, col=1)

    # Bollinger
    if show_bb and len(close) >= 20:
        lo, mid, hi = bollinger(close)
        fig.add_trace(go.Scatter(x=hist.index, y=hi, line=dict(width=0.8, color="#888"),
                                 name="BB Upper"), row=1, col=1)
        fig.add_trace(go.Scatter(x=hist.index, y=lo, line=dict(width=0.8, color="#888"),
                                 fill="tonexty", fillcolor="rgba(150,150,150,0.08)",
                                 name="BB Lower"), row=1, col=1)

    # Targets / avg cost
    portfolio = D.load_portfolio()
    targets   = SIG.load_targets()

    if show_avg_cost and ticker in portfolio and portfolio[ticker].get("shares", 0) > 0:
        ac = portfolio[ticker]["avg_cost"]
        fig.add_hline(y=ac, line=dict(color="#999", dash="dot"),
                      annotation_text=f"Avg cost ${ac:.2f}",
                      annotation_position="right", row=1, col=1)

    if show_targets and ticker in targets:
        t = targets[ticker]
        if t.get("entry"):
            fig.add_hline(y=float(t["entry"]), line=dict(color="#0f9d58", dash="dash"),
                          annotation_text=f"BUY ≤ ${float(t['entry']):.2f}",
                          annotation_position="right", row=1, col=1)
        if t.get("sell"):
            fig.add_hline(y=float(t["sell"]), line=dict(color="#d93025", dash="dash"),
                          annotation_text=f"SELL ≥ ${float(t['sell']):.2f}",
                          annotation_position="right", row=1, col=1)
        if t.get("stop"):
            fig.add_hline(y=float(t["stop"]), line=dict(color="#9c27b0", dash="dot"),
                          annotation_text=f"STOP ≤ ${float(t['stop']):.2f}",
                          annotation_position="right", row=1, col=1)

    # Support / resistance bands
    s, r = PAT.support_resistance(hist, lookback=min(60, len(hist)))
    if s and r:
        fig.add_hline(y=r, line=dict(color="#d93025", width=0.5, dash="dot"),
                      annotation_text=f"Resistance ${r:.2f}",
                      annotation_position="left", row=1, col=1)
        fig.add_hline(y=s, line=dict(color="#0f9d58", width=0.5, dash="dot"),
                      annotation_text=f"Support ${s:.2f}",
                      annotation_position="left", row=1, col=1)

    # Pattern annotations on the last bar
    if show_patterns:
        pats = PAT.detect_all(hist)
        for i, p in enumerate(pats):
            emoji = "🟢" if p.direction > 0 else ("🔴" if p.direction < 0 else "⚪")
            fig.add_annotation(
                x=hist.index[-1], y=hist["High"].iloc[-1] * (1.02 + i * 0.025),
                text=f"{emoji} {p.name}", showarrow=True, arrowhead=2,
                ax=0, ay=-30 - i * 25, font=dict(size=11),
                bgcolor="rgba(255,255,255,0.85)", bordercolor="#444", borderwidth=1,
                row=1, col=1,
            )

    # Volume
    row_idx = 2
    if show_volume and "Volume" in hist:
        colors = ["#0f9d58" if c >= o else "#d93025"
                  for c, o in zip(hist["Close"], hist["Open"])]
        fig.add_trace(go.Bar(x=hist.index, y=hist["Volume"], marker_color=colors,
                             name="Volume", showlegend=False),
                      row=row_idx, col=1)
        row_idx += 1

    # RSI
    if show_rsi and len(close) >= 14:
        r_vals = SIG.rsi(close)
        fig.add_trace(go.Scatter(x=hist.index, y=r_vals, line=dict(color="#9c27b0", width=1.5),
                                 name="RSI", showlegend=False), row=row_idx, col=1)
        fig.add_hline(y=70, line=dict(color="#d93025", width=0.5, dash="dot"), row=row_idx, col=1)
        fig.add_hline(y=30, line=dict(color="#0f9d58", width=0.5, dash="dot"), row=row_idx, col=1)
        fig.update_yaxes(range=[0, 100], row=row_idx, col=1, title_text="RSI")

    # Layout
    fig.update_layout(
        height=720, margin=dict(l=20, r=60, t=30, b=20),
        xaxis_rangeslider_visible=False,
        hovermode="x unified", template="plotly_white",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )
    fig.update_xaxes(showgrid=True, gridcolor="rgba(0,0,0,0.05)")
    fig.update_yaxes(showgrid=True, gridcolor="rgba(0,0,0,0.05)")
    return fig
