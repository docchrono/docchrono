"""Exercise the installed workbench and verify both downloads using headless Chromium."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.parse import urlsplit

from playwright.sync_api import Page, expect, sync_playwright

from docchrono import Case
from docchrono.workbench import Workbench

INPUTS = Path(__file__).resolve().parents[1] / "examples" / "contract-review" / "inputs"
LINE = "The balance cleared on March 11, 2026."


def check(page: Page, server: Workbench, folder: Path, screenshot: Path | None) -> None:
    remote: list[str] = []
    errors: list[str] = []
    page.on(
        "request",
        lambda r: (
            remote.append(urlsplit(r.url).hostname or "?")
            if r.url.startswith(("https:", "http:")) and not r.url.startswith(server.origin + "/")
            else None
        ),
    )
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(server.url)
    expect(page.locator("#reader mark")).to_contain_text("Jordan Ellis approved")
    for width in [320, 768, 1024, 1440]:
        page.set_viewport_size({"width": width, "height": 960})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert page.evaluate("""() => {
          const rects = [...document.querySelectorAll('.top button, .brand, #saved, #filename')]
            .map(el => el.getBoundingClientRect())
          return !rects.some((r,i) => rects.slice(i+1).some(s =>
            r.left < s.right && r.right > s.left && r.top < s.bottom && r.bottom > s.top))
        }""")
    if screenshot:
        page.screenshot(path=screenshot)
    page.locator(".record").first.focus()
    page.keyboard.press("ArrowDown")
    expect(page.locator("#reader mark")).to_contain_text("did not approve")
    page.keyboard.press("ArrowUp")
    expect(page.locator("#reader mark")).to_contain_text("Jordan Ellis approved")

    def click(name: str) -> None:
        page.get_by_role("button", name=name, exact=True).click()

    click("Accept")
    page.get_by_label("Review reason").fill("Minutes read")
    page.locator("#submit").click()
    expect(page.locator("#reader .eyebrow")).to_contain_text("Reviewed")
    expect(page.locator(".selected button")).to_be_focused()
    page.get_by_role("button", name="Opposing claims").click()
    expect(page.locator(".pair mark")).to_have_count(2)
    click("Assess accounts")
    page.get_by_label("Assessment").select_option("potentially_conflicting")
    page.locator("#submit").click()
    expect(page.locator("#count")).to_have_text("14")
    click("Chronology")
    page.get_by_label("Participant or keyword").fill("Riley Chen")
    expect(page.locator(".record")).to_have_count(2)
    page.get_by_role("button", name="Riley Chen · Paid").click()
    expect(page.locator("#reader mark")).to_contain_text("Riley Chen paid")
    click("Correct")
    page.get_by_label("Predicate").fill("DEPOSIT_PAID")
    passage = page.locator("textarea.passage")
    passage.press("Control+a")
    passage.press("Control+Shift+ArrowUp")
    page.locator("#submit").click()
    expect(page.locator("#reader h2")).to_contain_text("Deposit paid")
    click("+ Add claim")
    phrase = page.get_by_label("Find an exact passage")
    phrase.fill(LINE)
    phrase.press("Enter")
    expect(page.locator("#review")).to_contain_text("Passage selected")
    page.get_by_label("Predicate").fill("SETTLED")
    page.get_by_label("Role", exact=True).fill("object")
    page.get_by_label("Person or object").fill("The balance")
    click("+ Date")
    page.get_by_label("Date phrase").fill("March 11, 2026")
    page.get_by_label("Precision").select_option("DAY")
    page.get_by_label("Start", exact=True).fill("2026-03-11")
    page.locator("#submit").click()
    expect(page.locator("#reader mark")).to_have_text(LINE)
    click("Save copy")
    expect(page.locator("#saved")).to_contain_text("Saved")
    click("Export")
    page.get_by_label("Include selected quotations").check()
    for fmt in ("HTML", "CSV"):
        with page.expect_download() as download:
            click("Download " + fmt)
        download.value.save_as(folder / ("chronology." + fmt.lower()))
    loaded = Case.load(server.output)
    assert len(loaded.review_decisions) == 4
    added = next(c for c in loaded.claims if c.predicate == "SETTLED")
    assert loaded.evidence(added)[0].quote == LINE and added.temporal[0].start == "2026-03-11"
    with (folder / "chronology.csv").open(encoding="utf-8", newline="") as stream:
        assert any(
            row["claim_id"] == added.id and row["quote"] == LINE for row in csv.DictReader(stream)
        )
    page.goto((folder / "chronology.html").as_uri())
    expect(page.get_by_text(LINE, exact=True)).to_be_visible()
    for width in (320, 768, 1440):
        page.set_viewport_size({"width": width, "height": 960})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        if width == 320:
            assert page.locator("tbody td").first.evaluate("cell => cell.clientWidth >= 240")
    page.get_by_role("link", name="Jordan Ellis · Did not approve · Contract #428").click()
    expect(page.locator("article:target blockquote")).to_contain_text("did not approve")
    assert not remote and not errors, (remote, errors)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshot", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as tmp, sync_playwright() as playwright:
        folder = Path(tmp)
        source = Case.build(INPUTS, strict=True).save(folder / "contract-review.json")
        with Workbench(source) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                browser = playwright.chromium.launch()
                check(browser.new_page(), server, folder, args.screenshot)
                browser.close()
            finally:
                server.shutdown()
                thread.join(timeout=5)
    print("Verified browser review, keyboard selection, case replay and both reports.")


if __name__ == "__main__":
    main()
