"""
Reusable UI components + formatters for consistent look-and-feel.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

import streamlit as st

# ─── Recents (session-state) ─────────────────────────────────────────────────
def add_recent(ticker: str, max_items: int = 8):
    if "recents" not in st.session_state:
        st.session_state["recents"] = []
    r = st.session_state["recents"]
    if ticker in r: r.remove(ticker)
    r.insert(0, ticker)
    st.session_state["recents"] = r[:max_items]


def get_recents() -> list[str]:
    return st.session_state.get("recents", [])


def toast(msg: str, icon: str = "✅"):
    """Wrapper for st.toast with consistent style."""
    try:
        st.toast(msg, icon=icon)
    except Exception:
        st.success(msg)


def lan_ip() -> str:
    """Return the Mac's LAN IPv4 address (best-effort)."""
    import socket
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def skeleton_lines(n: int = 3, height: int = 14):
    """Render shimmer placeholder lines while data loads."""
    lines = "".join(
        f'<div class="skeleton" style="height:{height}px; '
        f'width:{60 + (i*17) % 40}%; margin:8px 0;"></div>'
        for i in range(n)
    )
    st.markdown(lines, unsafe_allow_html=True)


def skeleton_cards(n: int = 3):
    """Card-style skeleton — mimics the action list cards."""
    cards = ""
    for _ in range(n):
        cards += (
            '<div style="border:1px solid var(--border); border-radius:12px; '
            'padding:14px 18px; margin:8px 0; background:var(--bg-card);">'
            '<div class="skeleton" style="height:18px; width:40%; margin-bottom:10px;"></div>'
            '<div class="skeleton" style="height:12px; width:75%;"></div>'
            '<div class="skeleton" style="height:12px; width:55%; margin-top:4px;"></div>'
            '</div>'
        )
    st.markdown(cards, unsafe_allow_html=True)


class safe:
    """Context manager — catches exceptions in a page block & shows a friendly message.

    Usage:
        with UI.safe("Loading options chain"):
            risky_call()
    """
    def __init__(self, what: str):
        self.what = what

    def __enter__(self): return self

    def __exit__(self, exc_type, exc, tb):
        if exc is None: return False
        # Don't swallow Streamlit's own flow-control exceptions
        if exc_type and exc_type.__name__ in ("StopException", "RerunException"):
            return False
        msg = str(exc)[:200]
        st.error(f"⚠️ **{self.what} failed** — {msg}")
        st.caption("This is usually a yfinance hiccup or missing data. Try refreshing or pick another ticker.")
        return True   # suppress


def qr_svg(text: str, size: int = 180) -> str:
    """Generate inline SVG QR code."""
    try:
        import qrcode
        import qrcode.image.svg
        factory = qrcode.image.svg.SvgImage
        img = qrcode.make(text, box_size=10, border=2, image_factory=factory)
        import io
        buf = io.BytesIO()
        img.save(buf)
        svg = buf.getvalue().decode()
        # Force size via style
        svg = svg.replace("<svg ", f'<svg style="width:{size}px;height:{size}px;" ')
        return svg
    except Exception:
        return f"<code>{text}</code>"


# ─── Formatters ───────────────────────────────────────────────────────────────
def money(v, ccy: str = "CAD", decimals: int = 0, show_ccy: bool = False) -> str:
    if v is None: return "—"
    try:
        s = f"${float(v):,.{decimals}f}"
        return f"{s} {ccy}" if show_ccy else s
    except (ValueError, TypeError):
        return "—"

def pct(v, decimals: int = 2, signed: bool = True) -> str:
    if v is None: return "—"
    try:
        sign = "+" if signed else ""
        return f"{float(v):{sign},.{decimals}f}%"
    except (ValueError, TypeError):
        return "—"

def signed_money(v, decimals: int = 2) -> str:
    if v is None: return "—"
    try:
        return f"${float(v):+,.{decimals}f}"
    except (ValueError, TypeError):
        return "—"

def color_for(v: float) -> str:
    if v is None or v == 0: return "var(--text-muted)"
    return "var(--green)" if v > 0 else "var(--red)"


