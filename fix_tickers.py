"""
One-shot script: walk portfolio.json, find broken tickers, try suffix fallbacks,
rewrite portfolio.json with working symbols.
"""
import json
from pathlib import Path

import data as D

ROOT = Path(__file__).parent
P_FILE = ROOT / "portfolio.json"

with open(P_FILE) as f:
    p = json.load(f)

renames = {}
broken  = []
ok      = []

for ticker in list(p.keys()):
    if p[ticker].get("shares", 0) == 0:
        continue
    if D.is_ticker_valid(ticker):
        ok.append(ticker)
        continue
    resolved = D.resolve_ticker(ticker)
    if resolved and resolved != ticker:
        renames[ticker] = resolved
        print(f"  ✓ {ticker} → {resolved}")
    elif resolved:
        ok.append(ticker)
    else:
        broken.append(ticker)
        print(f"  ✗ {ticker} → unresolved")

# Apply renames
for old, new in renames.items():
    p[new] = p.pop(old)

with open(P_FILE, "w") as f:
    json.dump(p, f, indent=2)

print(f"\nResolved OK:        {len(ok)}")
print(f"Renamed:            {len(renames)}")
print(f"Still broken:       {len(broken)}: {broken}")
