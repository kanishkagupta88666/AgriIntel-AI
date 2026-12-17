"""Opt-in integration checks against the sealed preview on port 3000."""

import csv
import io
import json
import os
import subprocess
from pathlib import Path
from time import perf_counter

import duckdb
import pytest

from frontend.preview import BUILD
from frontend.server import Input

CHROME = os.getenv("PLAYWRIGHT_CHROMIUM_EXECUTABLE")
URL = os.getenv("AGRIINTEL_TEST_URL", "http://127.0.0.1:3000")
HEADERS = {"X-AgriIntel": "product"}
CUTOFF = "2026-10-31"


@pytest.mark.parametrize("value", [True, "2", float("inf"), float("nan"), 16])
def test_scenario_rejects_invalid_price_change(value):
    with pytest.raises(ValueError):
        Input(price_change=value)


@pytest.fixture
def frozen():
    root = os.getenv("AGRIINTEL_TEST_PREVIEW")
    repo = os.getenv("AGRIINTEL_TEST_RUNTIME")
    if not root or not repo:
        pytest.skip("Set AGRIINTEL_TEST_PREVIEW and AGRIINTEL_TEST_RUNTIME")
    return Path(root), Path(repo)


def reference(repo, root):
    """Query reviewed services directly, bypassing the Product adapter."""
    script = """
import json
from contracts.models import Scope
from services import commercial, metrics, opportunities, predictions

point = Scope(as_of_date="2026-10-31")
dealer = point.model_copy(update={"dealer_id": "D0000"})
scoped = point.model_copy(update={"territory_id": "T02", "product_family": "combine"})
sales_scope = Scope(as_of_date="2026-10-31", period_start="2026-08-01", period_end="2026-10-31")
forecast = predictions.predict_dealer_risk(dealer)
def wire(result):
    return result.model_dump(mode="json")
print(json.dumps({
    "sales": wire(metrics.get_sales_metrics(sales_scope, "month")),
    "dealers": wire(metrics.get_dealer_performance(sales_scope)),
    "inventory": wire(metrics.get_inventory_health(point)),
    "risks": wire(predictions.rank_risks(point, 120)),
    "priorities": wire(commercial.rank_priorities(point, 120)),
    "demand": wire(commercial.forecast_demand(point)),
    "scoped_demand": wire(commercial.forecast_demand(scoped)),
    "growth": wire(opportunities.list_growth_opportunities(point)),
    "historical": wire(opportunities.historical_review(point)),
    "forecast": wire(forecast),
    "drivers": wire(predictions.explain_prediction(forecast.rows[0]["prediction_id"])),
    "scenario": wire(opportunities.simulate_scenario(point, 2.0, 1.0)),
}))
"""
    return json.loads(subprocess.check_output(
        [repo / ".venv/bin/python", "-c", script], cwd=repo,
        env={**os.environ, "AGRIINTEL_DATA_ROOT": str(root)}, text=True,
    ))


