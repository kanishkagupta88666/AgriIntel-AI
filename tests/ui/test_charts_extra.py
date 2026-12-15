import pytest

from contracts.models import Column, ToolResult
from ui.charts import ChartError
from ui.charts_extra import render_before_after, render_contributions, render_funnel, render_heatmap


def res(cols, rows, build="b1"):
    return ToolResult(data_build_id=build, columns=[Column(name=n, type=t, unit=u) for n, t, u in cols], rows=rows)


def test_heatmap_cells_match_rows_and_missing_cells_are_blank():
    r = res([("dealer", "string", None), ("family", "string", None), ("units", "integer", "units")],
            [{"dealer": "D1", "family": "a", "units": 3}, {"dealer": "D1", "family": "b", "units": 5}, {"dealer": "D2", "family": "a", "units": 0}])
    fig = render_heatmap(r, "family", "dealer", "units", "h")
    z = fig.data[0].z
    assert list(fig.data[0].x) == ["a", "b"] and list(fig.data[0].y) == ["D1", "D2"]
    assert list(z[0]) == [3, 5] and z[1][0] == 0 and z[1][1] is None
    assert fig.layout.meta["data_build_id"] == "b1"


def test_funnel_refuses_increasing_stages_and_missing_values():
    ok = res([("stage", "string", None), ("n", "integer", None)], [{"stage": "lead", "n": 10}, {"stage": "won", "n": 4}])
    assert list(render_funnel(ok, "stage", "n", "f").data[0].x) == [10, 4]
    for rows in ([{"stage": "a", "n": 1}, {"stage": "b", "n": 2}], [{"stage": "a", "n": None}]):
        with pytest.raises(ChartError):
            render_funnel(res([("stage", "string", None), ("n", "integer", None)], rows), "stage", "n", "f")


def test_shap_bars_are_signed_and_sorted_by_magnitude():
    r = res([("feature", "string", None), ("shap", "number", None)],
            [{"feature": "a", "shap": 0.1}, {"feature": "b", "shap": -0.5}, {"feature": "c", "shap": 0.3}])
    fig = render_contributions(r, "feature", "shap", "s")
    assert list(fig.data[0].y) == ["a", "c", "b"] and list(fig.data[0].x) == [0.1, 0.3, -0.5]


def test_waterfall_requires_parts_to_add_up_to_the_total():
    r = res([("driver", "string", None), ("usd", "number", "USD")], [{"driver": "x", "usd": 100.0}, {"driver": "y", "usd": -30.0}])
    assert render_contributions(r, "driver", "usd", "w", kind="waterfall", total=70.0).data[0].measure[-1] == "total"
    with pytest.raises(ChartError, match="add up"):
        render_contributions(r, "driver", "usd", "w", kind="waterfall", total=80.0)
    with pytest.raises(ChartError, match="add up"):
        render_contributions(r, "driver", "usd", "w", kind="waterfall")


def test_before_after_keeps_gaps_and_carries_the_no_uplift_label():
    r = res([("phase", "string", None), ("v", "number", None)], [{"phase": "before", "v": 1.0}, {"phase": "after", "v": None}])
    fig = render_before_after(r, "phase", "v", "t")
    assert list(fig.data[0].y) == [1.0, None]
    assert any("not evidence of uplift" in a.text for a in fig.layout.annotations)


def test_bad_column_and_tool_error_and_empty_state():
    r = res([("a", "string", None), ("b", "number", None)], [])
    with pytest.raises(ChartError):
        render_heatmap(r, "a", "nope", "b", "t")
    with pytest.raises(ChartError, match="error"):
        render_heatmap(ToolResult(data_build_id="b", error="boom"), "a", "b", "c", "t")
    fig = render_heatmap(res([("a", "string", None), ("c", "string", None), ("b", "number", None)], []), "a", "c", "b", "t")
    assert len(fig.data) == 0 and any("No data" in a.text for a in fig.layout.annotations)
