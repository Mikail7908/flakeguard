"""Screenshot the dashboard's CI history section (evidence that it is per test, never per developer).

    streamlit run app.py --server.headless true --server.port 8599
    pip install playwright        # uses the local Google Chrome, no browser download
    python docs/evidence/privacy/capture_ci_dashboard.py
"""
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent / "06_dashboard_ci_history.png"
CHROME = os.environ.get("CHROME_BIN", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=CHROME)
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    page.goto("http://localhost:8599")
    section = page.get_by_text("CI history features (synthetic sample")
    section.wait_for(timeout=60000)
    section.click()
    page.locator('[data-testid="stExpander"]').last.locator('[data-testid="stDataFrame"]').wait_for(timeout=30000)
    page.wait_for_timeout(1500)
    page.add_style_tag(content='[data-testid="stHeader"] {display: none}')
    page.locator('[data-testid="stExpander"]').last.screenshot(path=OUT)
    browser.close()
print(f"wrote {OUT.name}")
