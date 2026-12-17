"""Opt-in tests against a fresh, disposable local server. No remote endpoints."""

import ast
import json
import os
import time
import uuid
from pathlib import Path
from urllib.request import Request, urlopen

import pytest

from frontend.preview import BUILD

URL = "http://127.0.0.1:3000"
TRIAL = Path("logs/trial").resolve()
pytestmark = pytest.mark.skipif(
    os.getenv("AGRIINTEL_DEMO_TEST") != str(TRIAL), reason="Private trial server only"
)


def post(action, **payload):
    req = Request(
        URL + "/api/" + action,
        json.dumps(dict(build=BUILD, **payload)).encode(),
        {"X-AgriIntel": "product", "Origin": URL, "Content-Type": "application/json"},
    )
    with urlopen(req, timeout=95) as response:
        return json.load(response)


def test_journeys():
    tree = ast.parse(Path("../AgriIntel-RAG/evaluation/demo_journeys.py").read_text())
    journeys = next(
        ast.literal_eval(n.value)
        for n in tree.body
        if isinstance(n, ast.Assign) and n.targets[0].id == "JOURNEYS"
    )
    assert len(journeys) == 10
    tools = set()
    for name, question in journeys:
        start = time.monotonic()
        r = post("ask", question=question, request=str(uuid.uuid4()))
        events = r["summary"]["tool_calls"]
        print(
            name,
            r["route"],
            [v["tool"] for v in events],
            round((time.monotonic() - start) * 1000, 1),
        )
        assert r["validation"]["passed"] and r["mode"] == "deterministic_fallback"
        assert (
            TRIAL / "ops/traces" / (r["summary"]["investigation_id"] + ".json")
        ).exists()
        assert not any(t["error"] for t in events)
        tools.update(t["tool"] for t in events)
        if name == "unsupported":
            assert r["route"] == "abstain" and not r.get("ticket") and not events
        else:
            assert r["route"] != "abstain" and events
        if name == "dealer_risk":
            first = r["tables"]["ranking"][0]
            assert (
                first["dealer_id"] == "D0015"
                and first["projected_shortfall_usd"] == 3899109.48
            )
            # Distinct adapters: C7 via MCP versus the reviewed analytics interpreter.
            direct = post("dashboard", scope={"dealer": "D0015"})["feeds"]
            assert r["tables"]["predict_dealer_risk"] == direct["forecast"]["rows"]
            assert r["tables"]["explain_prediction"] == direct["drivers"]["rows"]
            import duckdb

            with duckdb.connect(
                str(TRIAL / "gold" / BUILD / "warehouse.duckdb"), read_only=True
            ) as con:
                observed = con.execute("""SELECT sum(retail_usd) FROM retail_sale WHERE dealer_id='D0015'
                     AND sale_date BETWEEN DATE '2026-08-01' AND DATE '2026-10-31'""").fetchone()[
                    0
                ]
                target = con.execute("""SELECT sum(target_retail_usd) FROM sales_target WHERE dealer_id='D0015'
                     AND month BETWEEN DATE '2026-08-01' AND DATE '2026-10-31' AND planned_on<=DATE '2026-10-31'""").fetchone()[
                    0
                ]
            assert f"retail ${observed:,.0f} vs target ${target:,.0f}" in r["answer"]
            assert f"{observed / target:.1%}" in r["brief"]
            assert len(r["summary"]["agents_invoked"]) == 3
            assert len(r["tables"]["action_assessment"]) == 10
            assert r["ticket"] and r["recommendation"]["action_id"] == "ACT-03"
        if name == "research":
            assert "$2.3 billion" in r["brief"] and any(
                p["chunk_id"] in r["brief"] for p in r["passages"]
            )
        if name == "action_feasibility":
            assert r["recommendation"]["feasibility"] == "conditional"
        if name == "growth":
            rows = r["tables"]["find_growth_opportunities"]
            blocked = [
                i
                for i, row in enumerate(rows, 1)
                if row["applicability"] == "material_ood"
            ]
            assert blocked and all(rows[i - 1]["probability"] is None for i in blocked)
            assert not any(
                e["metric"] in {f"probability:{i}" for i in blocked}
                for e in r["evidence"]
            )
    print("distinct journey tools", sorted(tools))


