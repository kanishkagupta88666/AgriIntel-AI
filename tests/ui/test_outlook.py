import pytest

from tests.ui.fixture_results import fixture_trend, fixture_scope, FIXTURE_BUILD
from ui.outlook import checked, shortfall_bridge
from ui.snapshot import ActivePointer


def test_version_guard_and_reconciled_waterfall():
    active = ActivePointer(data_build_id=FIXTURE_BUILD, as_of_date=fixture_scope.as_of_date)
    detail = checked(fixture_trend(), active)
    with pytest.raises(ValueError):
        checked(fixture_trend(build="stale"), active)
    row = dict(target_usd=100, forecast_revenue_usd=60, projected_shortfall_usd=40)
    parts, fig = shortfall_bridge(detail, row)
    assert list(fig.data[0].y) == [100, -60, 0] and parts.evidence == detail.evidence
    with pytest.raises(ValueError):
        shortfall_bridge(detail, dict(row, projected_shortfall_usd=20))
    assert shortfall_bridge(detail, dict(row, projected_shortfall_usd=0)) is None
