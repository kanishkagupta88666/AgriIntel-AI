"""Local boundary and Chromium checks using a disposable isolated test ledger."""

import os
import threading
from contextlib import contextmanager
from datetime import date, timedelta
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from frontend.server import DIST, Filters, Handler, Input, Product
from tests.e2e.fixture_entry import investigate
from tests.services.fixture_snapshot import make


@pytest.fixture
def sample(tmp_path):
    return Product(
        (
            Path(os.environ["PRODUCT_TEST_FIXTURE"])
            if os.getenv("PRODUCT_TEST_FIXTURE")
            else make(tmp_path)
        ),
        tmp_path / "ops.sqlite",
        sample=True,
        provider=investigate,
    )


def test_scope_and_ticket(sample):
    scoped = Filters(dealer="D0000")
    result = sample.handle(
        "ask", Input(build=sample.build, scope=scoped, question="Why?")
    )
    assert result["mode"] == "deterministic_fallback" and result["charts"]
    with pytest.raises(ValueError):
        sample.handle("submit", Input(build=sample.build, ticket=result["ticket"]))
    with pytest.raises(ValueError):
        sample.handle("decision", Input(build="other"))
    with pytest.raises(ValueError):
        Filters(through="2035-04-30").resolve(sample.cutoff)
    assert not sample.store.proposals()


@pytest.mark.parametrize("status", ["conditional", "infeasible", "verified"])
def test_approval_lock(sample, status):
    rec = investigate("why", Filters().resolve(sample.cutoff)).recommendation
    p = sample.store.submit(
        "new", rec.model_copy(update={"feasibility": status}), "tester"
    )
    b = Input(
        build=sample.build,
        proposal=p.proposal_id,
        event="approve",
        reason="Reviewed",
        request="a",
    )
    with pytest.raises(ValueError):
        sample.handle("decision", b)
    if status == "verified":
        sample.handle(
            "decision", b.model_copy(update={"event": "modify", "request": "m"})
        )
    with pytest.raises(ValueError):
        sample.handle("decision", b.model_copy(update={"consent": "on"}))
    assert sample.store.proposals()[0].to_state == "Proposed"


def test_defer_and_retry(sample):
    rec = investigate("why", Filters().resolve(sample.cutoff)).recommendation
    p = sample.store.submit("new", rec, "tester")
    b = Input(
        build=sample.build,
        proposal=p.proposal_id,
        event="defer",
        reason="Review",
        request="d",
        review=date.today() + timedelta(days=2),
    )
    sample.handle("decision", b)
    sample.handle("decision", b)
    assert len(sample.store.history(p.proposal_id)) == 2
    assert sample.store.proposals()[0].to_state == "Deferred"


def test_reject_unpaired_preview(sample, tmp_path):
    with pytest.raises(ValueError):
        Product(sample.root, tmp_path / "other.sqlite", repo=tmp_path, sample=True)


