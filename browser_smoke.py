"""Optional Playwright smoke test. See README for install and launch instructions."""
import csv
import io
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

entry = Path(__file__).resolve().parent.joinpath("index.html").as_uri()

with sync_playwright() as p:
    chromium = os.environ.get("CHROMIUM_PATH")
    browser = p.chromium.launch(executable_path=chromium, args=["--no-sandbox"])
    for width in [320, 390, 768, 1440]:
        page = browser.new_page(viewport={"width": width, "height": 850}, accept_downloads=True)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(entry)
        page.locator("#case-name").wait_for()
        assert page.locator("#datePick option").count() == 72
        assert page.evaluate("document.documentElement.scrollWidth") <= width
        def jump(label):
            page.locator("#examples").get_by_role("button", name=label, exact=True).click()
            assert page.locator("#case-name").inner_text() == label
        jump("Trading-driven breach")
        assert page.locator(".rank").count() == 12
        before = page.locator("#bridge-title").inner_text()
        page.locator(".rank[aria-pressed=false]").first.click()
        assert page.locator("#bridge-title").inner_text() != before
        assert page.locator(".rank[aria-pressed=true]").count() == 1
        with page.expect_download() as export:
            page.locator("#export").click()
        rows = list(csv.reader(io.StringIO(export.value.path().read_text())))
        assert len(rows) == 13 and all(len(row) == 13 for row in rows)
        jump("Market drift")
        jump("Policy change")
        jump("Insufficient evidence")
        assert page.locator("#case-details").is_hidden()
        with page.expect_download() as blocked:
            page.locator("#export").click()
        rows = list(csv.reader(io.StringIO(blocked.value.path().read_text())))
        assert len(rows) == 2 and rows[1][6:12] == [""] * 6
        assert rows[1][-1].startswith("pooled ")
        page.locator("#datePick").select_option("0")
        assert page.locator("#prev").is_disabled()
        assert "No matching" in page.locator("#case-name").inner_text()
        page.locator("#next").click()
        assert page.locator("#datePick").input_value() == "1"
        assert not errors, errors
        page.close()
        print(f"{width}px: date controls, example jumps, issuer drill-down, case CSV and freshness gate pass")
    browser.close()
