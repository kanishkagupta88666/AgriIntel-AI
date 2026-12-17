"""Dashboard -> dealer -> investigation -> chart -> recommendation -> human decision -> persistent history, in a real browser.

The warehouse is the invented fixture snapshot and the investigation backend is the labelled stand-in in fixture_entry.py,
because the real workflow cannot yet produce a recommendation (see the session report). The dashboard numbers are checked
against independent SQL on the same warehouse.
"""
from datetime import date

import pytest

from contracts.models import Scope
from tests.e2e.conftest import SHOTS, server, shot
from tests.services import fixture_snapshot
from tests.ui.test_data import independent
from ui.components import fmt_value

ENTRY = {"AGRIINTEL_INVESTIGATE_ENTRY": "fixture_entry:investigate"}


@pytest.fixture
def root(tmp_path):
    return fixture_snapshot.make(tmp_path)


def go(page, label):
    title = {"Decision & Impact": "Decision and Impact Center", "Command Center": "Commercial Command Center"}.get(label, label)
    page.get_by_role("button", name=title, exact=True).click()


def kpi(page, label):
    return page.locator('[data-testid="stMetric"]', has_text=label).first.locator('[data-testid="stMetricValue"]').inner_text()


def test_full_workflow_and_persistence_across_reload_and_restart(page, root):
    want = independent(root, Scope(as_of_date=date(2026, 10, 31)))
    with server(root, **ENTRY) as url:
        page.goto(url)
        page.get_by_text("Headline:").wait_for()
        assert kpi(page, "Retail revenue") == fmt_value(want["rev"], "USD")
        assert kpi(page, "Projected shortfall") == "Unavailable"
        page.locator(".js-plotly-plot").first.wait_for()
        shot(page, "01_command_center_fixture")

        page.get_by_role("button", name="Investigate").first.click()            # dealer selection
        page.get_by_label("Ask a question").wait_for()
        assert "D00" in page.get_by_label("Ask a question").input_value()
        page.get_by_text("dealer=D00").first.wait_for()                            # filter carried across
        page.get_by_role("button", name="Ask", exact=True).click()
        page.get_by_text("Fixture answer").wait_for()
        page.get_by_text("Mode: deterministic_fallback").wait_for()
        page.locator(".js-plotly-plot").first.wait_for()                           # chart
        page.get_by_text("Recommendation", exact=True).first.wait_for()
        assert page.get_by_text("Recommendation", exact=True).count() >= 1
        trace = page.get_by_text("Execution trace")
        trace.first.wait_for()
        assert trace.count() == 1
        assert page.locator("details", has_text="Execution trace").first.get_attribute("open") is None   # collapsed
        shot(page, "02_copilot_answer_fixture")

        page.get_by_role("button", name="Send to Decision & Impact").click()
        page.get_by_text("Added to the approval queue").wait_for()
        go(page, "Decision & Impact")
        page.get_by_label("Reason", exact=True).fill("numbers verified")
        page.get_by_role("button", name="Approve", exact=True).click()
        page.get_by_text("Saved: Proposed → Approved").wait_for()
        page.get_by_role("button", name="Assign owner and start").wait_for()
        page.get_by_role("button", name="Approve", exact=True).wait_for(state="detached")
        page.get_by_role("tab", name="Impact").click()
        page.get_by_text("No measured outcome", exact=False).wait_for()
        page.get_by_role("tab", name="History").click()
        page.locator('[data-testid="stMain"]').evaluate("el=>el.scrollTop=0")
        page.wait_for_timeout(400)
        shot(page, "03_decision_saved_fixture")

        page.reload()                                                              # reload keeps the decision
        go(page, "Decision & Impact")
        page.get_by_text("numbers verified").wait_for()

    with server(root, **ENTRY) as url:                                             # a new server process: restart
        page.goto(url)
        go(page, "Decision & Impact")
        page.get_by_text("numbers verified").wait_for()
        assert "Approved" in page.locator("body").inner_text()
        shot(page, "04_history_after_restart_fixture")