def test_browser(sample):
    from playwright.sync_api import expect, sync_playwright

    assert (DIST / "index.html").is_file(), "Build frontend first"
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.product = sample
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                executable_path=os.getenv("PLAYWRIGHT_CHROMIUM_EXECUTABLE")
            )
            page = browser.new_page()
            page.set_default_timeout(7500)
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.on(
                "console",
                lambda msg: errors.append(msg.text) if msg.type == "error" else None,
            )

            def button(name):
                return page.get_by_role("button", name=name, exact=True).first

            def capture(name):
                page.wait_for_timeout(400)
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
                if location := os.getenv("PRODUCT_CAPTURES"):
                    page.screenshot(
                        path=str(Path(location) / f"{name}.png"),
                        full_page=name not in {"embedded", "mobile-chat"},
                    )

            page.goto(f"http://127.0.0.1:{server.server_port}")
            page.locator(".js-plotly-plot").first.wait_for()
            for width, height in [
                (1920, 1080),
                (1440, 900),
                (1280, 800),
                (1024, 768),
                (390, 844),
            ]:
                page.set_viewport_size({"width": width, "height": height})
                page.evaluate("document.fonts.ready")
                assert page.evaluate(
                    """[...document.fonts].some(f=>f.family.includes('Inter Variable')&&f.status==='loaded')"""
                )
                capture(str(width))
            button("Chat").click()
            capture("mobile-chat")
            page.keyboard.press("Escape")
            button("Navigation").click()
            page.get_by_role("dialog").get_by_text("AI Copilot").click()
            page.get_by_label("Question", exact=True).wait_for()
            capture("phone-copilot")
            button("Navigation").click()
            page.get_by_role("dialog").get_by_text("Command Center").click()
            page.set_viewport_size({"width": 1440, "height": 950})
            button("Toggle sidebar").click()
            capture("collapsed")
            page.keyboard.press("Control+k")
            page.get_by_label("Search destinations", exact=True).fill("Inventory")
            page.get_by_role("dialog").get_by_text("Inventory health").click()
            page.get_by_text("Stock ledger").wait_for()
            capture("inventory")
            button("Notifications").click()
            page.get_by_text("Observed attainment alerts").wait_for()
            page.keyboard.press("Escape")
            button("Toggle sidebar").click()
            button("Commercial Command Center").click()
            page.get_by_label("Through", exact=True).select_option("2026-09-30")
            button("Apply filters").click()
            page.get_by_text("Jul 1 – Sep 30, 2026 · US dollars").first.wait_for()
            page.get_by_label("Territory", exact=True).select_option("T02")
            button("Apply filters").click()
            expect(page.locator(".kpis strong").first).to_have_text("$330.0K")
            page.get_by_label("Product family", exact=True).select_option("combine")
            button("Apply filters").click()
            expect(page.locator(".kpis strong").first).to_have_text("$300.0K")
            button("Reset filters").click()
            expect(page.locator(".kpis strong").first).to_have_text("$850.0K")
            # The synthetic sample has no forecast feed, so the outlook is absent: four charts, no tabs.
            page.wait_for_timeout(400)
            assert page.locator("main .js-plotly-plot").count() == 4
            page.locator(".scatterlayer .point").first.hover(force=True)
            page.locator(".hoverlayer").get_by_text("Exact $", exact=False).first.wait_for()
            page.get_by_role("button", name="Expand chart: Sales vs. Target").click()
            page.get_by_role("dialog").locator(".js-plotly-plot").wait_for()
            page.keyboard.press("Escape")
            page.get_by_label("Search table").last.fill("D0000")
            page.get_by_role("columnheader", name="Retail sales").last.click()
            with page.expect_download() as download:
                button("CSV").click()
            payload = download.value.path().read_text()
            assert (
                sample.build in payload
                and "D0000" in payload
                and "D0001" not in payload
            )
            button("D0000").click()
            button("Commercial Command Center").click()
            button("Chat").click()
            page.get_by_role("dialog").get_by_text(
                "D0000", exact=False
            ).first.wait_for()
            # A new conversation opens with a greeting only, never suggested questions.
            page.get_by_text("Hi! How can I help you today?").wait_for()
            assert page.locator(".starter button, .chips button").count() == 0
            page.get_by_label("Question", exact=True).fill("Why is D0000 at risk?")
            button("Ask").click()
            page.get_by_text("Fixture answer", exact=False).wait_for()
            page.evaluate("scrollTo(0,0)")
            capture("embedded")
            button("Open full Copilot").click()
            page.get_by_text("Fixture answer", exact=False).wait_for()
            capture("copilot")
            button("Review recommendation").click()
            page.get_by_text("Sent for review.").wait_for()
            button("Open Decision Center").click()
            button("Approve").click()
            page.get_by_role("textbox").fill("Verified with manager")
            page.get_by_role("checkbox").check()
            button("Confirm approve").click()
            button("Assign owner").wait_for()
            page.reload()
            page.locator(".js-plotly-plot").first.wait_for()
            button("Decision and Impact Center").click()
            button("Assign owner").wait_for()
            capture("decisions")
            for name, confirm in [
                ("Assign owner", "assign owner"),
                ("Complete", "complete"),
                ("Review outcome", "review outcome"),
            ]:
                button(name).click()
                if name == "Assign owner":
                    page.get_by_label("Owner", exact=True).fill("Demo manager")
                page.locator("textarea").fill("Test only")
                button("Confirm " + confirm).click()
            button("Outcome").click()
            for k, v in {
                "metric": "Units",
                "baseline": "2",
                "follow_up": "3",
                "unit": "units",
                "observed_on": str(date.today()),
                "horizon_days": "30",
            }.items():
                page.locator(f'input[name="{k}"]').fill(v)
            page.locator("textarea").fill("Test observation")
            button("Confirm outcome").click()
            page.get_by_text("History, impact and feedback").click()
            page.get_by_role("tab", name="Impact").click()
            page.locator(".js-plotly-plot").wait_for()
            capture("impact")
            page.get_by_role("tab", name="Feedback").click()
            button("Add feedback").click()
            page.locator("textarea").fill("Check evidence")
            button("Confirm feedback").click()
            page.get_by_role("tab", name="Feedback").click()
            page.get_by_text("Pending review").first.wait_for()
            for name in [
                "Risk and forecasts",
                "CRM conversion",
                "Market intelligence",
                "Growth opportunities",
                "Dealer performance",
            ]:
                button(name).click()
                page.get_by_role("heading", name=name, exact=True, level=1).wait_for()
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            button("Commercial Command Center").click()
            page.get_by_role(
                "button", name="Ask about this chart: Sales vs. Target"
            ).click()
            # The reloaded page restored the earlier conversation. A new chat starts clean.
            page.get_by_text("Why is D0000 at risk?").wait_for()
            button("New Chat").click()
            page.get_by_text("Hi! How can I help you today?").wait_for()
            page.get_by_label("Question", exact=True).fill("Explain this chart")
            button("Ask").click()
            expect(page.locator(".bubble > .answer").last).to_contain_text("101.2%")
            button("Open full Copilot").click()
            page.get_by_label("Question", exact=True).fill(
                "Which dealers are behind target?"
            )
            button("Ask").click()
            # One conversation: earlier turns remain, newest at the bottom. Wait for the
            # second answer itself: the first one also mentions the same dollar figure.
            expect(page.locator(".bubble > .answer")).to_have_count(2, timeout=30000)
            expect(page.locator(".bubble > .answer").nth(1)).to_contain_text("$120.0K")
            # Today's backend rejects the contract's new request fields once. The client then
            # remembers that for the tab, so a single 409 is the expected total.
            unexpected = [e for e in errors if "409" not in e]
            assert not unexpected and len(errors) <= 2, errors
            browser.close()
    finally:
        server.shutdown()
        server.server_close()


