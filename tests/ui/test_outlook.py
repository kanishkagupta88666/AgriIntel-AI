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


def test_window_comparison_preserves_interval_and_blocks_overlap():
    from datetime import date
    from ui.outlook import forecast_comparison

    detail = fixture_trend()
    actual = detail.model_copy(update={"rows": [{"dealer_id": "test", "period_end": date(2026, 10, 31),
                                                  "retail_revenue_usd": 42.0}]})
    row = dict(dealer_id="test", prediction_id="test-only", window_start=date(2026, 11, 1),
               target_usd=55., forecast_revenue_usd=50., forecast_low_80_usd=30., forecast_high_80_usd=65.)
    fig = forecast_comparison(detail, row, actual)
    assert [trace.y[0] for trace in fig.data[:3]] == [42., 55., 50.]
    assert list(fig.data[-1].y) == [30., 65.]
    with pytest.raises(ValueError, match="Overlapping"):
        forecast_comparison(detail, dict(row, window_start=date(2026, 10, 1)), actual)