def test_filters_are_consistent_across_panels_and_navigation(page, root):
    want = independent(root, Scope(as_of_date=date(2026, 10, 31)))
    with server(root, **ENTRY) as url:
        page.goto(url)
        page.get_by_text("Headline:").wait_for()
        before = kpi(page, "Retail revenue")
        page.get_by_label("Territory").click()
        page.get_by_role("option", name="T02").click()
        page.get_by_text("territory=T02").first.wait_for()
        from playwright.sync_api import expect
        revenue = page.locator('[data-testid="stMetric"]', has_text="Retail revenue").first.locator('[data-testid="stMetricValue"]')
        expect(revenue).not_to_have_text(before)
        expect(revenue).not_to_be_empty()
        after = kpi(page, "Retail revenue")
        assert after != before and before == fmt_value(want["rev"], "USD")
        go(page, "AI Copilot")
        page.get_by_text("territory=T02").first.wait_for()                         # same scope in the Copilot
        go(page, "Command Center")
        page.get_by_text("territory=T02").first.wait_for()
        expect(revenue).to_have_text(after)
        assert kpi(page, "Retail revenue") == after


def test_failed_backend_request_shows_an_error_and_retry(page, root):
    with server(root, **ENTRY) as url:
        page.goto(url)
        go(page, "AI Copilot")
        page.get_by_label("Ask a question").fill("FAIL please")
        page.get_by_role("button", name="Ask", exact=True).click()
        page.get_by_text("fixture backend refused the request").wait_for()
        page.get_by_role("button", name="Retry").wait_for()
        shot(page, "05_copilot_backend_error_fixture")


def test_no_snapshot_shows_empty_states_in_every_workspace(page, tmp_path):
    with server(tmp_path) as url:
        page.goto(url)
        page.get_by_text("No snapshot published").first.wait_for()
        go(page, "AI Copilot")
        page.get_by_text("Copilot not available").wait_for()
        go(page, "Decision & Impact")
        page.get_by_text("Decision store not available").wait_for()
        assert "$" not in page.locator('[data-testid="stMain"]').inner_text()
        shot(page, "06_no_snapshot")


def test_monitoring_replay_and_mobile(page, root):
    with server(root) as url:
        page.goto(url)
        page.locator(".js-plotly-plot").first.wait_for()
        page.get_by_text("Morning briefing and alerts", exact=True).click()
        page.get_by_role("button", name="Prepare scoped briefing").click()
        page.get_by_text("AgriIntel AI morning brief").first.wait_for()
        page.get_by_text("Historical replay · observations only", exact=True).click()
        page.get_by_role("button", name="Replay period").click()
        page.get_by_text("Simulated history through").wait_for()
        page.set_viewport_size({"width": 390, "height": 844})
        page.locator('[data-testid="stMain"]').evaluate("el => el.scrollTop = 0")
        page.wait_for_timeout(700)
        assert page.locator('[data-testid="stMain"]').evaluate("el => el.scrollWidth <= el.clientWidth + 1")
        assert not page.locator('[data-testid="stException"]').count()
        shot(page, "07_mobile_fixture")


def test_chart_hover_export_and_provenance(page, root):
    with server(root) as url:
        page.goto(url)
        plot = page.locator(".js-plotly-plot").first
        plot.scroll_into_view_if_needed()
        point = plot.locator(".scatterlayer .point").first
        point.wait_for()
        point.hover(force=True)
        plot.locator(".hoverlayer").get_by_text("USD", exact=False).first.wait_for(timeout=5000)
        shot(page, "08_hover_fixture")
        page.get_by_text("Data table", exact=True).first.click()
        with page.expect_download() as capture:
            page.get_by_text("Download data (CSV)", exact=True).first.click()
        download = capture.value
        assert "fixture-build-001" in download.suggested_filename
        assert "fixture-build-001" in download.path().read_text()
        page.get_by_text("Data health and provenance", exact=True).click()
        page.get_by_text("Independent validation", exact=True).first.wait_for()
        panel = page.locator("details", has_text="Data health and provenance").first
        panel.get_by_text("Model approval and statistical realism", exact=True).wait_for()
        page.wait_for_timeout(350)
        panel.evaluate("el=>el.scrollIntoView({block: \"center\"})")
        shot(page, "09_provenance_fixture")
