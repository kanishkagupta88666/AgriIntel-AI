"""C8: the chart engine plots exactly what the ToolResult holds, and refuses what it cannot plot honestly."""
import plotly.graph_objects as go
import pytest

from contracts.models import ChartSpec
from tests.ui.fixture_results import FIXTURE_BUILD, fixture_dealers, fixture_trend
from ui.charts import ChartError, render, table_fallback

TREND = ChartSpec(chart_type="line", title="Sales", result_ref="r1", x="month",
                  y=["actual_usd", "target_usd", "forecast_usd"], forecast_columns=["forecast_usd"])
BARS = ChartSpec(chart_type="bar", title="Exposure", result_ref="r2", x="dealer_id", y=["shortfall_usd"])


def trace(fig, name_part):
    return next(t for t in fig.data if name_part in t.name)


def test_plotted_values_equal_the_source_rows():
    result = fixture_trend()
    fig = render(TREND, result)
    assert isinstance(fig, go.Figure)
    for col in ("actual_usd", "target_usd", "forecast_usd"):
        plotted = list(trace(fig, col.split("_")[0]).y)
        source = [r[col] for r in result.rows]
        assert [None if v is None else float(v) for v in plotted] == source


def test_missing_actuals_are_gaps_not_zeros_and_are_not_connected():
    fig = render(TREND, fixture_trend())
    actual = trace(fig, "actual")
    assert actual.y[2] is None and actual.connectgaps is False


def test_forecast_is_dashed_and_labelled_and_actual_is_not():
    fig = render(TREND, fixture_trend())
    assert trace(fig, "forecast").line.dash == "dash" and "forecast" in trace(fig, "forecast").name.lower()
    assert trace(fig, "actual").line.dash in (None, "solid")


def test_axis_carries_the_unit_and_figure_carries_build_and_evidence():
    result = fixture_trend()
    fig = render(TREND, result)
    assert "USD" in fig.layout.yaxis.title.text
    assert fig.layout.meta["data_build_id"] == FIXTURE_BUILD
    assert fig.layout.meta["evidence_ids"] == [e.evidence_id for e in result.evidence]
    text = " ".join(a.text for a in fig.layout.annotations)
    assert FIXTURE_BUILD in text and "synthetic" in text.lower()


def test_ranked_bar_orders_by_first_measure_descending_with_matching_values():
    result = fixture_dealers()
    fig = render(BARS, result)
    assert list(fig.data[0].x) == ["D2", "D3", "D1"]
    assert list(fig.data[0].y) == [30.0, 12.0, 5.0]


def test_scatter_plots_markers():
    spec = ChartSpec(chart_type="scatter", title="s", result_ref="r2", x="risk", y=["shortfall_usd"])
    fig = render(spec, fixture_dealers())
    assert fig.data[0].mode == "markers" and sorted(fig.data[0].x) == [0.2, 0.4, 0.7]


@pytest.mark.parametrize("spec", [
    TREND.model_copy(update={"x": "nope"}),
    TREND.model_copy(update={"y": ["actual_usd", "nope"]}),
    TREND.model_copy(update={"series": "nope"}),
    TREND.model_copy(update={"forecast_columns": ["not_plotted"]}),
    TREND.model_copy(update={"y": ["month"], "forecast_columns": []}),  # a date is not a measure
])
def test_bad_columns_raise_a_named_error(spec):
    with pytest.raises(ChartError):
        render(spec, fixture_trend())


def test_mixed_units_on_one_axis_are_refused():
    with pytest.raises(ChartError, match="unit"):
        render(ChartSpec(chart_type="scatter", title="s", result_ref="r", x="shortfall_usd", y=["risk", "shortfall_usd"]),
               fixture_dealers())


def test_a_result_from_another_build_is_refused():
    with pytest.raises(ChartError, match="build"):
        render(TREND, fixture_trend(build="other_build"), expected_build_id=FIXTURE_BUILD)


def test_a_tool_error_is_refused_not_drawn():
    from contracts.models import ToolResult
    with pytest.raises(ChartError, match="error"):
        render(TREND, ToolResult(data_build_id="b", error="no such dealer"))


def test_no_data_renders_an_explicit_empty_state():
    fig = render(TREND, fixture_trend(rows=[]))
    assert len(fig.data) == 0
    assert any("no data" in a.text.lower() for a in fig.layout.annotations)


def test_series_column_splits_traces_and_keeps_rows():
    rows = [{"month": "2026-09-01", "shortfall_usd": 1.0, "dealer_id": "A"},
            {"month": "2026-09-01", "shortfall_usd": 2.0, "dealer_id": "B"},
            {"month": "2026-10-01", "shortfall_usd": 3.0, "dealer_id": "A"}]
    from contracts.models import Column, ToolResult
    res = ToolResult(data_build_id="b", columns=[Column(name="month", type="date"),
                     Column(name="shortfall_usd", type="number", unit="USD"), Column(name="dealer_id", type="string")],
                     rows=rows)
    fig = render(ChartSpec(chart_type="line", title="t", result_ref="r", x="month", y=["shortfall_usd"],
                           series="dealer_id"), res)
    assert {t.name for t in fig.data} == {"A", "B"}
    assert sum(len(t.y) for t in fig.data) == 3


def test_table_fallback_returns_the_rows_with_units_in_headers():
    df = table_fallback(fixture_dealers())
    assert len(df) == 3 and "shortfall_usd (USD)" in df.columns


def test_grouped_forecasts_keep_label_and_missing_group():
    result = fixture_trend()
    result.rows[0]["actual_usd"] = None
    spec = TREND.model_copy(update={"series": "actual_usd", "y": ["forecast_usd"]})
    traces = render(spec, result).data
    assert sum(len(t.x) for t in traces) == len(result.rows)
    assert all("forecast" in t.name for t in traces)


def test_unlabelled_forecast_rejected():
    with pytest.raises(ChartError):
        render(TREND.model_copy(update={"forecast_columns": []}), fixture_trend())
