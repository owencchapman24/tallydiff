"""Opt-in Chrome regression check against a running local TallyDiff server.

In separate terminals, run:
    uv run --locked tallydiff
    uv run --locked --with playwright python -m scripts.browser_panels

Uses a fresh browser profile and only the built-in sample. AppTest cannot
measure the lifetime of removed DOM elements or test keyboard interactions.
"""

import argparse

from playwright.sync_api import Page, expect, sync_playwright


def _count_panels(node: dict) -> int:
    attributes = node.get("attributes", [])
    attrs = dict(zip(attributes[::2], attributes[1::2], strict=True))
    return int(attrs.get("data-testid") == "stExpander") + sum(
        _count_panels(child) for child in node.get("children", [])
    )


def check_panels(page: Page) -> None:
    session = page.context.new_cdp_session(page)
    sample = page.get_by_text("Try sample files", exact=True)
    mapping = page.get_by_role("tab", name="Mapping", exact=True)
    files = page.get_by_role("tab", name="Files", exact=True)
    panels = page.get_by_test_id("stExpander")
    profile = panels.filter(has_text="Reuse a mapping profile")
    control = page.get_by_role("button", name="Apply profile", exact=True)
    sample.wait_for()
    for cycle in range(1, 21):
        sample.click()
        page.get_by_role("button", name="Continue to mapping").click()
        expect(mapping).to_have_attribute("aria-selected", "true")
        header = profile.locator("details > summary")
        header.press("Enter")
        expect(control).to_be_visible()
        header.press("Space")
        expect(control).to_be_hidden()
        files.click()
        sample.click()
        expect(page.locator(".st-key-upload_B")).to_be_visible()
        expect(panels).to_have_count(0)
        expect(page.locator('[data-testid="stException"]')).to_have_count(0)
        if cycle in (1, 5, 10, 20):
            # Let the browser finish processing pending transition cancellations.
            page.evaluate(
                "() => new Promise(done => requestAnimationFrame("
                "() => requestAnimationFrame(done)))"
            )
            session.send("HeapProfiler.collectGarbage")
            print(f"Cycle {cycle}", session.send("Memory.getDOMCounters"), flush=True)

    # Inspect only at the end. Asking DevTools for individual DOM trees
    # during the loop could itself keep references to earlier panels.
    session.send("DOM.enable")
    detached = session.send("DOM.getDetachedDomNodes")["detachedNodes"]
    retained = sum(_count_panels(item["treeNode"]) for item in detached)
    print(f"Detached panels after collection: {retained}")
    if retained:
        raise RuntimeError("Chrome retained panels after the sample was removed")


def main() -> None:
    parser = argparse.ArgumentParser(description="Check Chrome panel retention in TallyDiff.")
    parser.add_argument("--port", type=int, default=8501)
    args = parser.parse_args()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome", chromium_sandbox=True)
        try:
            print(f"Chrome {browser.version}")
            context = browser.new_context()
            try:
                page = context.new_page()
                page.goto(f"http://127.0.0.1:{args.port}/")
                check_panels(page)
            finally:
                context.close()
        finally:
            browser.close()


if __name__ == "__main__":
    main()