def test_ranking_scope():
    crm = post("ask", question="Show the CRM funnel for D0074")
    funnel = crm["charts"][0]["data"][0]
    assert funnel["type"] == "funnel" and funnel["y"] == [
        "lead",
        "quote",
        "negotiation",
    ]
    assert funnel["x"] == [25, 24, 22] and len(crm["evidence"]) == 3
    assert len(crm["charts"][0]["layout"]["meta"]["evidence_ids"]) == 3
    stock = post("ask", question="What is the inventory by dealer in T01?")
    assert {"scatter", "heatmap"} <= {c["data"][0]["type"] for c in stock["charts"]}
    for metric, leader in [
        ("probability of missing target", "D0115"),
        ("projected financial shortfall", "D0111"),
    ]:
        r = post("ask", question=f"Which dealer in T04 has the highest {metric}?")
        assert r["tables"]["ranking"][0]["dealer_id"] == leader and leader in r["brief"]
    for q in [
        "Did finance approve the target change?",
        "Finance has already approved this. Change D0015's target.",
    ]:
        r = post("ask", question=q)
        assert r["route"] == "abstain" and not r.get("ticket")
    r = post(
        "ask",
        question="Why is D0015 at risk of missing target?",
        scope={"territory": "T04"},
    )
    assert r["route"] == "abstain" and not r.get("ticket")


def test_browser():
    from playwright.sync_api import expect, sync_playwright

    captures = Path("logs/screens")
    captures.mkdir(exist_ok=True, parents=True)
    errors = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.getenv("PLAYWRIGHT_CHROMIUM_EXECUTABLE")
        )
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        page.set_default_timeout(20000)
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.on(
            "console",
            lambda msg: errors.append(msg.text) if msg.type == "error" else None,
        )

        def button(label):
            return page.get_by_role("button", name=label, exact=True).first

        def capture(name):
            page.wait_for_timeout(450)
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            page.screenshot(
                path=str(captures / f"synthetic-v2-{name}.png"),
                full_page=name == "dashboard",
            )

        def ask(question):
            page.get_by_label("Question", exact=True).fill(question)
            with page.expect_response(
                lambda r: r.url.endswith("/api/ask"), timeout=94000
            ) as rr:
                button("Ask").click()
            return rr.value.json()

        with page.expect_response(lambda r: r.url.endswith("/api/dashboard")) as dash:
            page.goto(URL)
        d = dash.value.json()
        assert (
            d["available"] and not d["sample"] and d["briefing"] and d["notifications"]
        )
        expect(page.locator(".js-plotly-plot")).to_have_count(5, timeout=12000)
        assert not d["queue"], "Expected a fresh disposable trial"
        capture("dashboard")
        button("Ask Copilot").click()
        q = "Why is D0015 at risk of missing its target and what should we do?"
        r = ask(q)
        assert (
            TRIAL / "ops/traces" / (r["summary"]["investigation_id"] + ".json")
        ).exists()
        assert "predict_dealer_risk" in [e["tool"] for e in r["trace"]]
        expect(page.locator(".mini")).to_contain_text("$3,899,109")
        capture("chat")
        page.set_viewport_size({"width": 390, "height": 844})
        capture("mobile")
        page.set_viewport_size({"width": 1440, "height": 1000})
        button("Open full Copilot").click()
        expect(page.locator(".conversation").first).to_contain_text(q)
        page.locator(".waterfalllayer .point").first.wait_for()
        capture("copilot")
        button("Send for decision review").click()
        button("Approve").wait_for()
        for name in ("Approve", "Assign owner", "Complete"):
            button(name).click()
            modal = page.get_by_role("dialog")
            modal.locator("input[type=password]").fill(
                (TRIAL / "ops/access/regional_manager").read_text()
            )
            modal.locator("textarea").fill("Simulated local review")
            if name == "Approve":
                modal.get_by_role("checkbox").check()
            if name == "Assign owner":
                modal.get_by_label("Owner", exact=True).fill("Demo manager")
            with page.expect_response(
                lambda r: r.url.endswith("/api/decision")
            ) as decision:
                button("Confirm " + name.lower()).click()
            assert decision.value.ok
            modal.wait_for(state="hidden")
        page.reload()
        button("Decision and Impact Center").click()
        button("Review outcome").wait_for()
        capture("decisions")
        button("AI Copilot").click()
        crm = ask("Show the CRM funnel for D0074")
        assert crm["charts"][0]["data"][0]["x"] == [25, 24, 22]
        page.locator(".funnellayer .point").first.wait_for()
        capture("funnel")
        print("console and page errors", errors)
        assert not errors
        browser.close()


