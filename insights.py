"""
Insights engine — a ranked, plain-English check-up of the portfolio.

Every finding carries the numbers behind it, why it matters (with evidence from
the walk-forward backtest where we have it), and the options investors commonly
weigh. It describes; it doesn't instruct. Mechanical rules, not financial advice.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

import data as D
import extras as EXTRAS

SEV_ORDER = {"critical": 0, "warn": 1, "info": 2, "good": 3}
SEV_ICON = {"critical": "🔴", "warn": "🟠", "info": "🔵", "good": "🟢"}


@dataclass
class Insight:
    severity: str                    # critical | warn | info | good
    category: str                    # Risk | Concentration | Positions | Tax | Performance | Housekeeping
    title: str
    stat: str                        # the one number that matters, e.g. "$9.4k · 17%"
    detail: str                      # what we found + why it matters (markdown)
    options: list = field(default_factory=list)   # what investors commonly consider
    tickers: list = field(default_factory=list)
    impact: float = 0.0              # $ at stake, for ranking within severity


# ─── Building blocks ────────────────────────────────────────────────────────
def _weights(snap: pd.DataFrame) -> pd.Series:
    v = snap.set_index("Ticker")["Value CAD"]
    return v / v.sum()


def returns_matrix(tickers, period: str = "1y") -> pd.DataFrame:
    D.prefetch_history(list(tickers), period="2y")
    closes = {}
    for t in tickers:
        h = D.history(t, period=period)
        if len(h) >= 60:
            closes[t] = h["Close"]
    if not closes:
        return pd.DataFrame()
    px = pd.DataFrame(closes).sort_index()
    px = px[~px.index.duplicated(keep="last")].ffill(limit=3)
    return px.pct_change().dropna(how="all")


def clusters(rets: pd.DataFrame, w: pd.Series, threshold: float = 0.55) -> list[dict]:
    """Groups of holdings that move together (average-linkage on correlation)."""
    cols = [c for c in rets.columns if rets[c].count() >= 60]
    if len(cols) < 3:
        return []
    corr = rets[cols].corr(min_periods=60).fillna(0).clip(-1, 1)
    from scipy.cluster.hierarchy import fcluster, linkage
    from scipy.spatial.distance import squareform
    dist = (1 - corr).values
    np.fill_diagonal(dist, 0)
    dist = (dist + dist.T) / 2
    Z = linkage(squareform(dist, checks=False), method="average")
    labels = fcluster(Z, t=1 - threshold, criterion="distance")
    out = []
    for lab in set(labels):
        members = [c for c, l in zip(cols, labels) if l == lab]
        if len(members) < 2:
            continue
        sub = corr.loc[members, members].values
        avg = (sub.sum() - len(members)) / (len(members) ** 2 - len(members))
        out.append({"members": sorted(members, key=lambda t: -w.get(t, 0)),
                    "weight": float(sum(w.get(t, 0) for t in members)),
                    "avg_corr": float(avg)})
    return sorted(out, key=lambda c: -c["weight"])


def effective_bets(rets: pd.DataFrame, w: pd.Series) -> float:
    """Number of truly independent positions (inverse participation of risk eigenvalues)."""
    cols = [c for c in rets.columns if c in w.index and rets[c].count() >= 60]
    if len(cols) < 2:
        return float(len(cols))
    cov = rets[cols].cov(min_periods=60).fillna(0).values * 252
    ww = w[cols].values / w[cols].sum()
    vals, vecs = np.linalg.eigh(cov)
    contrib = (vecs.T @ ww) ** 2 * np.clip(vals, 0, None)
    p = contrib / contrib.sum() if contrib.sum() > 0 else contrib
    return float(1 / (p ** 2).sum()) if (p ** 2).sum() > 0 else float(len(cols))


def group_bets(cl: list, w: pd.Series) -> float:
    """Effective number of bets when each correlated group counts as one position."""
    grouped = set(t for c in cl for t in c["members"])
    ws = [c["weight"] for c in cl] + [float(w[t]) for t in w.index if t not in grouped]
    tot = sum(ws)
    return 1 / sum((x / tot) ** 2 for x in ws) if tot else 0.0


def risk_contributions(rets: pd.DataFrame, w: pd.Series) -> pd.Series:
    """Each holding's share of total portfolio volatility (sums to 100%)."""
    cols = [c for c in rets.columns if c in w.index and rets[c].count() >= 60]
    if not cols:
        return pd.Series(dtype=float)
    cov = rets[cols].cov(min_periods=60).fillna(0) * 252
    ww = w[cols] / w[cols].sum()
    port_var = float(ww @ cov @ ww)
    if port_var <= 0:
        return pd.Series(dtype=float)
    mrc = cov @ ww
    return (ww * mrc / port_var * 100).sort_values(ascending=False)