@contextmanager
def _app(sample, edit_dashboard=None, edit_ask=None):
    """The built app on a disposable server. Optional hooks reshape responses to try newer server fields."""
    from playwright.sync_api import sync_playwright

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.product = sample
    threading.Thread(target=server.serve_forever, daemon=True).start()
    calls = {"dashboard": [], "ask": [], "submit": []}
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                executable_path=os.getenv("PLAYWRIGHT_CHROMIUM_EXECUTABLE")
            )
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            page.set_default_timeout(7500)

            def intercept(route):
                name = route.request.url.rsplit("/", 1)[1]
                if name in calls:
                    calls[name].append(route.request.post_data_json)
                hook = {"dashboard": edit_dashboard, "ask": edit_ask}.get(name)
                if not hook:
                    return route.continue_()
                response = route.fetch()
                body = response.json()
                hook(body)
                route.fulfill(response=response, json=body)

            page.route("**/api/*", intercept)
            page.goto(f"http://127.0.0.1:{server.server_port}")
            page.locator(".js-plotly-plot").first.wait_for()
            yield page, calls
            browser.close()
    finally:
        server.shutdown()
        server.server_close()


def _button(page, name):
    return page.get_by_role("button", name=name, exact=True).first


def _ask(page, question):
    page.get_by_label("Question", exact=True).fill(question)
    _button(page, "Ask").click()


