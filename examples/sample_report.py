"""
Generate the sample output shown in the README from sample_portfolio.csv.

    python examples/sample_report.py

Runs with an empty, temporary data folder so it always uses the bundled
sample portfolio (never your private data). Writes:
    docs/sample_output.md         — tables embedded in the README
    docs/sample_weekly_report.html — the full weekly report
"""
from __future__ import annotations

import os
import sys
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ["PORTFOLIO_DATA_DIR"] = tempfile.mkdtemp(prefix="pa-sample-")
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

import warnings  # noqa: E402
warnings.filterwarnings("ignore")

import analysis as A          # noqa: E402
import conviction as C        # noqa: E402
import crisis_radar as CR     # noqa: E402
import data as D              # noqa: E402
import report as REPORT       # noqa: E402
import risk as RISK           # noqa: E402
import stress as STRESS       # noqa: E402

assert D.using_sample(), "expected the bundled sample portfolio"


def md_table(df, floatfmt="{:,.1f}") -> str:
    cols = list(df.columns)
    out = ["| " + " | ".join(cols) + " |", "|" + "|".join("---" for _ in cols) + "|"]
    for _, r in df.iterrows():
        cells = []
        for c in cols:
            v = r[c]
            cells.append(floatfmt.format(v) if isinstance(v, float) else str(v))
        out.append("| " + " | ".join(cells) + " |")
    return "\n".join(out)


snap = D.portfolio_snapshot()
total = snap["Value CAD"].sum()
lines = [f"_Generated {date.today():%Y-%m-%d} from `sample_portfolio.csv` (live Yahoo Finance prices; "
         f"numbers change daily)._", ""]

lines += ["**Holdings**", ""]
h = snap[["Ticker", "Shares", "Price", "Value CAD", "Gain %"]].copy()
h["Weight %"] = h["Value CAD"] / total * 100
lines += [md_table(h.round(2)), "", f"Total value: **${total:,.0f} CAD**", ""]

danger = CR.current()
conv = C.portfolio_convictions(market_danger=danger.score)
lines += ["**Technical indicators & signals**", ""]
t = conv[["Ticker", "Verdict", "Score", "RSI", "vs SMA200 %", "Drop risk", "Top reason"]]
lines += [md_table(t), ""]

rets = RISK.portfolio_daily_returns("1y")
var = RISK.value_at_risk(rets, 95, total)
vol = A.realized_volatility("1y")
lines += ["**Risk metrics (1 year)**", "",
          "| Metric | Value |", "|---|---|",
          f"| Annualised volatility | {vol['vol']*100:.1f}% |",
          f"| Max drawdown | {vol['max_dd']*100:.1f}% |",
          f"| 1-day VaR (95%) | {abs(var['hist_var_pct']):.2f}% (${abs(var['hist_var_cad']):,.0f}) |",
          f"| Beta vs S&P 500 | {A.portfolio_beta(snap):.2f} |",
          f"| Diversification score | {A.diversification_score(snap)}/100 |",
          f"| Market Danger Index | {danger.score:.0f}/100 ({danger.band}) |",
          ""]

st = STRESS.stress_test()
lines += ["**Historical stress test** (today's holdings replayed through past crashes)", ""]
lines += [md_table(st.round(1)), ""]

out = ROOT / "docs"
out.mkdir(exist_ok=True)
(out / "sample_output.md").write_text("\n".join(lines) + "\n")
(out / "sample_weekly_report.html").write_text(REPORT.weekly_report_html())
print("\n".join(lines))
print(f"\nWrote {out/'sample_output.md'} and {out/'sample_weekly_report.html'}")
