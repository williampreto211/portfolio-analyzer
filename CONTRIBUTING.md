# Contributing

Welcome — and thanks for considering a PR.

## Quick orientation

The codebase is intentionally flat — no nested package structure. Just `.py` files in the root.

| File | Role |
|---|---|
| `app.py` | One giant Streamlit elif-router. Each page is `elif page == "..."`. |
| `data.py` | yfinance wrapper, FX, caching, portfolio snapshot |
| `portfolios.py` | Multi-portfolio file routing |
| `actions.py` | Master buy/sell action engine |
| `edge.py` | Info-edge features (insiders, earnings, CDR arb, breakouts) |
| `guards.py` | Risk guardrails (drawdown, Kelly, liquidity, cooling-off) |
| `signals.py`, `patterns.py`, `intraday.py` | Technical indicators + alerts |
| `tax.py`, `tax_smart.py`, `accounts.py` | Canadian tax features |
| `ui.py`, `theme.py` | Reusable UI components + plotly theming |
| `plugins/*.py` | Auto-loaded community plugins |

## Adding a new page

1. Pick a sidebar group from `NAV_GROUPS` in `app.py` (or add a new one)
2. Add your page name to that group's list
3. Add an `elif page == "..."` block somewhere in `app.py`
4. Build a self-contained UI in that block

## Adding a new module

Drop a `.py` file in the repo root. Import in `app.py`. Done.

## Adding a plugin

If you want to add a feature *without* touching `app.py`, drop a file in `plugins/`:

```python
# plugins/my_feature.py
PAGE_NAME     = "🚀 My Feature"
SIDEBAR_GROUP = "💡 Ideas"

def render():
    import streamlit as st
    st.title("My Feature")
    # ... your UI
```

The plugin loader picks it up automatically. Plugins prefixed with `_` are skipped (treated as drafts).

## Style

- Black-formatted Python where practical
- f-strings, type hints encouraged
- Keep external API surface minimal (favor functions over classes unless state matters)
- All data access goes through `data.py` and `portfolios.py` — don't bypass

## Testing

Currently no automated test suite. Smoke-test by:
1. `bash setup.sh`
2. Open `http://localhost:8501`
3. Click through every sidebar entry to verify no tracebacks

## License

By contributing you agree your code is released under MIT (see `LICENSE`).
