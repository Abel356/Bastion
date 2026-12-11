import re
from os import getenv

from playwright.sync_api import expect, sync_playwright


def main() -> None:
    port = getenv("BASTION_PORT", "8000")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome")
        page = browser.new_page()
        page.goto(f"http://127.0.0.1:{port}")
        expect(page.get_by_text("Acme Systems · Offline demo")).to_be_visible()
        page.get_by_label("Demo persona").select_option("maya")
        page.get_by_role("button", name="Incident response", exact=True).click()
        page.get_by_role("button", name="Run request").click()
        expect(page.get_by_role("heading", name="Run result completed")).to_be_visible()
        page.get_by_text(re.compile(r"^Sources \(\d+\)$")).click()
        source_id = re.compile(r"^engineering-incident-response-\d+:\d+$")
        expect(page.get_by_text(source_id)).to_be_visible()


if __name__ == "__main__":
    main()
