"""Screenshot one tab of the running Streamlit dashboard with headless Chrome (evidence only).

    streamlit run app.py --server.headless true --server.port 8599 &
    pip install playwright                      # dev-only; uses the installed Google Chrome
    python tools/screenshot_tab.py "Generalisation" docs/evidence/ml/dashboard_generalisation.png
"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


def main(tab: str, dest: Path, url: str = "http://localhost:8599") -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport={"width": 1400, "height": 1900}, device_scale_factor=2)
        page.goto(url, wait_until="networkidle")
        page.get_by_role("tab", name=tab).click()
        page.wait_for_timeout(2500)                      # let images and tables render
        page.screenshot(path=str(dest))  # Streamlit scrolls inside the page, so use a tall viewport
        browser.close()
    print(f"wrote {dest}")


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]), *(sys.argv[3:4]))