def test_new_chat_history_and_persistence(sample):
    from playwright.sync_api import expect  # noqa: F401

    with _app(sample) as (page, calls):
        _button(page, "Chat").click()
        _ask(page, "Why is D0000 at risk?")
        page.get_by_text("Fixture answer", exact=False).wait_for()
        _button(page, "Open full Copilot").click()
        history = page.get_by_role("navigation", name="Conversation history")
        history.get_by_role("button", name="Why is D0000 at risk?").wait_for()
        first_server = calls["ask"][-1].get("conversation", "")
        _button(page, "New Chat").click()
        page.get_by_text("Hi! How can I help you today?").wait_for()
        assert page.locator(".bubble").count() == 0
        _ask(page, "Which dealers are behind target?")
        page.locator(".bubble > .answer").first.wait_for()
        # The second conversation is independent: it did not send the first one's token.
        assert calls["ask"][-1].get("conversation", "") != first_server or not first_server
        assert history.get_by_role("button").count() == 2
        history.get_by_role("button", name="Why is D0000 at risk?").click()
        page.get_by_text("Fixture answer", exact=False).wait_for()
        assert page.locator(".mine").count() == 1
        # Survives navigation to another page and a reload.
        _button(page, "Inventory health").click()
        _button(page, "AI Copilot").click()
        page.get_by_text("Fixture answer", exact=False).wait_for()
        page.reload()
        page.locator(".js-plotly-plot").first.wait_for()
        _button(page, "AI Copilot").click()
        page.get_by_role("navigation", name="Conversation history").get_by_role(
            "button"
        ).first.wait_for()
        assert (
            page.get_by_role("navigation", name="Conversation history")
            .get_by_role("button")
            .count()
            == 2
        )
        stored = page.evaluate("localStorage.getItem('agri-conversations-v1')")
        assert "ticket" not in stored and "X-Review-Key" not in stored


def test_unknown_server_conversation_continues(sample):
    seen = []

    def restarted(body):
        seen.append(body.get("conversation"))
        if len(seen) > 1:
            body["conversation"] = "fresh-token"

    with _app(sample, edit_ask=restarted) as (page, calls):
        _button(page, "Chat").click()
        _ask(page, "Why is D0000 at risk?")
        page.locator(".bubble > .answer").first.wait_for()
        _ask(page, "And the next one?")
        page.get_by_text("no longer had the earlier context", exact=False).wait_for()
        assert page.locator(".mine").count() == 2


def test_apply_filters_makes_one_request(sample):
    from playwright.sync_api import expect

    with _app(sample) as (page, calls):
        loaded = len(calls["dashboard"])
        apply = _button(page, "Apply filters")
        assert apply.is_disabled()
        page.get_by_label("Territory", exact=True).select_option("T02")
        page.get_by_label("Product family", exact=True).select_option("combine")
        page.get_by_label("Reporting window", exact=True).select_option("6")
        page.wait_for_timeout(600)
        assert len(calls["dashboard"]) == loaded, "dropdowns must not fetch"
        page.get_by_text("Changes not applied yet").wait_for()
        expect_total = page.locator(".kpis strong").first.inner_text()
        # The question uses the applied scope, never the unapplied draft.
        _button(page, "Chat").click()
        _ask(page, "Why is D0000 at risk?")
        page.get_by_text("Fixture answer", exact=False).wait_for()
        assert calls["ask"][-1]["scope"]["territory"] == ""
        page.keyboard.press("Escape")
        apply.click()
        expect(page.locator(".applied")).to_contain_text("T02")
        assert len(calls["dashboard"]) == loaded + 1
        assert apply.is_disabled()
        assert page.locator(".kpis strong").first.inner_text() != expect_total
        _button(page, "Reset filters").click()
        expect(page.locator(".applied")).to_contain_text("All territories")
        # Back to a scope already fetched: served from the client cache.
        assert len(calls["dashboard"]) == loaded + 1


def test_dealer_options_follow_territory_without_fetching(sample):
    with _app(sample) as (page, calls):
        loaded = len(calls["dashboard"])
        everyone = page.get_by_label("Dealer", exact=True).locator("option").count()
        page.get_by_label("Territory", exact=True).select_option("T02")
        narrowed = page.get_by_label("Dealer", exact=True).locator("option").count()
        assert 1 < narrowed < everyone
        assert len(calls["dashboard"]) == loaded


def _recommendation(body, **extra):
    body["recommendation"] = {
        **body["recommendation"],
        "explanation": {
            "why": "Retail sales trail target for three months.",
            "evidence": [
                {"label": "Attainment", "value": "74.5%", "source": "dealers feed"}
            ],
            "benefit": {"text": "Close part of the gap", "projected": True, "amount_usd": 42000},
            "feasibility": {"status": "verified", "detail": "Stock is available."},
            "approvals": ["regional_manager"],
            "limitations": ["Simulated records."],
        },
        **extra,
    }