def portfolio_series(rets: pd.DataFrame, w: pd.Series) -> pd.Series:
    """Daily return of today's holdings, renormalising over what traded each day."""
    cols = [c for c in rets.columns if c in w.index]
    r = rets[cols]
    ww = w[cols]
    mask = r.notna()
    num = (r.fillna(0) * ww).sum(axis=1)
    den = (mask * ww).sum(axis=1)
    return (num / den).where(den > 0).dropna()


def drop_risk_calibration() -> dict:
    """From the walk-forward backtest: P(≥10% drop within 60d) by drop-risk band."""
    try:
        import conviction_backtest as CBT
        df, _ = CBT.load("broad", max_age_days=3650)
        if df is None or df.empty:
            return {}
        cal = CBT.risk_calibration(df)
        return {r["Drop risk"].split(" ")[0]: r["≥10% drop within 60d %"] for _, r in cal.iterrows()}
    except Exception:
        return {}


def _band(risk: float) -> str:
    return "Low" if risk < 20 else "Moderate" if risk < 40 else "Elevated" if risk < 60 else "High"


def _money(x: float) -> str:
    a = abs(x)
    s = f"${a/1000:,.1f}k" if a >= 10_000 else f"${a:,.0f}"
    return ("−" if x < 0 else "") + s


