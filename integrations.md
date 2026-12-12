# Integrations — voice, watch, automations

## 🗣 macOS Shortcut + Siri voice query

**Goal:** Say "Hey Siri, portfolio status" → get a spoken summary.

### Setup (3 minutes)

1. Open **Shortcuts** (built into macOS / iOS).
2. New shortcut, name it **"Portfolio Status"**.
3. Add action: **Run Shell Script** (Mac) or **Get Contents of URL** (iOS).
   - Mac: `cd $(pwd) && .venv/bin/python -c "import intelligence as I, json; d = I.portfolio_json_snapshot(); print(f\"${d['totals']['total_value']:,.0f} portfolio, {d['totals']['all_time_pct']:+.2f}% all time, {d['n_alerts']} active alerts\")"`
   - iOS: requires a local server — skip if Mac-only.
4. Add action: **Speak Text** → pass the output.
5. In Shortcut Details, enable **"Use with Siri"** and record the phrase.

Now: "Hey Siri, portfolio status" → "$52,800 portfolio, +3.4% all time, 2 active alerts."

### Variations
- **"Portfolio movers today"** — read top 3 gainers/losers
- **"Buy alerts"** — read current intraday signals

Just modify the Python `-c` payload.

---

## ⌚ Apple Watch complication

Two options:

### Option 1: Use the macOS Shortcut from Apple Watch
- Shortcuts sync to Watch automatically via iCloud
- Open Watch's Shortcuts app, run "Portfolio Status"
- No coding required

### Option 2: Native complication (requires writing a SwiftUI app)
Out of scope here, but the JSON endpoint at `INTEL.portfolio_json_snapshot()` is ready to consume.
A minimal Swift complication would:
1. Run a Mac sidecar that exposes the JSON on a LAN URL (Flask, FastAPI)
2. Watch app fetches every X minutes via WatchKit
3. Render total value + day % as a complication on your watch face

If you want this, ship a 50-line Flask shim around the JSON endpoint and we're done.

---

## 📧 Email digest

Already built — see Settings → 📧 Email Digest. Configure Gmail App Password and you'll get the weekly HTML report in your inbox.

To **schedule** daily emails, add a LaunchAgent calling `python email_digest.py` at your preferred time.

---

## 🤖 IFTTT / Zapier webhook (optional)

The watcher's notify() function can be extended to POST to a webhook URL. Add to `settings.json`:

```json
{"webhook_url": "https://maker.ifttt.com/trigger/EVENT/with/key/YOUR_KEY"}
```

Then in `watcher.py`'s `notify()`:
```python
if (url := INTEL.load_settings().get("webhook_url")):
    import requests
    requests.post(url, json={"value1": title, "value2": message, "value3": subtitle})
```

Lets you bridge alerts to Discord/Slack/SMS/anything IFTTT supports.

---

## 📱 Telegram (already built)

Settings → Telegram. Best mobile experience by far — instant push, full message body, no permission issues.

---

## 🔌 Direct JSON access (for custom integrations)

```python
import intelligence as I
data = I.portfolio_json_snapshot()
# Returns: {ts, totals: {total_value, cash, all_time_pl, ...},
#           health_score, holdings: [...], n_alerts}
```

Consume from any Python app, embed in dashboards, scrape via curl etc.
