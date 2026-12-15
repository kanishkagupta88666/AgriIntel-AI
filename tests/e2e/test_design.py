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
    nav = page.locator(".st-key-workspace [data-testid=stRadioOption]")
    assert nav.count() == 3
    assert page.evaluate("""() => ['Roboto','Roboto Condensed'].every(f =>
        [...document.fonts].some(face => face.family.replaceAll('"','') === f && face.status === 'loaded'))""")
    assert page.locator(".st-key-mast").evaluate("e=>getComputedStyle(e).backgroundColor") == "rgb(39, 39, 39)"
    assert nav.evaluate_all("""labels=>labels.every(l=>{
        const r=l.getBoundingClientRect()
        return r.height>=44 && r.left>=0 && r.right<=innerWidth && l.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2))
    })""")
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
    radio = page.get_by_role("radio", name="Command Center", exact=True)
    radio.focus()
    page.keyboard.press("ArrowRight")
    page.get_by_label("Ask a question").wait_for(timeout=8000)
    assert main.evaluate("e=>e.scrollWidth <= e.clientWidth+1")
    if width == 390:
        shot(page, "mobile_copilot")
    nav.last.click()
    page.get_by_text("No proposals yet", exact=False).wait_for(timeout=8000)
    assert main.evaluate("e=>e.scrollWidth <= e.clientWidth+1")
