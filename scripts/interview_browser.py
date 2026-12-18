"""Developer journey. Only run against a fresh disposable rehearsal ledger on 3011."""

import os
from datetime import date
from pathlib import Path
from time import perf_counter
from playwright.sync_api import sync_playwright

if os.environ.get("AGRIINTEL_DISPOSABLE") != "yes":
    raise SystemExit("Requires an isolated disposable rehearsal instance.")
with sync_playwright() as pw:
    browser = pw.chromium.launch(
        executable_path=os.environ["PLAYWRIGHT_CHROMIUM_EXECUTABLE"]
    )
    page = browser.new_page(viewport={"width": 1440, "height": 970})
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on(
        "console", lambda msg: errors.append(msg.text) if msg.type == "error" else None
    )

    def btn(name):
        return page.get_by_role("button", name=name, exact=True).first

    def capture(name):
        page.evaluate("window.scrollTo(0,0)")
        page.wait_for_timeout(450)
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        page.screenshot(
            path=str(Path("docs/screenshots/interview") / f"synthetic-v2-{name}.png")
        )

    def decide(label, fields=None):
        btn(label).click()
        for key, value in (fields or {}).items():
            page.locator(f'input[name="{key}"]').fill(value)
        page.locator("textarea").fill(
            "Simulated review · Scoped figures checked. Seasonal conditions may change."
        )
        if label == "Approve":
            page.get_by_role("checkbox").check()
        btn("Confirm " + label.lower().replace("additional ", "")).click()
        page.locator("textarea").wait_for(state="detached")

    start = perf_counter()
    page.goto("http://127.0.0.1:3011")
    page.locator(".js-plotly-plot").first.wait_for()
    print("Dashboard s", perf_counter() - start, flush=True)
    capture("dashboard")
    btn("AI Copilot").click()
    page.get_by_label("Question", exact=True).fill(
        "Why is D0015 at risk of missing its target and what should management do?"
    )
    start = perf_counter()
    btn("Ask").click()
    btn("Send for decision review").wait_for()
    print("Copilot s", perf_counter() - start, flush=True)
    capture("copilot")
    btn("Send for decision review").click()
    btn("Approve").wait_for()
    capture("decisions")
    decide("Approve", {"expected": "2"})
    decide("Assign owner", {"owner": "Demo territory manager"})
    decide("Complete")
    decide("Review outcome")
    decide(
        "Outcome",
        {"baseline": "69.6", "follow_up": "70.1", "observed_on": str(date.today())},
    )
    page.get_by_role("tab", name="Impact").click()
    page.locator(".js-plotly-plot").first.wait_for()
    capture("impact")
    decide("Close")
    btn("AI Copilot").click()
    page.get_by_text("Conditional options", exact=False).click()
    btn("Request review only").click()
    btn("Request additional review").wait_for()
    assert btn("Approve").is_disabled()
    decide("Request additional review")
    btn("Commercial Command Center").click()
    start = perf_counter()
    btn("Run Daily Briefing Now").click()
    page.get_by_text("Synthetic snapshot replay", exact=False).first.wait_for()
    print("Briefing s", perf_counter() - start, flush=True)
    page.get_by_text("Slack previews and delivery history", exact=False).first.click()
    page.get_by_text("preview", exact=True).first.wait_for()
    page.set_viewport_size({"width": 390, "height": 844})
    capture("mobile")
    print("Browser errors", errors)
    assert not errors
    browser.close()