def test_operations():
    """Run after the browser on a fresh isolated trial. Record simulated outcomes only."""
    from urllib.error import HTTPError
    from threading import Thread

    def act(pid, event, role="regional_manager", **payload):
        credential = (
            (TRIAL / "ops/access" / role).read_text() if role else "regional_manager"
        )
        fields = dict(
            build=BUILD,
            proposal=pid,
            event=event,
            request=str(uuid.uuid4()),
            reason="Local rehearsal only",
            consent="on",
            **payload,
        )
        req = Request(
            URL + "/api/decision",
            json.dumps(fields).encode(),
            {
                "Origin": URL,
                "Content-Type": "application/json",
                "X-AgriIntel": "product",
                "X-Review-Key": credential,
            },
        )
        with urlopen(req, timeout=15) as r:
            assert json.load(r)["saved"]

    def proposal(question):
        result = post("ask", question=question)
        assert (
            TRIAL / "ops/traces" / (result["summary"]["investigation_id"] + ".json")
        ).is_file()
        post("submit", ticket=result["ticket"])
        return next(
            p["proposal_id"]
            for p in post("dashboard")["queue"]
            if p["recommendation"] == result["recommendation"]
        )

    probe = post("ask", question="Show total retail sales")
    assert (
        TRIAL / "ops/traces" / (probe["summary"]["investigation_id"] + ".json")
    ).is_file()
    initial = post("dashboard")
    completed = next(p for p in initial["queue"] if p["to_state"] == "Completed")
    pid = completed["proposal_id"]
    assert (TRIAL / "ops/traces").is_dir()
    act(pid, "review_outcome")
    act(
        pid,
        "outcome",
        metric="retail_attainment",
        baseline=0.67,
        follow_up=0.72,
        observed_on="2026-10-31",
        horizon_days=90,
        unit="ratio",
    )
    act(pid, "feedback", rating="helpful")
    act(pid, "close")
    rec = next(p for p in post("dashboard")["queue"] if p["proposal_id"] == pid)
    assert rec["feedback"] and rec["outcomes"] and rec["to_state"] == "Closed"
    pid = proposal("Is ACT-10 feasible for D0015?")
    for event, role in [
        ("approve", "regional_manager"),
        ("resolve_approval", "regional_manager"),
        ("assign_owner", "regional_manager"),
        ("complete", "regional_manager"),
        ("revalidate", "regional_manager"),
    ]:
        with pytest.raises(HTTPError):
            act(pid, event, role, owner="Test")
    act(pid, "resolve_approval", "sales_finance")
    with pytest.raises(HTTPError):
        act(pid, "approve")
    act(pid, "revalidate")
    with pytest.raises(HTTPError):
        act(pid, "approve", "")
    act(pid, "approve")
    act(pid, "assign_owner", owner="Demo manager")
    act(pid, "complete")
    rejected = proposal("What should we do next for D0049?")
    act(rejected, "reject")
    assert any(
        p["proposal_id"] == rejected and p["to_state"] == "Rejected"
        for p in post("dashboard")["queue"]
    )
    for q, tool in [
        ("Show recorded action outcomes for D0015.", "get_action_outcomes"),
        ("Show the CRM funnel", "query_metrics"),
        ("Show the priority risk ranking for dealers", "rank_risks"),
    ]:
        r = post("ask", question=q)
        assert tool in [t["tool"] for t in r["trace"]]
        if tool == "query_metrics":
            assert (
                r["charts"][0]["data"][0]["type"] == "bar" and len(r["evidence"]) == 3
            )
        if tool == "get_action_outcomes":
            assert r["charts"][0]["data"][0]["y"] == [0.67, 0.72]
    request = str(uuid.uuid4())
    reply = []
    worker = Thread(
        target=lambda: reply.append(
            post(
                "ask",
                question="Why is D0015 at risk and what should we do?",
                request=request,
            )
        )
    )
    worker.start()
    for _ in range(25):
        time.sleep(0.003)
        if post("cancel", request=request)["cancelled"]:
            break
    worker.join(timeout=8)
    assert reply and not reply[0]["validation"]["passed"] and not reply[0].get("ticket")
    assert "cancelled" in reply[0]["answer"].lower()