def test_v2_chromium(frozen):
    from playwright.sync_api import expect, sync_playwright

    root, repo = frozen
    captures = os.getenv("PRODUCT_V2_CAPTURES")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=CHROME)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.set_default_timeout(25000)
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)

        def button(name):
            return page.get_by_role("button", name=name, exact=True).first

        def nav(name):
            button(name).click()
            expect(page.get_by_role("heading", name=name, level=1, exact=True)).to_be_visible()

        def capture(name):
            page.evaluate("document.fonts.ready")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            if captures:
                page.screenshot(path=str(Path(captures) / f"synthetic-v2-{name}.png"))

        def request(action, body, ok=True):
            r = page.request.post(URL + "/api/" + action, headers=HEADERS, data=body)
            assert r.ok == ok, r.text()
            return r.json()

        start = perf_counter()
        with page.expect_response(lambda r: r.url.endswith("/api/dashboard"), timeout=90000) as response:
            page.goto(URL)
        d = response.value.json()
        page.locator(".js-plotly-plot").first.wait_for()
        cold = perf_counter() - start
        start = perf_counter()
        page.reload()
        page.locator(".js-plotly-plot").first.wait_for()
        warm = perf_counter() - start
        print(f"Command Center first visible chart: {cold:.2f}s initial scope, {warm:.2f}s cached scope")
        assert d["build"] == BUILD and not d["sample"] and d["date"] == CUTOFF
        expect(page.locator("footer")).to_contain_text("Synthetic demonstration data")
        capture("command-desktop")
        assert page.evaluate(
            "[...document.fonts].some(f => f.family.includes('Inter Variable') && f.status === 'loaded')"
        )
        page.get_by_title("View data health").click()
        expect(page.get_by_role("dialog")).to_contain_text("marts-3a0ed2a85d-3dbd6594")
        expect(page.get_by_role("dialog")).to_contain_text("d25be7d")
        page.keyboard.press("Escape")
        expect(page.get_by_title("View data health")).to_be_focused()
        page.get_by_role("tab", name="Wholesale").click()
        page.locator(".legendtext", has_text="Wholesale").wait_for()
        page.get_by_role("tab", name="Retail").click()
        page.locator(".scatterlayer .point").first.hover(force=True)
        expect(page.locator(".hoverlayer")).to_contain_text("USD")
        button("Expand").click()
        page.get_by_role("dialog").locator(".js-plotly-plot").wait_for()
        page.keyboard.press("Escape")

        expected = reference(repo, root)
        for key in ("sales", "dealers", "inventory", "risks", "priorities", "demand", "growth", "historical"):
            assert d["feeds"][key]["rows"] == expected[key]["rows"]
            assert d["feeds"][key]["warnings"] == expected[key]["warnings"]
        with duckdb.connect(str(root / "gold" / BUILD / "warehouse.duckdb"), read_only=True) as con:
            date_window = "BETWEEN DATE '2026-08-01' AND DATE '2026-10-31'"
            retail = float(con.execute(f"SELECT sum(retail_usd) FROM retail_sale WHERE sale_date {date_window}").fetchone()[0])
            wholesale = float(con.execute(f"SELECT sum(invoice_usd) FROM wholesale_shipment WHERE received_on {date_window}").fetchone()[0])
            target = float(con.execute(f"SELECT sum(target_retail_usd) FROM sales_target WHERE month {date_window} AND planned_on <= DATE '2026-10-31'").fetchone()[0])
            stock = con.execute("SELECT count(*) FROM inventory_snapshot WHERE snapshot_date = DATE '2026-10-25'").fetchone()[0]
            scoped = float(con.execute(f"""
                SELECT sum(s.retail_usd) FROM retail_sale s JOIN dealer d USING (dealer_id)
                JOIN equipment_unit e USING (unit_id) JOIN product p USING (product_id)
                WHERE s.sale_date {date_window} AND d.territory_id='T02' AND p.product_family='combine'
            """).fetchone()[0])
        print(f"Independent warehouse retail={retail:.2f} wholesale={wholesale:.2f} target={target:.2f} stock={stock} scoped_retail={scoped:.2f}")
        kpis = d["feeds"]["kpis"]["rows"][0]
        assert kpis["retail_revenue_usd"] == pytest.approx(retail, abs=.005)
        assert kpis["wholesale_revenue_usd"] == pytest.approx(wholesale, abs=.005)
        assert kpis["target_retail_usd"] == pytest.approx(target, abs=.005)
        assert kpis["retail_attainment"] == pytest.approx(retail / target)
        assert sum(x["units_on_hand"] for x in d["feeds"]["inventory"]["rows"]) == stock
        assert d["charts"]["Retail"]["data"][0]["y"] == [r["retail_revenue_usd"] for r in expected["sales"]["rows"]]

        page.get_by_label("Territory", exact=True).select_option("T02")
        page.get_by_label("Product family", exact=True).select_option("combine")
        expect(page.locator(".kpis strong").first).to_have_text(f"${scoped:,.0f}")
        filtered = request("dashboard", {"scope": {"territory": "T02", "family": "combine"}})
        assert filtered["feeds"]["demand"]["rows"] == expected["scoped_demand"]["rows"]
        assert "risks" not in filtered["feeds"]
        button("Reset filters").click()
        expect(page.locator(".kpis strong").first).to_have_text(f"${retail:,.0f}")
        page.locator("section.panel").filter(has=page.get_by_role("heading", name="Dealer performance", exact=True)).get_by_label("Search table").fill("D0000")
        with page.expect_download() as downloaded:
            button("CSV").click()
        rows = list(csv.DictReader(io.StringIO(downloaded.value.path().read_text())))
        assert len(rows) == 1 and rows[0]["data_build_id"] == BUILD
        assert rows[0]["dealer_id"] == "D0000"
        button("D0000").click()
        expect(page.get_by_role("heading", name="Dealer D0000")).to_be_visible()
        nav("Risk and forecasts")
        expect(page.get_by_role("heading", name="Dealer forecast", exact=True)).to_be_visible()
        expect(page.get_by_text("Clear dealer scope for territory-family demand.", exact=False)).to_be_visible()
        selected = request("dashboard", {"scope": {"dealer": "D0000"}})
        for key in ("forecast", "drivers"):
            assert selected["feeds"][key]["rows"] == expected[key]["rows"]
            assert selected["feeds"][key]["warnings"] == expected[key]["warnings"]
        assert selected["charts"]["shap"]["layout"]["meta"]["evidence_ids"]
        capture("dealer-forecast-desktop")

        with page.expect_response(lambda r: r.url.endswith("/api/dashboard")):
            button("Reset filters").click()
        expect(page.get_by_text("Clear dealer scope for territory-family demand.", exact=False)).to_have_count(0)
        page.get_by_label("Price change (%)").fill("2")
        page.get_by_label("Rate change (points)").fill("1")
        with page.expect_response(lambda r: r.url.endswith("/api/scenario")) as scenario:
            button("Run scenario").click()
        assert scenario.value.json() == expected["scenario"]
        assert all(e["source_kind"] == "assumption" for e in expected["scenario"]["evidence"])
        request("scenario", {"build": BUILD, "price_change": 16, "rate_change": 1}, ok=False)
        page.get_by_role("heading", name="Price and financing scenario").scroll_into_view_if_needed()
        expect(page.get_by_text("elasticities are assumptions", exact=False)).to_be_visible()
        capture("scenario-desktop")
        for name in ("Inventory health", "Growth opportunities", "CRM conversion", "Market intelligence",
                     "AI Copilot", "Decision and Impact Center"):
            nav(name)
            capture(name.lower().replace(" ", "-"))
        expect(page.get_by_text("No proposals for review.")).to_be_visible()
        nav("Commercial Command Center")
        for width in (1920, 1280, 1024, 390):
            page.set_viewport_size({"width": width, "height": 844})
            capture(f"command-{width}")
        button("Navigation").click()
        page.get_by_role("dialog").get_by_text("Inventory health").click()
        expect(page.get_by_role("heading", name="Stock ledger")).to_be_visible()
        capture("inventory-mobile")

        page.route("**/api/dashboard", lambda r: r.abort())
        page.reload()
        expect(button("Retry")).to_be_visible()
        assert errors == ["Failed to load resource: net::ERR_FAILED"], errors
        page.unroute("**/api/dashboard")
        button("Retry").click()
        expect(page.locator(".kpis strong").first).to_have_text(f"${retail:,.0f}")
        browser.close()