def test_recommendation_card_with_review_fields(sample):
    with _app(sample, edit_ask=_recommendation) as (page, calls):
        _button(page, "Chat").click()
        _ask(page, "Why is D0000 at risk?")
        page.get_by_text("Why this was suggested").wait_for()
        for text in [
            "Expected benefit (projected)",
            "Required approvals",
            "Feasibility",
            "Stock is available.",
        ]:
            page.get_by_text(text).first.wait_for()
        page.get_by_text("Evidence (1)").click()
        page.get_by_text("dealers feed", exact=False).wait_for()
        _button(page, "Review recommendation").click()
        page.get_by_text("Sent for review.").wait_for()
        assert len(calls["submit"]) == 1
        _button(page, "Open Decision Center").click()
        page.get_by_role("heading", name="Pending review").wait_for()
        page.get_by_text("Recommendations sent from the Copilot are reviewed here").wait_for()
        page.get_by_text("Evidence and explanation").first.wait_for()


def test_evidence_and_limitations_never_render_as_empty_bullets(sample):
    # A chat saved by an older build, or another server version, can hold evidence in other shapes.
    def older(body):
        _recommendation(body)
        ex = body["recommendation"]["explanation"]
        ex["evidence"] = [
            "Retail attainment 50.4% of target",
            {"metric": "risk_probability", "value": 0.928, "period_start": "2026-11-01", "period_end": "2027-01-31",
             "evidence_class": "provisional model forecast", "source_kind": "synthetic data"},
            {"label": "", "value": None, "source": ""},
        ]
        ex["limitations"] = ["Synthetic data.", {"text": "Exposure is not a benefit."}, ""]

    with _app(sample, edit_ask=older) as (page, calls):
        _button(page, "Chat").click()
        _ask(page, "Why is D0000 at risk?")
        page.get_by_text("Evidence (2)").click()
        page.get_by_text("Retail attainment 50.4% of target").wait_for()
        page.get_by_text("risk probability: 0.93 (2026-11-01 – 2027-01-31)", exact=False).wait_for()
        page.get_by_text("Limitations (2)").first.click()
        page.get_by_text("Exposure is not a benefit.").wait_for()
        items = page.locator(".rec-card li").all_inner_texts()
        assert len(items) == 2 and all(t.strip() for t in items)


def test_recommendation_blocked_states(sample):
    def blocked(body):
        _recommendation(
            body,
            reviewable=False,
            review_blockers=["Finance approval is still missing."],
        )

    with _app(sample, edit_ask=blocked) as (page, calls):
        _button(page, "Chat").click()
        _ask(page, "Why is D0000 at risk?")
        page.get_by_text("Finance approval is still missing.").wait_for()
        assert _button(page, "Review recommendation").is_disabled()
        assert not calls["submit"]

    def hosted(body):
        _recommendation(body, reviewable=True)
        body.pop("ticket", None)  # what the hosted demo does

    with _app(sample, edit_ask=hosted) as (page, calls):
        _button(page, "Chat").click()
        _ask(page, "Why is D0000 at risk?")
        page.get_by_text("Hosted previews are read-only", exact=False).wait_for()
        assert _button(page, "Review recommendation").is_disabled()


def _legacy(body):
    """What a server from before the review contract returned: no explanation or review gating fields."""
    rec = body.get("recommendation") or {}
    for key in ("explanation", "reviewable", "review_blockers"):
        rec.pop(key, None)
        body.pop(key, None)


def test_recommendation_without_new_fields_keeps_legacy_button(sample):
    with _app(sample, edit_ask=_legacy) as (page, calls):
        _button(page, "Chat").click()
        _ask(page, "Why is D0000 at risk?")
        page.get_by_text("Fixture answer", exact=False).wait_for()
        assert page.get_by_text("Why this was suggested").count() == 1
        assert not _button(page, "Send for decision review").is_disabled()


