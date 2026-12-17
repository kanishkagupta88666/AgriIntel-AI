"""Dashboard numbers equal independently written SQL over the same snapshot (fixture, and the real build if present)."""
from datetime import date

import duckdb
import pytest

from contracts.models import ChartSpec, Scope
from database import paths
from tests.services import fixture_snapshot
from ui import data
from ui.charts import render

AS_OF = date(2026, 10, 31)


def test_default_window_is_the_last_three_complete_months():
    assert data.window(date(2026, 10, 31)) == (date(2026, 8, 1), date(2026, 10, 31))
    assert data.window(date(2026, 11, 14)) == (date(2026, 8, 1), date(2026, 10, 31))
    assert data.window(date(2027, 1, 31)) == (date(2026, 11, 1), date(2027, 1, 31))


def independent(root, scope):
    """SQL written against the warehouse tables, sharing no code with services.metrics."""
    start, end = data.window(scope.as_of_date)
    active = paths.read_active(root)
    con = duckdb.connect(str(paths.gold_dir(root) / active["data_build_id"] / "warehouse.duckdb"), read_only=True)
    rev = con.execute("SELECT CAST(sum(retail_usd) AS DOUBLE) FROM retail_sale WHERE sale_date BETWEEN ? AND ?",
                      [start, end]).fetchone()[0]
    tgt = con.execute("SELECT CAST(sum(target_retail_usd) AS DOUBLE) FROM sales_target WHERE month BETWEEN ? AND ? "
                      "AND planned_on <= ?", [start, end, scope.as_of_date]).fetchone()[0]
    per = con.execute("""
      WITH s AS (SELECT dealer_id, sum(retail_usd) r FROM retail_sale WHERE sale_date BETWEEN ? AND ? GROUP BY 1),
           t AS (SELECT dealer_id, sum(target_retail_usd) t FROM sales_target WHERE month BETWEEN ? AND ? AND planned_on <= ? GROUP BY 1)
      SELECT count(*) FILTER (WHERE t.t > 0 AND coalesce(s.r, 0) / t.t < 1), count(*) FILTER (WHERE t.t > 0)
      FROM dealer d LEFT JOIN s USING (dealer_id) LEFT JOIN t USING (dealer_id)""",
                      [start, end, start, end, scope.as_of_date]).fetchone()
    monthly = con.execute("SELECT date_trunc('month', sale_date)::DATE m, CAST(sum(retail_usd) AS DOUBLE) FROM retail_sale "
                          "WHERE sale_date <= ? GROUP BY 1 ORDER BY 1", [scope.as_of_date]).fetchall()
    con.close()
    return {"rev": rev, "tgt": tgt, "below": per[0], "with_target": per[1], "monthly": dict(monthly)}


def check(root):
    scope = Scope(as_of_date=AS_OF)
    want = independent(root, scope)
    k = data.kpis(scope, root).rows[0]
    assert k["retail_revenue_usd"] == pytest.approx(want["rev"], abs=0.01)
    assert k["target_retail_usd"] == pytest.approx(want["tgt"], abs=0.01)
    assert k["retail_attainment"] == pytest.approx(want["rev"] / want["tgt"], rel=1e-9)
    assert (k["dealers_below_target"], k["dealers_with_target"]) == (want["below"], want["with_target"])
    # the table shown on the page and the plotted figure carry the same numbers
    perf = data.dealers(scope, root)
    assert sum(r["retail_revenue_usd"] for r in perf.rows) == pytest.approx(want["rev"], abs=0.05)
    tr = data.trend(scope, root)
    fig = render(ChartSpec(chart_type="line", title="t", result_ref="r", x="period_start",
                           y=["retail_revenue_usd", "target_retail_usd"]), tr)
    actual = next(t for t in fig.data if t.name.startswith("retail revenue"))
    for x, y in zip(actual.x, actual.y):
        if y is not None:
            assert y == pytest.approx(want["monthly"].get(x, 0.0), abs=0.01)
    assert any(y is None for y in actual.y)          # months after as_of: no actual, a gap, never zero
    assert tr.data_build_id == data.kpis(scope, root).data_build_id


def test_dashboard_matches_independent_sql_on_the_fixture_snapshot(tmp_path):
    check(fixture_snapshot.make(tmp_path))


@pytest.mark.skipif(not paths.read_active(), reason="no snapshot published at the data root")
def test_dashboard_matches_independent_sql_on_the_published_snapshot():
    check(None)


def test_options_come_from_the_snapshot(tmp_path):
    o = data.options(fixture_snapshot.make(tmp_path))
    assert o["territory"] == ["T01", "T02"] and o["dealer"][0] == "D0000" and "combine" in o["family"]


def test_unknown_dealer_raises_instead_of_returning_empty(tmp_path):
    from services.metrics import ScopeError
    with pytest.raises(ScopeError):
        data.kpis(Scope(as_of_date=AS_OF, dealer_id="D9999"), fixture_snapshot.make(tmp_path))