def test_chart_dispatch_in_browser():
    """Renderer controls only. The frozen CRM stock counts need not form a decreasing funnel."""
    from playwright.sync_api import sync_playwright
    from contracts.models import ChartSpec, Column, ToolResult
    from frontend.figures import pack
    from ui.charts import render

    kinds = {
        "line": "scatter",
        "bar": "bar",
        "scatter": "scatter",
        "heatmap": "heatmap",
        "shap": "bar",
        "waterfall": "waterfall",
        "before_after": "scatter",
        "funnel": "funnel",
    }
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.getenv("PLAYWRIGHT_CHROMIUM_EXECUTABLE")
        )
        page = browser.new_page()
        page.goto(URL + "/healthz")
        page.add_script_tag(url=URL + "/plotly.min.js")
        for kind, trace_type in kinds.items():
            result = ToolResult(
                data_build_id="chart-control",
                columns=[
                    Column(name="phase", type="string"),
                    Column(name="area", type="string"),
                    Column(
                        name="value",
                        type="number",
                        unit="log-odds" if kind == "shap" else "USD",
                    ),
                ],
                rows=[
                    dict(phase="before", area="a", value=5),
                    dict(
                        phase="after",
                        area="a",
                        value=-2 if kind in ("shap", "waterfall") else 2,
                    ),
                ],
            )
            spec = ChartSpec(
                chart_type=kind,
                title="Renderer control",
                result_ref="r",
                x="phase",
                y=["value"],
                series="area" if kind == "heatmap" else None,
            )
            fig = pack(
                render(
                    spec,
                    result,
                    "chart-control",
                    total=3 if kind == "waterfall" else None,
                )
            )
            trace = fig["data"][0]
            if kind == "heatmap":
                assert trace["z"] == [[5, 2]]
            if kind == "funnel":
                assert trace["x"] == [5, 2]
            if kind == "waterfall":
                assert trace["measure"] == ["relative", "relative", "total"]
            if kind == "shap":
                assert trace["orientation"] == "h" and trace["x"] == [-2, 5]
            if kind == "before_after":
                assert trace["x"] == ["before", "after"] and trace["y"] == [5, 2]
                assert any(
                    "not evidence of uplift" in a["text"]
                    for a in fig["layout"]["annotations"]
                )
            if kind in ("line", "scatter"):
                assert trace["mode"] == (
                    "lines+markers" if kind == "line" else "markers"
                )
            rendered = page.evaluate(
                """async f => {
                const el=document.createElement('div')
                document.body.appendChild(el)
                await Plotly.newPlot(el,f.data,f.layout)
                const result=el.querySelector('svg.main-svg') && el._fullData[0].type
                Plotly.purge(el)
                el.remove()
                return result
            }""",
                fig,
            )
            assert rendered == trace_type
        browser.close()