def test_decision_center_empty_state(sample):
    with _app(sample) as (page, calls):
        _button(page, "Decision and Impact Center").click()
        page.get_by_text("Recommendations sent from the Copilot are reviewed here").wait_for()
        page.get_by_text("No recommendations yet").wait_for()
        page.get_by_text("choose Review recommendation", exact=False).wait_for()
        assert page.get_by_text("Your private practice workspace").count() == 0


def _queue(body):
    body["decision_mode"] = "sandbox"
    body["sample"] = False
    body["queue"] = [
        {
            "proposal_id": "P1",
            "to_state": "Proposed",
            "recommendation": None,
            "needs_revalidation": False,
            "history": [],
            "outcomes": [],
            "feedback": [],
            "dealer_id": "D0000",
            "dealer_name": "Prairie Equipment",
            "issue": "Retail sales are 25% below target.",
            "action_id": "ACT-01",
            "action_name": "Dealer outreach plan",
            "explanation": {"why": "Three months behind.", "evidence": [{"label": "Attainment", "value": "74.5%"}]},
            "priority": "High",
            "estimated_impact": {"amount_usd": 42000, "label": "Projected"},
            "status": "Pending review",
            "approvals": [{"name": "regional_manager", "status": "pending"}],
            "outcome": None,
            "sandbox": True,
            "allowed_events": ["approve", "reject", "defer"],
        },
        {
            "proposal_id": "P2",
            "to_state": "OutcomeReview",
            "recommendation": None,
            "needs_revalidation": False,
            "history": [],
            "outcomes": [],
            "feedback": [],
            "dealer_id": "D0001",
            "issue": "Aged stock.",
            "action_id": "ACT-02",
            "action_name": "Transfer stock",
            "status": "Outcome review",
            "approvals": [],
            "outcome": {"metric": "Units", "baseline": 2, "follow_up": 3},
            "allowed_events": ["outcome"],
        },
    ]


def test_decision_center_items_and_sandbox(sample):
    with _app(sample, edit_dashboard=_queue) as (page, calls):
        _button(page, "Decision and Impact Center").click()
        page.get_by_text("Your private practice workspace", exact=False).wait_for()
        page.get_by_text("Estimated impact (Projected)", exact=False).wait_for()
        page.get_by_text("Simulated outcome (entered by reviewer)").wait_for()
        for section in ["Pending review", "Decisions made", "Outcomes"]:
            page.get_by_role("heading", name=section).wait_for()
        assert page.get_by_role("button", name="Assign owner").count() == 0
        _button(page, "Approve").click()
        assert page.get_by_label("Manager review key").count() == 0
        page.keyboard.press("Escape")
        _button(page, "Outcome").click()
        for label in ["Metric", "Baseline", "Follow up", "Unit", "Observed date", "Horizon (days)"]:
            page.get_by_label(label, exact=True).wait_for()


def test_decision_keys_asked_outside_sandbox(sample):
    def queue(body):
        _queue(body)
        body.pop("decision_mode")

    with _app(sample, edit_dashboard=queue) as (page, calls):
        _button(page, "Decision and Impact Center").click()
        _button(page, "Approve").click()
        page.get_by_label("Manager review key").wait_for()


def test_briefing_status_in_notifications(sample):
    def status(body):
        body["briefing_status"] = {
            "timezone": "America/Chicago",
            "schedule": "Weekdays 08:00",
            "last_run": "2026-12-18T14:00:00+00:00",
            "last_status": "delivered",
            "delivered_to_slack": False,
            "delivery_detail": "Slack returned an error.",
            "latest_brief": "Retail sales are on plan.",
            "next_scheduled_text": "Mon 22 Dec, 08:00 CST",
        }

    with _app(sample, edit_dashboard=status) as (page, calls):
        _button(page, "Notifications").click()
        page.get_by_text("Not delivered to Slack.", exact=False).wait_for()
        page.get_by_text("Slack returned an error.", exact=False).wait_for()
        page.get_by_text("Next briefing: Mon 22 Dec, 08:00 CST (US Central)").wait_for()
        page.get_by_text("Retail sales are on plan.").wait_for()

    def never(body):
        body["briefing_status"] = {"last_run": None, "schedule": "Weekdays 08:00"}

    with _app(sample, edit_dashboard=never) as (page, calls):
        _button(page, "Notifications").click()
        page.get_by_text("No briefing has run yet").wait_for()


