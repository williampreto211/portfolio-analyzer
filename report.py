"""
Weekly portfolio report — printable HTML (browser → Cmd+P → Save as PDF).
"""
from __future__ import annotations

from datetime import datetime

import pandas as pd

import analysis as A
import data as D
import extras as EXTRAS
import health as HEALTH
import intelligence as INTEL
import signals as SIG


def weekly_report_html() -> str:
    snap = D.portfolio_snapshot()
    totals = EXTRAS.portfolio_totals()
    hs = HEALTH.health_score()
    alerts = INTEL.smart_alerts()

    today = datetime.now().strftime("%B %d, %Y")

    # Top holdings table
    if not snap.empty:
        top = snap.nlargest(15, "Value CAD")[
            ["Ticker", "Name", "Sector", "Value CAD", "Weight %", "Day Δ %", "Gain %"]
        ].copy()
        top["Value CAD"] = top["Value CAD"].apply(lambda v: f"${v:,.0f}")
        top["Weight %"]  = top["Weight %"].apply(lambda v: f"{v:.1f}%")
        top["Day Δ %"]   = top["Day Δ %"].apply(lambda v: f"{v:+.1f}%")
        top["Gain %"]    = top["Gain %"].apply(lambda v: f"{v:+.1f}%")
        top_html = top.to_html(index=False, classes="table")
    else:
        top_html = "<p>No holdings.</p>"

    # Sector exposure
    if not snap.empty:
        sec = snap.groupby("Sector")["Value CAD"].sum().sort_values(ascending=False)
        sec_pct = sec / sec.sum() * 100
        sec_html = "<ul>" + "".join(
            f"<li><b>{s}</b> — {pct:.1f}% (${val:,.0f})</li>"
            for s, val, pct in zip(sec.index, sec.values, sec_pct.values)
        ) + "</ul>"
    else:
        sec_html = ""

    # Smart alerts
    if alerts:
        a_html = "<ul>"
        for a in alerts[:10]:
            sev_color = {"high": "#d93025", "med": "#f29900", "low": "#888"}[a.severity]
            a_html += (
                f'<li style="border-left:3px solid {sev_color}; padding-left:10px; margin:8px 0;">'
                f'<b>{a.headline}</b><br><span style="color:#555">{a.detail}</span></li>'
            )
        a_html += "</ul>"
    else:
        a_html = "<p>No active alerts.</p>"

    # Recommendations
    findings = A.recommendations(snap) if not snap.empty else []
    if findings:
        sev_order = {"high":0,"med":1,"low":2,"good":3}
        f_html = "<ul>"
        for f in sorted(findings, key=lambda x: sev_order.get(x.severity, 9))[:8]:
            emoji = {"high":"🔴","med":"🟡","low":"🔵","good":"🟢"}.get(f.severity, "⚪")
            f_html += f"<li>{emoji} <b>{f.title}</b> — {f.detail}</li>"
        f_html += "</ul>"
    else:
        f_html = ""

    # Health components
    hc_html = "<table class='table'><tr>" + "".join(
        f"<th>{k}</th>" for k in hs["components"]
    ) + "</tr><tr>" + "".join(
        f"<td>{v}</td>" for v in hs["components"].values()
    ) + "</tr></table>"

    return f"""
<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>Portfolio Report — {today}</title>
<style>
  :root {{
    --bg: #ffffff; --bg-soft: #f6f9fc; --text: #222; --text-soft: #666;
    --border: #ddd; --header-bg: #f0f4f9; --primary: #2563eb;
  }}
  @media (prefers-color-scheme: dark) {{
    :root {{
      --bg: #1a1f2a; --bg-soft: #232a36; --text: #e6e9ef; --text-soft: #a4abbb;
      --border: rgba(255,255,255,0.12); --header-bg: #2a3344; --primary: #60a5fa;
    }}
  }}
  body {{
    font-family: -apple-system, BlinkMacSystemFont, sans-serif;
    max-width: 900px; margin: 30px auto; padding: 0 20px;
    color: var(--text); background: var(--bg);
  }}
  h1 {{ color: var(--text); margin-bottom: 0; }}
  h2 {{ color: var(--text); border-bottom: 2px solid var(--primary);
        padding-bottom: 6px; margin-top: 30px; }}
  .subtle {{ color: var(--text-soft); }}
  p, li, td, th {{ color: var(--text); }}
  .stat-row {{ display: flex; gap: 18px; margin: 20px 0; flex-wrap: wrap; }}
  .stat {{ background: var(--bg-soft); padding: 14px 18px; border-radius: 8px;
           border-left: 4px solid var(--primary); flex: 1; min-width: 140px; }}
  .stat .label {{ font-size: 0.75rem; opacity: 0.7; color: var(--text-soft); }}
  .stat .value {{ font-size: 1.4rem; font-weight: 600; color: var(--text); }}
  .table {{ border-collapse: collapse; width: 100%; font-size: 0.85rem;
            margin: 10px 0; color: var(--text); }}
  .table th, .table td {{
    border: 1px solid var(--border); padding: 6px 10px; text-align: left;
    color: var(--text);
  }}
  .table th {{ background: var(--header-bg); color: var(--text); font-weight: 600; }}
  ul {{ line-height: 1.6; color: var(--text); }}
  ul li {{ color: var(--text); }}
  ul li b {{ color: var(--text); }}
  ul li span {{ color: var(--text-soft); }}
  @media print {{
    body {{ margin: 0; padding: 10px; background: white !important; color: black !important; }}
    h2 {{ page-break-after: avoid; }}
    h1, h2, h3, p, li, td, th {{ color: black !important; }}
  }}
</style></head>
<body>
<h1>Portfolio Briefing</h1>
<p class="subtle">{today}</p>

<div class="stat-row">
  <div class="stat"><div class="label">Total</div><div class="value">${totals['total_value']:,.0f}</div></div>
  <div class="stat"><div class="label">Invested</div><div class="value">${totals['invested_value']:,.0f}</div></div>
  <div class="stat"><div class="label">Cash</div><div class="value">${totals['cash']:,.0f}</div></div>
  <div class="stat"><div class="label">All-time P&amp;L</div><div class="value">${totals['all_time_pl']:+,.0f}</div></div>
  <div class="stat"><div class="label">All-time %</div><div class="value">{totals['all_time_pct']:+.2f}%</div></div>
  <div class="stat"><div class="label">Health</div><div class="value">{hs['score']}/100</div></div>
</div>

<h2>🎯 Action Items</h2>
{a_html}

<h2>📊 Top 15 Holdings</h2>
{top_html}

<h2>🏭 Sector Exposure</h2>
{sec_html}

<h2>🔍 Structural Notes</h2>
{f_html}

<h2>🩺 Health Component Scores</h2>
{hc_html}

<p class="subtle" style="margin-top:40px; font-size:0.75rem">
  Generated by local portfolio tracker. Press Cmd+P to print or save as PDF.
</p>
</body></html>
"""
