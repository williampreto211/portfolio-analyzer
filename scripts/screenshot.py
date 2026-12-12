"""
Screenshot generator — captures key pages for README/marketing.

Requires Playwright:
    pip install playwright
    playwright install chromium

Run with the dashboard already running at localhost:8501:
    python scripts/screenshot.py

Output saved to docs/screenshots/<page>.png
"""
import time
from pathlib import Path

PAGES_TO_CAPTURE = [
    ("dashboard",       "🏠 Dashboard"),
    ("action_list",     "🎯 Action List"),
    ("edge",            "⚡ Edge"),
    ("guards",          "🛡 Risk Guards"),
    ("tax_smart",       "💼 Tax-Smart"),
    ("mining_desk",     "⛏ Mining Desk"),
    ("benchmarks",      "🆚 Benchmarks"),
    ("charts",          "📊 Charts"),
    ("playbooks",       "📚 Playbooks"),
]

URL = "http://localhost:8501"
OUT_DIR = Path(__file__).parent.parent / "docs" / "screenshots"
OUT_DIR.mkdir(parents=True, exist_ok=True)

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    print("\nInstall Playwright:")
    print("  pip install playwright")
    print("  playwright install chromium\n")
    raise SystemExit(1)


def capture():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1400, "height": 900},
                                       device_scale_factor=2)
        page = context.new_page()

        # Boot the dashboard first
        page.goto(URL, wait_until="networkidle", timeout=20000)
        time.sleep(3)

        for slug, page_name in PAGES_TO_CAPTURE:
            try:
                print(f"→ Capturing {slug} ({page_name})…")
                # Type into the sidebar quick-nav
                searches = page.query_selector_all("section[data-testid='stSidebar'] input[type='text']")
                if searches:
                    searches[0].fill("")
                    searches[0].fill(page_name)
                    time.sleep(0.8)
                    # Click the matching radio
                    page.evaluate(f"""
                        () => {{
                            const labels = document.querySelectorAll("section[data-testid='stSidebar'] label");
                            for (const l of labels) {{
                                if (l.textContent.includes('{page_name.split()[-1]}')) {{
                                    l.click(); break;
                                }}
                            }}
                        }}
                    """)
                    time.sleep(2.5)   # let page render
                out = OUT_DIR / f"{slug}.png"
                page.screenshot(path=str(out), full_page=True)
                print(f"  ✓ {out}")
            except Exception as e:
                print(f"  ✗ failed: {e}")

        browser.close()
        print(f"\nDone. {len(PAGES_TO_CAPTURE)} screenshots in {OUT_DIR}")


if __name__ == "__main__":
    capture()