# ─── Main ───────────────────────────────────────────────────────────────────
def analyze(snap: pd.DataFrame | None = None, conv: pd.DataFrame | None = None,
            danger: float | None = None) -> dict:
    snap = D.portfolio_snapshot() if snap is None else snap
    if snap.empty:
        return {"insights": [], "summary": {}}
    totals = EXTRAS.portfolio_totals()
    total = float(snap["Value CAD"].sum())
    w = _weights(snap)
    tradable = [t for t in snap["Ticker"]
                if not D.load_portfolio().get(t, {}).get("manual_value_cad")]
    rets = returns_matrix(tradable, "1y")
    port = portfolio_series(rets, w) if not rets.empty else pd.Series(dtype=float)
    cal = drop_risk_calibration()
    ins: list[Insight] = []

    # ── 1. Hidden concentration: holdings that move as one ─────────────────
    cl = clusters(rets, w) if not rets.empty else []
    eff = group_bets(cl, w)
    for c in cl[:3]:
        if c["weight"] < 0.15:
            continue
        names = ", ".join(c["members"][:8]) + ("…" if len(c["members"]) > 8 else "")
        sev = "critical" if c["weight"] >= 0.30 else "warn"
        ins.append(Insight(
            sev, "Concentration", f"{c['weight']*100:.0f}% of your money moves as one bet",
            f"{_money(c['weight']*total)} · {len(c['members'])} holdings",
            f"**{names}** have moved together over the past year (average correlation "
            f"**{c['avg_corr']:.2f}**). On a bad day for this theme they tend to fall together, so "
            f"owning several of them diversifies less than it looks.",
            ["Treat the group as one position when sizing it",
             "Decide on a maximum % for the whole theme",
             "Keep the strongest names in the group instead of many similar ones"],
            c["members"], c["weight"] * total))
    if len(w) >= 8:
        sev = "warn" if eff < len(w) / 5 else "info"
        ins.append(Insight(
            sev, "Concentration", f"{len(w)} holdings, but only ~{eff:.0f} independent bets",
            f"{eff:.1f} effective bets",
            f"Measured from how your holdings actually move together, your **{len(w)}** positions "
            f"behave like about **{eff:.1f}** independent ones. Adding more of the same kind of "
            f"stock adds positions, not diversification.",
            ["Look for holdings that move differently from what you already own "
             "(e.g. broad index, bonds, other sectors/regions)"], [], 0))

    # ── 2. Single positions carrying outsized risk ──────────────────────────
    rc = risk_contributions(rets, w) if not rets.empty else pd.Series(dtype=float)
    for t, share in rc.head(3).items():
        wt = w.get(t, 0) * 100
        if share >= 15 and share >= wt * 1.3:
            ins.append(Insight(
                "warn", "Risk", f"{t} drives {share:.0f}% of your portfolio's swings",
                f"{wt:.1f}% of value → {share:.0f}% of risk",
                f"**{t}** is {wt:.1f}% of your money but accounts for **{share:.0f}%** of the "
                f"portfolio's day-to-day volatility, because it's volatile and/or moves with your "
                f"other big positions.",
                ["Size positions by risk, not just dollars",
                 "Check whether this one name should dominate your results"], [t], wt / 100 * total))

    # ── 3. Big positions with high drop risk ────────────────────────────────
    if conv is not None and not conv.empty:
        cv = conv.set_index("Ticker")
        for t in cv.index:
            wt = w.get(t, 0) * 100
            rk = float(cv.at[t, "Drop risk"] or 0)
            if wt >= 5 and rk >= 60:
                p = cal.get("High")
                ev = (f" In the backtest, holdings in this risk band had a **≥10% drop within 60 "
                      f"days {p:.0f}% of the time** (vs {cal.get('Low', 0):.0f}% in the low band)."
                      if p else "")
                ins.append(Insight(
                    "critical", "Risk", f"{t}: big position, high drop risk",
                    f"{wt:.1f}% of portfolio · risk {rk:.0f}/100",
                    f"**{t}** is {_money(wt/100*total)} ({wt:.1f}%) with a drop-risk reading of "
                    f"**{rk:.0f}/100**.{ev} A 20% fall here would cost about "
                    f"**{_money(-0.2*wt/100*total)}**.",
                    ["Decide in advance what you'd do at a set price (a mental or real stop)",
                     "Consider whether the position size matches your conviction",
                     "Look at the sell zone on the Conviction page"], [t], wt / 100 * total))

        # ── 4. Losers still in downtrends vs losers with trend intact ──────
        g = snap.set_index("Ticker")["Gain %"]
        down = [t for t in cv.index if g.get(t, 0) <= -15 and (cv.at[t, "vs SMA200 %"] or 0) < 0]
        if down:
            lost = float(snap[snap.Ticker.isin(down)]["Gain CAD"].sum())
            val = float(snap[snap.Ticker.isin(down)]["Value CAD"].sum())
            ins.append(Insight(
                "warn", "Positions", f"{len(down)} losing positions are still in downtrends",
                f"{_money(val)} held · {_money(lost)} unrealised",
                f"**{', '.join(down[:12])}{'…' if len(down) > 12 else ''}** are 15%+ below your cost "
                f"*and* below their 200-day average. A falling long-term trend is the most common "
                f"setting for losses to keep growing; the price you paid doesn't affect where the "
                f"stock goes next.",
                ["Ask of each one: would I buy it today at this price?",
                 "Many investors use bounces toward the 200-day average to reduce (see 🟣 Waiting "
                 "for a bounce on Today)",
                 "If held in a non-registered account, losses can offset gains (see Tax)"],
                down, abs(lost)))
        intact = [t for t in cv.index if g.get(t, 0) <= -10 and (cv.at[t, "vs SMA200 %"] or 0) > 0]
        if intact:
            ins.append(Insight(
                "info", "Positions", f"{len(intact)} positions are down but their trend is intact",
                ", ".join(intact[:8]),
                f"**{', '.join(intact)}** are below your cost but still above their 200-day "
                f"average, so the long-term trend hasn't broken. These are in a different situation "
                f"from the downtrend group.", [], intact, 0))

        # ── 5. Winners that look stretched ──────────────────────────────────
        hot = [t for t in cv.index
               if (cv.at[t, "RSI"] or 0) >= 70 or (cv.at[t, "vs SMA200 %"] or 0) >= 35]
        hot = [t for t in hot if g.get(t, 0) > 0]
        if hot:
            ins.append(Insight(
                "info", "Positions", f"{len(hot)} winners look stretched",
                f"{len(hot)} holdings",
                f"**{', '.join(hot)}** are overbought (RSI ≥ 70) or far above their 200-day "
                f"average. Stretched stocks often pause or pull back. That's not a reason to sell "
                f"a strong trend, but it can be a reasonable place to rebalance if a position has "
                f"grown too large.",
                ["Trim only if the position has outgrown your target size",
                 "A trailing stop protects gains without selling early"], hot, 0))

    # ── 6. What a bad month costs ───────────────────────────────────────────
    if len(port) > 60:
        m = (1 + port).rolling(21).apply(np.prod, raw=True) - 1
        worst = float(m.min())
        var95 = float(np.percentile(m.dropna(), 5))
        vol = float(port.std() * np.sqrt(252))
        bench = returns_matrix(["XIC.TO", "VFV.TO"], "1y")
        bvol = float(bench["VFV.TO"].std() * np.sqrt(252)) if "VFV.TO" in bench else None
        sev = "warn" if worst < -0.12 else "info"
        ins.append(Insight(
            sev, "Risk", "What a bad month could cost you",
            f"{_money(worst*total)} worst month · {_money(var95*total)} 1-in-20",
            f"Replaying the last year with today's holdings: the **worst 1-month stretch was "
            f"{worst*100:.1f}% ({_money(worst*total)})**, and 1 month in 20 was worse than "
            f"**{var95*100:.1f}% ({_money(var95*total)})**. Annual volatility is **{vol*100:.0f}%**"
            + (f" vs **{bvol*100:.0f}%** for the S&P 500." if bvol else "."),
            ["If that loss would make you sell in a panic, the portfolio is riskier than your "
             "comfort level"], [], abs(worst * total)))

    # ── 7. Performance vs the market, and what drove it ──────────────────────
    if len(port) > 120:
        r6 = port.tail(126)
        mine = float((1 + r6).prod() - 1)
        b = returns_matrix(["VFV.TO", "XIC.TO"], "1y")
        sp = float((1 + b["VFV.TO"].dropna().tail(126)).prod() - 1) if "VFV.TO" in b else None
        sec = snap.set_index("Ticker")["Sector"]
        contrib = {}
        for t in rets.columns:
            rr = rets[t].tail(126).dropna()
            if len(rr) > 20:
                c = float((1 + rr).prod() - 1) * w.get(t, 0)
                contrib[sec.get(t, "—")] = contrib.get(sec.get(t, "—"), 0) + c
        drag = sorted(contrib.items(), key=lambda kv: kv[1])[:2]
        lift = sorted(contrib.items(), key=lambda kv: -kv[1])[:2]
        if sp is not None:
            gap = mine - sp
            ins.append(Insight(
                "warn" if gap < -0.05 else "good" if gap > 0.03 else "info", "Performance",
                f"Your holdings {'trailed' if gap < 0 else 'beat'} the S&P 500 by {abs(gap)*100:.1f} pts (6 months)",
                f"{mine*100:+.1f}% vs {sp*100:+.1f}%",
                f"Today's holdings returned **{mine*100:+.1f}%** over 6 months vs **{sp*100:+.1f}%** "
                f"for the S&P 500 (CAD). Biggest drags: "
                + ", ".join(f"**{k}** ({v*100:+.1f} pts)" for k, v in drag)
                + ". Biggest lifts: " + ", ".join(f"**{k}** ({v*100:+.1f} pts)" for k, v in lift) + ".",
                ["If you keep trailing a simple index, a larger index core (e.g. VFV/XEQT) with "
                 "smaller satellite bets is the common fix"], [], abs(gap * total)))

    # ── 8. Tax-loss notes (non-registered accounts only) ────────────────────
    losses = snap[snap["Gain CAD"] < -100]
    if not losses.empty:
        tot = float(losses["Gain CAD"].sum())
        top = losses.nsmallest(5, "Gain CAD")
        ins.append(Insight(
            "info", "Tax", f"{_money(tot)} in unrealised losses",
            f"{len(losses)} positions",
            f"Largest: " + ", ".join(f"**{r.Ticker}** ({_money(r['Gain CAD'])})" for _, r in top.iterrows())
            + ". **Only applies in a non-registered (taxable) account**: losses inside a TFSA/RRSP "
            "can't be claimed. In a taxable account, a realised loss can offset capital gains "
            "(this year, 3 years back, or carried forward). CRA's *superficial loss* rule: you "
            "can't re-buy the same security within 30 days before or after the sale.",
            ["Check which account each loser is in before acting",
             "Talk to a tax professional for anything large"], list(top["Ticker"]), 0))

    # ── 9. Currency ─────────────────────────────────────────────────────────
    usd = float(snap[snap["Currency"] == "USD"]["Value CAD"].sum())
    if usd / total > 0.4:
        ins.append(Insight("info", "Risk", f"{usd/total*100:.0f}% of your money is in USD",
                           _money(usd),
                           "A stronger Canadian dollar would cut these holdings' value in CAD.", [], [], 0))

    # ── 10. Clutter ─────────────────────────────────────────────────────────
    tiny = snap[snap["Value CAD"] < max(50.0, 0.003 * total)]
    if len(tiny) >= 3:
        ins.append(Insight(
            "info", "Housekeeping", f"{len(tiny)} positions are too small to matter",
            f"{_money(tiny['Value CAD'].sum())} total",
            f"**{', '.join(tiny['Ticker'])}** add up to {_money(tiny['Value CAD'].sum())}. They "
            f"can't move your results, but they add clutter and make the portfolio harder to "
            f"follow.", ["Consolidate them into positions you actually want to own"],
            list(tiny["Ticker"]), 0))

    # ── 11. Cash / market backdrop ──────────────────────────────────────────
    cash_pct = totals["cash"] / totals["total_value"] * 100 if totals["total_value"] else 0
    if danger is not None:
        sev = "warn" if danger >= 45 and cash_pct < 3 else "info"
        ins.append(Insight(
            sev, "Risk", f"Market danger {danger:.0f}/100 · cash {cash_pct:.1f}%",
            f"{_money(totals['cash'])} cash",
            f"The market-danger index (similarity to pre-crisis conditions) reads **{danger:.0f}/100**. "
            + ("With almost no cash, you'd have no dry powder if prices fell."
               if cash_pct < 3 else "You have some cash available."),
            [], [], 0))

    # ── Good news ────────────────────────────────────────────────────────────
    if conv is not None and not conv.empty:
        strong = conv[(conv["Drop risk"] < 30) & (conv["vs SMA200 %"].fillna(0) > 0)]
        if len(strong):
            ins.append(Insight("good", "Positions", f"{len(strong)} holdings are in healthy uptrends with low drop risk",
                               _money(float(snap[snap.Ticker.isin(strong["Ticker"])]["Value CAD"].sum())) + " held",
                               "Above their 200-day average with low drop-risk readings: "
                               + ", ".join(f"**{t}**" for t in strong["Ticker"]) + ".", [],
                               list(strong["Ticker"]), 0))

    ins.sort(key=lambda i: (SEV_ORDER[i.severity], -i.impact))

    summary = {
        "effective_bets": eff, "holdings": len(w), "clusters": cl,
        "risk_contrib": rc, "port_returns": port,
        "vol": float(port.std() * np.sqrt(252)) if len(port) > 20 else None,
        "counts": {s: sum(1 for i in ins if i.severity == s) for s in SEV_ORDER},
    }
    return {"insights": ins, "summary": summary}


def holding_deep_dive(ticker: str, snap: pd.DataFrame, conv_obj, rets: pd.DataFrame | None = None) -> dict:
    """Facts about one holding for the deep-dive panel."""
    row = snap.set_index("Ticker").loc[ticker]
    total = float(snap["Value CAD"].sum())
    out = {"weight": row["Value CAD"] / total * 100, "row": row}
    if rets is not None and ticker in rets:
        others = [c for c in rets.columns if c != ticker]
        corr = rets[others].corrwith(rets[ticker]).dropna().sort_values(ascending=False)
        out["moves_with"] = corr.head(4)
        out["vol"] = float(rets[ticker].std() * np.sqrt(252))
    if conv_obj is not None:
        out["drop_band"] = _band(conv_obj.drop_risk)
        out["drop_p"] = drop_risk_calibration().get(_band(conv_obj.drop_risk))
    return out