def test_demo_boundary(sample):
    import base64
    from http.client import HTTPConnection

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.product = sample
    server.demo = os.urandom(32)
    server.domain = "review.example.org"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        headers = {
            "Host": server.domain,
            "Origin": "https://" + server.domain,
            "X-AgriIntel": "product",
        }

        def request(action):
            conn = HTTPConnection("127.0.0.1", server.server_port, timeout=10)
            conn.request("POST", "/api/" + action, "{}", headers)
            response = conn.getresponse()
            response.read()
            conn.close()
            return response.status

        assert request("dashboard") == 401
        headers["Authorization"] = (
            "Basic " + base64.b64encode(b"review:" + server.demo).decode()
        )
        assert request("dashboard") == 200
        for action in ["submit", "decision", "scenario"]:
            assert request(action) == 403
        headers["Origin"] = "https://other.example.org"
        assert request("dashboard") == 403
    finally:
        server.shutdown()
        server.server_close()


def test_mixed_evidence(sample):
    original = sample.provider

    def mixed(*args):
        response = original(*args)
        result = response.results["r1"]
        result.evidence[0] = result.evidence[0].model_copy(
            update={"data_build_id": "old"}
        )
        return response

    sample.provider = mixed
    with pytest.raises(ValueError):
        sample.handle("ask", Input(build=sample.build, question="Why?"))
    assert not sample.pending


def test_no_external_alert_transport():
    from automation.alerts import _post

    for url in ["file:///tmp/private", "https://example.org/services/a/b/c"]:
        with pytest.raises(ValueError):
            _post(url, b"{}")


def test_service_chart_selection():
    """Rows are ranked by the measure before the cut, whatever order the feed uses."""
    from contracts.models import Column, ToolResult
    from frontend.figures import VIEWS, service_charts

    for name, (feed, x, y, _, predicted, limit, complete, _focus) in VIEWS.items():
        result = ToolResult(
            data_build_id="fixture-build-001",
            columns=[Column(name=x, type="string"), Column(name=y, type="number")],
            rows=[{x: str(i), y: i} for i in range(11)],
        )
        fig = dict(service_charts({feed: result}))[name]
        bars = fig["data"][0]
        assert bars["orientation"] == "h"
        assert len(bars["x"]) == min(limit, 11)
        assert bars["x"] == sorted(bars["x"], reverse=True)
        assert bars["x"][0] == 10  # the largest, though it was the last row of the feed
        assert fig["layout"]["yaxis"]["categoryarray"] == bars["y"]
        assert bool(bars["marker"].get("pattern", {}).get("shape")) == predicted
        note = fig["layout"]["meta"]["note"]
        assert ("among the" in note) == (not complete)
        result.rows[1][x] = result.rows[0][x]
        assert name not in dict(service_charts({feed: result}))


def test_risk_views_ignore_the_stored_rank():
    from contracts.models import Column, ToolResult
    from frontend.figures import service_charts

    rows = [
        {"rank": 1, "dealer_id": "D1", "projected_shortfall_usd": 3.9e6, "risk_probability": 0.60},
        {"rank": 2, "dealer_id": "D2", "projected_shortfall_usd": 2.6e6, "risk_probability": 0.95},
        {"rank": 3, "dealer_id": "D3", "projected_shortfall_usd": 3.03e6, "risk_probability": 0.80},
    ] + [
        {"rank": 4 + i, "dealer_id": f"E{i}", "projected_shortfall_usd": 1e5 + i, "risk_probability": 0.1}
        for i in range(10)
    ]
    # The feed's own rank puts D2 second, yet D3 is larger in dollars.
    cols = [Column(name="dealer_id", type="string")] + [
        Column(name=n, type="number", unit=u)
        for n, u in (("projected_shortfall_usd", "USD"), ("risk_probability", "probability"), ("rank", None))
    ]
    feed = ToolResult(data_build_id="b", columns=cols, rows=rows)
    charts = dict(service_charts({"risks": feed}))
    dollars = charts["risk"]["data"][0]
    assert dollars["y"][:3] == ["D1", "D3", "D2"] and len(dollars["y"]) == 8
    assert dollars["x"] == sorted(dollars["x"], reverse=True)
    chance = charts["probability"]["data"][0]
    assert chance["y"][:3] == ["D2", "D3", "D1"]
    assert "top 8 of 13 dealers" in charts["risk"]["layout"]["meta"]["note"]


