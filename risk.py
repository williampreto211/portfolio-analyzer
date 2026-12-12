"""
Risk metrics — VaR, CVaR, calendar heatmap of returns.
"""
from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import plotly.graph_objects as go

import data as D


def portfolio_daily_returns(period: str = "1y") -> pd.Series:
    """Aggregate daily returns of the current portfolio weighted by value."""
    snap = D.portfolio_snapshot()
    if snap.empty: return pd.Series(dtype=float)
    total = snap["Value CAD"].sum()
    weights = snap.set_index("Ticker")["Value CAD"] / total

    ret_frames = []
    for t, w in weights.items():
        h = D.history(t, period=period)
        if h.empty: continue
        r = h["Close"].pct_change() * w
        ret_frames.append(r)
    if not ret_frames: return pd.Series(dtype=float)
    df = pd.concat(ret_frames, axis=1).fillna(0)
    return df.sum(axis=1)


def value_at_risk(returns: pd.Series, confidence: float = 95, portfolio_value: float = 0) -> dict:
    """Historical + parametric VaR at given confidence level."""
    if returns.empty or returns.std() == 0:
        return {"hist_var_pct": 0, "param_var_pct": 0, "hist_cvar_pct": 0,
                "hist_var_cad": 0, "param_var_cad": 0, "hist_cvar_cad": 0,
                "n_days": 0}
    alpha = (100 - confidence) / 100
    # Historical
    hist_var = float(np.percentile(returns, alpha * 100))
    # Conditional VaR (avg loss beyond VaR)
    hist_cvar = float(returns[returns <= hist_var].mean()) if (returns <= hist_var).any() else hist_var
    # Parametric (normal assumption)
    from scipy import stats
    try:
        z = stats.norm.ppf(alpha)
    except ImportError:
        z = -1.645 if confidence == 95 else -2.326
    param_var = float(returns.mean() + z * returns.std())
    return {
        "hist_var_pct":   hist_var * 100,
        "param_var_pct":  param_var * 100,
        "hist_cvar_pct":  hist_cvar * 100,
        "hist_var_cad":   hist_var * portfolio_value,
        "param_var_cad":  param_var * portfolio_value,
        "hist_cvar_cad":  hist_cvar * portfolio_value,
        "n_days":         len(returns),
        "confidence":     confidence,
    }


def calendar_heatmap_fig(returns: pd.Series, year: int = None) -> go.Figure:
    """GitHub-style calendar heatmap of daily returns."""
    if returns.empty:
        return go.Figure()
    returns = returns.dropna()
    if year:
        returns = returns[returns.index.year == year]
    if returns.empty:
        return go.Figure()

    df = pd.DataFrame({"date": returns.index, "ret": returns.values * 100})
    df["week"]    = df["date"].dt.isocalendar().week
    df["weekday"] = df["date"].dt.weekday  # 0=Mon
    df["month"]   = df["date"].dt.month
    df["day"]     = df["date"].dt.day

    # Build matrix for heatmap
    pivot = df.pivot_table(index="weekday", columns="week", values="ret",
                            aggfunc="mean")
    weekdays = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    pivot = pivot.reindex(range(7))
    pivot.index = weekdays[:len(pivot)]

    custom = df.pivot_table(index="weekday", columns="week", values="date",
                             aggfunc="first").astype(str)

    fig = go.Figure(data=go.Heatmap(
        z=pivot.values, x=pivot.columns, y=pivot.index,
        colorscale=[[0, "#d93025"], [0.5, "#f3f4f6"], [1, "#0f9d58"]],
        zmid=0,
        text=pivot.round(2).values,
        hovertemplate="<b>Week %{x}</b><br>%{y}<br>Return: %{z:.2f}%<extra></extra>",
        showscale=True,
        colorbar=dict(title="%", thickness=10),
    ))
    fig.update_layout(
        title=f"Daily Returns Heatmap{' · ' + str(year) if year else ''}",
        height=240, margin=dict(l=8, r=8, t=40, b=8),
        xaxis=dict(title="Week", showgrid=False),
        yaxis=dict(title="", showgrid=False, autorange="reversed"),
    )
    return fig


def rolling_sharpe(returns: pd.Series, window: int = 30, rf: float = 0.04) -> pd.Series:
    """Rolling Sharpe ratio (annualized)."""
    if returns.empty: return pd.Series(dtype=float)
    excess = returns - rf / 252
    return (excess.rolling(window).mean() / excess.rolling(window).std()) * np.sqrt(252)


def rolling_volatility(returns: pd.Series, window: int = 30) -> pd.Series:
    if returns.empty: return pd.Series(dtype=float)
    return returns.rolling(window).std() * np.sqrt(252) * 100


def beta_to_benchmark(benchmark: str = "^GSPTSE", period: str = "1y") -> float:
    """Portfolio beta to benchmark."""
    rp = portfolio_daily_returns(period)
    bh = D.history(benchmark, period=period)
    if rp.empty or bh.empty: return 0.0
    rb = bh["Close"].pct_change().dropna()
    # Align indices
    aligned = pd.concat([rp, rb], axis=1).dropna()
    if len(aligned) < 30: return 0.0
    cov = aligned.cov().iloc[0, 1]
    var = aligned.iloc[:, 1].var()
    return float(cov / var) if var else 0.0
