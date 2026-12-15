"""The same app on the REAL published snapshot (read-only via symlinks; the decision store writes to a temp folder)."""
from datetime import date

import pytest

from contracts.models import Scope
from database import paths
from tests.e2e.conftest import server, shot
from tests.ui.test_data import independent
from ui.components import fmt_value

pytestmark = pytest.mark.skipif(not paths.read_active(), reason="no snapshot published at the data root")


@pytest.fixture
def root(tmp_path):
    real = paths.data_root()
    (tmp_path / "gold").symlink_to(paths.gold_dir())
    if (real / "manifests").exists():
        (tmp_path / "manifests").symlink_to(real / "manifests")
    return tmp_path


def kpi(page, label):
    return page.locator('[data-testid="stMetric"]', has_text=label).first.locator('[data-testid="stMetricValue"]').inner_text()


def test_dashboard_on_the_published_snapshot_matches_independent_sql(page, root):
    active = paths.read_active(root)
    want = independent(root, Scope(as_of_date=date.fromisoformat(active["as_of_date"])))
    with server(root) as url:
        page.goto(url)
        page.get_by_text("Headline:").wait_for()
        page.locator(".js-plotly-plot").first.wait_for()
        assert kpi(page, "Retail revenue") == fmt_value(want["rev"], "USD")
        assert kpi(page, "Dealers below target") == str(want["below"])
        assert active["data_build_id"] in page.locator("body").inner_text()
        shot(page, "10_command_center_published_snapshot")
        page.get_by_text("Data health and provenance").click()
        page.get_by_text("Genuine public sources").wait_for() if page.get_by_text("Genuine public sources").count() else page.get_by_text("Limitation:").first.wait_for()
        page.wait_for_timeout(500)
        shot(page, "11_data_health_published_snapshot")
        page.get_by_role("button", name="Investigate").first.click()
        page.get_by_label("Ask a question").wait_for() if page.get_by_label("Ask a question").count() else page.get_by_text("Copilot not available").wait_for()
        shot(page, "12_copilot_published_snapshot")