# ─── Components ───────────────────────────────────────────────────────────────
def hero(title: str, subtitle: Optional[str] = None,
         right: Optional[str] = None):
    """Page hero header with optional right-side stat."""
    cols = st.columns([4, 1]) if right else [st.container()]
    with cols[0]:
        st.markdown(f'<div class="hero"><h1>{title}</h1>'
                    + (f'<p class="hero-sub">{subtitle}</p>' if subtitle else '')
                    + '</div>', unsafe_allow_html=True)
    if right:
        with cols[1]:
            st.markdown(f'<div class="hero-right">{right}</div>',
                         unsafe_allow_html=True)


def empty_state(emoji: str, title: str, body: str,
                action_label: Optional[str] = None,
                action_target: Optional[str] = None):
    """Friendly empty state instead of plain 'no data'."""
    action_html = ""
    if action_label:
        action_html = (
            f'<div class="empty-action">→ {action_label}'
            + (f' <code>{action_target}</code>' if action_target else "")
            + '</div>'
        )
    st.markdown(
        f'<div class="empty">'
        f'<div class="empty-emoji">{emoji}</div>'
        f'<div class="empty-title">{title}</div>'
        f'<div class="empty-body">{body}</div>'
        f'{action_html}'
        f'</div>',
        unsafe_allow_html=True,
    )


def pill(text: str, kind: str = "neutral"):
    """Inline status pill. kind: good / warn / bad / neutral / info"""
    return f'<span class="pill pill-{kind}">{text}</span>'


def section(title: str, caption: Optional[str] = None, anchor: Optional[str] = None):
    """Consistent section header."""
    aid = f' id="{anchor}"' if anchor else ""
    cap = f'<p class="section-caption">{caption}</p>' if caption else ""
    st.markdown(f'<div class="section-header"{aid}>'
                f'<h3>{title}</h3>{cap}</div>',
                unsafe_allow_html=True)


def metric_tile(label: str, value: str, delta: Optional[str] = None,
                kind: str = "neutral", help: Optional[str] = None):
    """Polished metric tile (matches Streamlit st.metric API but prettier)."""
    delta_html = ""
    if delta:
        delta_html = f'<div class="tile-delta tile-{kind}">{delta}</div>'
    help_html = f' title="{help}"' if help else ""
    st.markdown(
        f'<div class="tile"{help_html}>'
        f'<div class="tile-label">{label}</div>'
        f'<div class="tile-value">{value}</div>'
        f'{delta_html}'
        f'</div>',
        unsafe_allow_html=True,
    )


def sparkline(values: list[float], height: int = 30, color: str = "#1f77b4") -> str:
    """Tiny inline SVG sparkline."""
    if not values or len(values) < 2: return ""
    w, h = 100, height
    lo, hi = min(values), max(values)
    rng = hi - lo if hi != lo else 1
    pts = " ".join(
        f"{i * w / (len(values)-1):.1f},{h - (v - lo) / rng * h:.1f}"
        for i, v in enumerate(values)
    )
    return (
        f'<svg viewBox="0 0 {w} {h}" width="100%" height="{h}px" '
        f'preserveAspectRatio="none" style="display:block;">'
        f'<polyline fill="none" stroke="{color}" stroke-width="1.5" points="{pts}"/>'
        f'</svg>'
    )


def status_dot(state: str) -> str:
    """Tiny status dot. state: live / stale / error / ok / warn"""
    colors = {"live": "#0f9d58", "ok": "#0f9d58",
              "stale": "#f29900", "warn": "#f29900",
              "error": "#d93025", "off": "#888"}
    return f'<span class="status-dot" style="background:{colors.get(state, "#888")}"></span>'


# ─── Error boundary ──────────────────────────────────────────────────────────
from contextlib import contextmanager


@contextmanager
def safe(label: str = "This section"):
    """Show a friendly error instead of crashing the whole page."""
    try:
        yield
    except Exception as e:  # noqa: BLE001
        st.error(f"{label} failed: {type(e).__name__}: {e}")
