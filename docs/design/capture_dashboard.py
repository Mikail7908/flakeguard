"""Capture annotated screenshots of the Streamlit dashboard for the design appendix.

Run from the repository root with the app already serving on port 8599:
    streamlit run app.py --server.headless true --server.port 8599
    pip install playwright && playwright install chromium
    python docs/design/capture_dashboard.py
"""
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent / "images"
URL = "http://localhost:8599"

# Numbered badge drawn over the top-left corner of an element.
BADGE = """([el, n]) => {
  const r = el.getBoundingClientRect();
  const b = document.createElement('div');
  b.className = 'fg-badge';
  b.textContent = n;
  b.style.cssText = `position:absolute;left:${r.left + scrollX - 38}px;top:${r.top + scrollY - 4}px;
    width:28px;height:28px;border-radius:50%;background:#B45309;color:#fff;font:700 16px sans-serif;
    display:flex;align-items:center;justify-content:center;z-index:999999;box-shadow:0 0 0 3px #fff`;
  document.body.appendChild(b);
}"""


def annotate(page, targets):
    page.evaluate("document.querySelectorAll('.fg-badge').forEach(e => e.remove())")
    for n, locator in enumerate(targets, 1):
        page.evaluate(BADGE, [locator.element_handle(timeout=20000), n])


def shoot(page, name):
    """Screenshot without Streamlit's toolbar, cut off just below the last caption."""
    page.add_style_tag(content='[data-testid="stHeader"] {display: none}')
    bottom = page.locator('[data-testid="stCaptionContainer"]:visible').last.bounding_box()
    page.screenshot(path=OUT / name, clip={"x": 0, "y": 60, "width": 1280,
                                           "height": bottom["y"] + bottom["height"] - 30})


def main():
    OUT.mkdir(exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"))  # None: Playwright default
        page = browser.new_page(viewport={"width": 1280, "height": 1250}, device_scale_factor=2)
        page.goto(URL)
        page.get_by_role("tab", name="Risky tests").wait_for(timeout=60000)
        page.locator('[data-testid="stDataFrame"]').wait_for()
        page.wait_for_timeout(3000)
        visible = lambda sel: page.locator(f"{sel}:visible").first
        annotate(page, [
            visible('[data-testid="stMetric"]'),
            page.get_by_role("tablist"),
            visible('[data-testid="stSelectbox"]'),
            visible('[data-testid="stDataFrame"]'),
        ])
        shoot(page, "dashboard-risk.png")

        page.get_by_role("tab", name="AI root-cause triage").click()
        page.locator('[data-testid="stCode"]:visible').first.wait_for()
        page.wait_for_timeout(1500)
        annotate(page, [
            visible('[data-testid="stSelectbox"]'),
            visible('[data-testid="stCode"]'),
            page.get_by_text("Root cause:").first,
            page.get_by_text("Draft PR comment").first,
        ])
        shoot(page, "dashboard-triage.png")
        browser.close()
    print("saved dashboard-risk.png and dashboard-triage.png")


if __name__ == "__main__":
    main()
