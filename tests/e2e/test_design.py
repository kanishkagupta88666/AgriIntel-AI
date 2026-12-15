"""Visual checks against the isolated warehouse. No live workflow, publication or external writes."""
import pytest

from tests.e2e.conftest import server, shot
from tests.services import fixture_snapshot


@pytest.fixture(scope="module")
def design_url(tmp_path_factory):
    root = fixture_snapshot.make(tmp_path_factory.mktemp("design"))
    with server(root, AGRIINTEL_INVESTIGATE_ENTRY="fixture_entry:investigate") as url:
        yield url


@pytest.mark.parametrize("width,height", [(1920, 1080), (1440, 900), (1280, 800), (1024, 768), (390, 844)])
def test_responsive_workspaces(page, design_url, width, height):
    page.set_viewport_size(dict(width=width, height=height))
    page.goto(design_url)
    page.locator(".js-plotly-plot").first.wait_for()
    page.evaluate("document.fonts.ready")
    page.wait_for_timeout(500)
    main = page.locator('[data-testid=stMain]')
    nav = page.locator('.st-key-navigation button[kind]:visible')
    assert nav.count() == 10
    assert page.evaluate("""() => [...document.fonts].some(face =>
        face.family.replaceAll('"','') === 'Roboto' && face.status === 'loaded')""")
    mast = page.locator(".st-key-mast")
    assert mast.evaluate("e=>getComputedStyle(e).backgroundColor") == "rgb(39, 39, 39)"
    assert mast.bounding_box() == dict(x=0, y=0, width=width, height=54)
    assert nav.evaluate_all("""labels=>labels.every(l=>{
        const r=l.getBoundingClientRect()
        return r.height>=44 && r.left>=0 && r.right<=innerWidth && l.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2))
    })""")
    if width > 760:
        assert len(set(page.locator(".st-key-filters [data-testid=stSelectbox]").evaluate_all(
            "els=>els.map(e=>e.getBoundingClientRect().top)"))) == 1
    assert main.evaluate("e=>e.scrollWidth <= e.clientWidth+1")
    assert not page.locator('[data-testid=stException]').count()
    shot(page, str(width))
    page.get_by_text("Dealer detail and export", exact=True).click()
    grid = page.locator('[data-testid=stDataFrame]:visible').last
    grid.wait_for()
    assert grid.evaluate("e=>e.getBoundingClientRect().right <= innerWidth+1")
    if width == 390:
        scroller = grid.locator(".dvn-scroller")
        assert scroller.evaluate("e=>{e.scrollLeft=100; return e.scrollLeft>0}")
        page.locator(".js-plotly-plot").first.evaluate("el=>el.scrollIntoView({block:'center'})")
        shot(page, "mobile_chart")
    main.evaluate("el=>el.scrollTop=0")
    page.locator(".st-key-toggle button[kind]:visible").click()
    rail = page.locator(".st-key-compact")
    rail.wait_for()
    assert rail.bounding_box()["width"] == (260 if width == 390 else 52)
    shot(page, f"toggle_{width}")
    page.locator(".st-key-toggle button[kind]:visible").click()
    nav.first.wait_for()
    page.get_by_role("button", name="AI Copilot", exact=True).focus()
    page.keyboard.press("Enter")
    page.get_by_label("Ask a question").wait_for(timeout=8000)
    assert main.evaluate("e=>e.scrollWidth <= e.clientWidth+1")
    if width == 390:
        shot(page, "mobile_copilot")
    page.get_by_role("button", name="Decision and Impact Center", exact=True).click()
    page.get_by_text("No proposals yet", exact=False).wait_for(timeout=8000)
    assert main.evaluate("e=>e.scrollWidth <= e.clientWidth+1")


def test_commercial_routes_and_drilldown(page, design_url):
    page.goto(design_url)
    page.locator(".js-plotly-plot").first.wait_for()
    page.get_by_text("3m", exact=True).first.click()
    page.wait_for_function("""() => document.querySelector('.js-plotly-plot')?.layout.xaxis.range?.[0]?.startsWith('2026-08')""")
    page.locator('[class*="st-key-detail_"] button').first.click()
    page.get_by_text("dealer=D000", exact=False).first.wait_for()
    page.get_by_role("tab", name="Dealers", selected=True).wait_for()
    page.get_by_text("Review with Copilot").wait_for()
    page.locator(".st-key-dealer_history .js-plotly-plot").wait_for()
    page.wait_for_timeout(400)
    shot(page, "dealer")
    for route, tab in [("Inventory Intelligence", "Inventory"), ("Growth Opportunities", "Growth"),
                       ("Sales Intelligence", "Sales")]:
        page.get_by_role("button", name=route, exact=True).click()
        page.locator(".st-key-crumb", has_text=route).wait_for()
        page.get_by_role("tab", name=tab, selected=True).wait_for()
        assert not page.locator('[data-testid=stException]').count()
    page.get_by_role("button", name="Market and Competitive Intelligence").click()
    page.get_by_text("Ask about competitive signals").wait_for()
    page.locator(".st-key-alerts button").click()
    page.get_by_text("Prepare scoped briefing").wait_for()
    page.locator(".st-key-status button").click()
    page.get_by_text("Independent validation", exact=True).first.wait_for()
    page.wait_for_timeout(400)
    shot(page, "health")