def test_reject_unpinned_workflow(tmp_path, monkeypatch):
    from frontend.agent_runtime import connect

    monkeypatch.setattr("subprocess.check_output", lambda *args, **kwargs: "other")

    checkout = Path(__file__).resolve().parents[2]
    with pytest.raises(ValueError):
        connect(checkout, tmp_path, tmp_path)


def test_chart_selection(sample):
    d = sample.handle("dashboard", Input())
    chart = d["charts"]["Retail"]
    body = Input(build=d["build"], question="Explain this chart", chart=chart["ref"])
    assert "101.2%" in sample.handle("ask", body)["answer"]
    assert (
        sample.handle(
            "ask", body.model_copy(update={"scope": Filters(territory="T02")})
        )["route"]
        == "abstain"
    )
    assert (
        sample.handle(
            "ask", body.model_copy(update={"question": "Why 108.5% attainment?"})
        )["route"]
        == "abstain"
    )
    assert not sample.pending


def _overview(sample):
    return sample.handle("dashboard", Input())


def test_overview_chart_set_and_totals(sample):
    """The five contract charts agree with the KPI totals. Heatmap and scatter are gone."""
    d = _overview(sample)
    charts = d["charts"]
    assert {"Retail", "regions", "gaps", "aging"} <= set(charts)
    assert "map" not in charts and "stock" not in charts
    kpis = d["feeds"]["kpis"]["rows"][0]
    actual, target = charts["regions"]["data"]
    assert actual["name"] == "Actual sales" and target["name"] == "Target"
    assert round(sum(actual["y"]), 2) == kpis["retail_revenue_usd"]
    assert round(sum(v for v in target["y"] if v is not None), 2) == kpis["target_retail_usd"]
    line = {t["name"]: t["y"] for t in charts["Retail"]["data"]}
    assert round(sum(line["Actual sales"]), 2) == kpis["retail_revenue_usd"]
    gaps = charts["gaps"]["data"][0]
    assert gaps["orientation"] == "h" and len(gaps["x"]) <= 8
    assert gaps["x"] == sorted(gaps["x"], reverse=True)
    assert charts["regions"]["layout"]["meta"]["focus"] == "territory"
    assert charts["gaps"]["layout"]["meta"]["focus"] == "dealer"
    # No product-level history feed in the sample: the outlook is omitted rather than invented.
    assert "outlook" not in charts


def _feeds(forecasts):
    from types import SimpleNamespace as NS

    months = [
        {"period_start": f"2025-{m:02d}-01", "period_end": f"2025-{m:02d}-28", "is_complete": True,
         "retail_revenue_usd": 100.0 * m}
        for m in range(1, 13)
    ]
    dealers = [{"dealer_id": f"D{i}"} for i in range(3)]
    risks = [
        {"dealer_id": f"D{i}", "forecast_revenue_usd": v, "window_start": "2026-01-01", "window_end": "2026-03-31"}
        for i, v in enumerate(forecasts)
    ]
    return {"history": NS(rows=months), "risks": NS(rows=risks), "dealers": NS(rows=dealers)}


def test_outlook_sums_equal_windows_and_omits_when_unsound():
    from types import SimpleNamespace as NS

    from frontend.figures import outlook_chart

    scope = NS(product_family=None)
    fig = outlook_chart(_feeds([10.5, 20.25, 30.0]), scope)
    actual, forecast = fig["data"]
    assert [v for v in actual["y"] if v is not None] == [600.0, 1500.0, 2400.0, 3300.0]
    assert [v for v in forecast["y"] if v is not None] == [60.75]
    assert "provisional" in forecast["name"].lower()
    assert "3 of 3 dealers" in fig["layout"]["meta"]["note"]
    assert "error_y" not in forecast
    assert outlook_chart(_feeds([10.5, 20.25, 30.0]), NS(product_family="combine")) is None
    assert outlook_chart(_feeds([10.5, 20.25, None]), scope) is None
    short = _feeds([1.0, 2.0])
    assert outlook_chart(short, scope) is None
