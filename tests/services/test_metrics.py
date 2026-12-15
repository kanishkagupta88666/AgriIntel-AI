"""Metric service against hand-calculated fixtures and independently written SQL (C4)."""
from datetime import date

import duckdb
import pytest

from contracts.models import Scope, ToolResult
from services import metrics
from tests.services import fixture_snapshot

AS_OF = date(2026, 10, 31)


@pytest.fixture()
def root(tmp_path):
    return fixture_snapshot.make(tmp_path)


def sc(**kw):
    return Scope(as_of_date=kw.pop("as_of_date", AS_OF), **kw)


def by(result, key):
    return {r[key]: r for r in result.rows}


# ------------------------------------------------------------------ sales metrics
def test_monthly_sales_metrics_match_hand_calculation(root):
    r = metrics.get_sales_metrics(sc(period_start=date(2026, 8, 1), period_end=date(2026, 10, 31)), "month", root=root)
    assert isinstance(r, ToolResult) and r.data_build_id == "fixture-build-001" and r.error is None
    m = by(r, "period_start")
    aug, sep, octo = m[date(2026, 8, 1)], m[date(2026, 9, 1)], m[date(2026, 10, 1)]
    assert aug["retail_units"] == 6 and aug["retail_revenue_usd"] == 560_000.0
    assert (sep["retail_units"], sep["retail_revenue_usd"]) == (1, 200_000.0)
    assert (octo["retail_units"], octo["retail_revenue_usd"]) == (1, 90_000.0)
    assert [aug["wholesale_revenue_usd"], sep["wholesale_revenue_usd"], octo["wholesale_revenue_usd"]] == [70_000.0, 30_000.0, 40_000.0]
    assert [aug["target_retail_usd"], sep["target_retail_usd"], octo["target_retail_usd"]] == [430_000.0, 250_000.0, 160_000.0]
    assert aug["retail_attainment"] == pytest.approx(560 / 430)
    assert sep["retail_attainment"] == pytest.approx(0.8)
    assert octo["retail_attainment"] == pytest.approx(90 / 160)


def test_historical_receipts_never_count_as_wholesale(root):
    r = metrics.get_sales_metrics(sc(period_start=date(2021, 12, 1), period_end=date(2026, 10, 31)), "total", root=root)
    assert r.rows[0]["wholesale_revenue_usd"] == 140_000.0  # 70k + 30k + 40k, not +999,999


def test_future_target_month_has_no_sales_and_null_attainment_with_warning(root):
    r = metrics.get_sales_metrics(sc(period_start=date(2026, 10, 1), period_end=date(2026, 12, 31)), "month", root=root)
    nov, dec = by(r, "period_start")[date(2026, 11, 1)], by(r, "period_start")[date(2026, 12, 1)]
    assert nov["target_retail_usd"] == 90_000.0 and nov["retail_revenue_usd"] is None
    assert nov["retail_attainment"] is None and nov["is_complete"] is False
    assert dec["target_retail_usd"] is None  # planned 2026-11-20 is after the scoring date: never used
    assert any("after as_of_date" in w for w in r.warnings)


def test_zero_target_gives_null_attainment_not_zero_or_infinity(root):
    r = metrics.get_sales_metrics(sc(dealer_id="D0001", period_start=date(2026, 9, 1), period_end=date(2026, 9, 30)), "month", root=root)
    row = r.rows[0]
    assert row["retail_revenue_usd"] == 0.0 and row["target_retail_usd"] == 0.0 and row["retail_attainment"] is None
    assert any("target" in w for w in r.warnings)


def test_filters_by_territory_family_and_dealer(root):
    p = dict(period_start=date(2026, 8, 1), period_end=date(2026, 10, 31))
    t2 = metrics.get_sales_metrics(sc(territory_id="T02", **p), "total", root=root).rows[0]
    assert t2["retail_revenue_usd"] == 330_000.0 and t2["retail_units"] == 3
    combine = metrics.get_sales_metrics(sc(product_family="combine", **p), "total", root=root).rows[0]
    assert combine["retail_revenue_usd"] == 500_000.0 and combine["target_retail_usd"] == 400_000.0
    hp = metrics.get_sales_metrics(sc(hp_band="300+", **p), "total", root=root)
    assert hp.rows[0]["retail_revenue_usd"] == 500_000.0
    assert hp.rows[0]["target_retail_usd"] is None and any("hp_band" in w for w in hp.warnings)


def test_quarter_and_year_grains(root):
    p = dict(period_start=date(2026, 7, 1), period_end=date(2026, 12, 31))
    q = by(metrics.get_sales_metrics(sc(**p), "quarter", root=root), "period_start")
    assert q[date(2026, 7, 1)]["retail_revenue_usd"] == 760_000.0 and q[date(2026, 10, 1)]["is_complete"] is False
    y = metrics.get_sales_metrics(sc(period_start=date(2026, 1, 1), period_end=date(2026, 12, 31)), "year", root=root)
    assert len(y.rows) == 1 and y.rows[0]["period_start"] == date(2026, 1, 1)


def test_scope_errors_are_raised_never_empty_success(root):
    for bad in (dict(dealer_id="D9999"), dict(territory_id="T99"), dict(product_family="spaceship"), dict(hp_band="9000+")):
        with pytest.raises(metrics.ScopeError):
            metrics.get_sales_metrics(sc(**bad), "month", root=root)
    with pytest.raises(metrics.ScopeError, match="snapshot"):
        metrics.get_sales_metrics(sc(as_of_date=date(2026, 12, 31)), "month", root=root)
    with pytest.raises(metrics.ScopeError, match="whole months"):
        metrics.get_sales_metrics(sc(period_start=date(2026, 8, 5)), "month", root=root)
    with pytest.raises(ValueError, match="grain"):
        metrics.get_sales_metrics(sc(), "decade", root=root)


def test_no_published_snapshot_is_an_explicit_error(tmp_path):
    with pytest.raises(metrics.SnapshotUnavailable):
        metrics.get_sales_metrics(sc(), "month", root=tmp_path)


def test_evidence_ids_are_stable_and_labelled_synthetic(root):
    a = metrics.get_sales_metrics(sc(period_start=date(2026, 8, 1), period_end=date(2026, 10, 31)), "total", root=root)
    b = metrics.get_sales_metrics(sc(period_start=date(2026, 8, 1), period_end=date(2026, 10, 31)), "total", root=root)
    assert [e.evidence_id for e in a.evidence] == [e.evidence_id for e in b.evidence] and a.evidence
    assert all(e.source_kind == "synthetic" and e.data_build_id == a.data_build_id for e in a.evidence)
    assert {e.metric: e.evidence_class for e in a.evidence}["target_retail_usd"] == "synthetic_policy"


# ------------------------------------------------------------------ dealer performance
def test_dealer_performance_default_window_is_last_three_complete_months(root):
    r = metrics.get_dealer_performance(sc(), root=root)
    d = by(r, "dealer_id")
    assert d["D0000"]["period_start"] == date(2026, 8, 1) and d["D0000"]["period_end"] == date(2026, 10, 31)
    assert d["D0000"]["retail_revenue_usd"] == 350_000.0 and d["D0000"]["target_retail_usd"] == 470_000.0
    assert d["D0000"]["retail_attainment"] == pytest.approx(350 / 470) and d["D0000"]["realized_gap_usd"] == 120_000.0
    assert d["D0001"]["retail_attainment"] == pytest.approx(170 / 120) and d["D0001"]["realized_gap_usd"] == 0.0
    assert d["D0002"]["retail_attainment"] == pytest.approx(300 / 250)
    assert d["D0003"]["retail_attainment"] is None and d["D0003"]["target_retail_usd"] is None   # no target rows
    assert d["D0004"]["retail_attainment"] is None and d["D0004"]["target_retail_usd"] == 0.0     # zero target
    assert d["D0000"]["territory_id"] == "T01"
    assert [x["dealer_id"] for x in r.rows] == ["D0000", "D0002", "D0001", "D0003", "D0004"]  # worst first, nulls last
    assert any("D0003" in w for w in r.warnings) and any("D0004" in w for w in r.warnings)


def test_dealer_performance_respects_scope_and_point_in_time(root):
    t2 = metrics.get_dealer_performance(sc(territory_id="T02"), root=root)
    assert [x["dealer_id"] for x in t2.rows] == ["D0002", "D0003", "D0004"]
    early = metrics.get_dealer_performance(sc(as_of_date=date(2026, 9, 30)), root=root)
    d = by(early, "dealer_id")  # window Jul-Sep: October sales and targets are invisible
    assert d["D0000"]["period_start"] == date(2026, 7, 1) and d["D0000"]["retail_revenue_usd"] == 350_000.0
    assert d["D0001"]["retail_revenue_usd"] == 80_000.0


# ------------------------------------------------------------------ inventory health
def test_inventory_health_matches_hand_calculation(root):
    r = metrics.get_inventory_health(sc(), root=root)
    rows = {(x["dealer_id"], x["product_family"]): x for x in r.rows}
    a = rows[("D0000", "row_crop_tractor")]
    assert a["snapshot_date"] == date(2026, 10, 25) and a["units_on_hand"] == 2
    assert a["avg_days_in_stock"] == pytest.approx(202.5) and a["avg_days_at_dealer"] == pytest.approx(88.0)
    assert a["aged_units"] == 1 and a["floorplan_expiring_units"] == 1
    assert a["months_of_supply"] == pytest.approx(3.0)
    assert rows[("D0000", "combine")]["aged_units"] == 0
    assert rows[("D0001", "row_crop_tractor")]["months_of_supply"] == pytest.approx(1.5)
    assert rows[("D0004", "combine")]["months_of_supply"] is None  # no sales: undefined, never 0 or infinity
    assert any("proxy" in w for w in r.warnings)


def test_inventory_health_uses_latest_snapshot_not_after_as_of(root):
    r = metrics.get_inventory_health(sc(as_of_date=date(2026, 10, 20)), root=root)
    assert {x["snapshot_date"] for x in r.rows} == {date(2026, 10, 18)}
    assert {(x["dealer_id"], x["product_family"]): x["units_on_hand"] for x in r.rows} == {
        ("D0000", "row_crop_tractor"): 2, ("D0000", "combine"): 1}


# ------------------------------------------------------------------ against independent SQL on generated data
@pytest.fixture(scope="module")
def tiny(tmp_path_factory):
    from pipelines.gold import publish
    from pipelines.synthetic import generate
    from tests.synthetic.test_generator import tiny_cfg
    bronze, root = tmp_path_factory.mktemp("b"), tmp_path_factory.mktemp("r")
    generate.write(tiny_cfg(), bronze)
    publish.publish(bronze / "test_tiny", root)
    return bronze / "test_tiny", root


def test_totals_match_independent_sql_over_parquet(tiny):
    bronze, root = tiny
    q = duckdb.connect()
    p = lambda t: f"read_parquet('{bronze / (t + '.parquet')}')"  # noqa: E731
    ref = q.execute(f"""SELECT count(*), sum(retail_usd) FROM {p('retail_sale')}
                        WHERE sale_date BETWEEN DATE '2022-01-01' AND DATE '2026-10-31'""").fetchone()
    tgt = q.execute(f"SELECT sum(target_retail_usd) FROM {p('sales_target')} WHERE month <= DATE '2026-10-01'").fetchone()[0]
    r = metrics.get_sales_metrics(sc(period_start=date(2022, 1, 1), period_end=date(2026, 10, 31)), "total", root=root).rows[0]
    assert r["retail_units"] == ref[0] and r["retail_revenue_usd"] == pytest.approx(float(ref[1]), abs=0.005)
    assert r["target_retail_usd"] == pytest.approx(float(tgt), abs=0.005)
    assert r["retail_attainment"] == pytest.approx(float(ref[1]) / float(tgt))


def test_wholesale_revenue_equals_validator_reference(tiny):
    from validation.checks import in_period_wholesale_usd
    from validation.run import load_tables
    bronze, root = tiny
    ref = float(in_period_wholesale_usd(load_tables(bronze), "2022-01-01", "2026-10-31"))
    r = metrics.get_sales_metrics(sc(period_start=date(2022, 1, 1), period_end=date(2026, 10, 31)), "total", root=root).rows[0]
    assert r["wholesale_revenue_usd"] == pytest.approx(ref, abs=0.005)
    assert metrics.get_sales_metrics(sc(period_start=date(2022, 1, 1), period_end=date(2026, 10, 31)), "month", root=root) \
        .rows and sum(x["wholesale_revenue_usd"] for x in metrics.get_sales_metrics(
            sc(period_start=date(2022, 1, 1), period_end=date(2026, 10, 31)), "month", root=root).rows) == pytest.approx(ref, abs=0.01)


def test_inventory_units_match_independent_sql(tiny):
    bronze, root = tiny
    q = duckdb.connect()
    n = q.execute(f"""SELECT count(*) FROM read_parquet('{bronze / "inventory_snapshot.parquet"}')
        WHERE snapshot_date = (SELECT max(snapshot_date) FROM read_parquet('{bronze / "inventory_snapshot.parquet"}')
                               WHERE snapshot_date <= DATE '2026-10-31')""").fetchone()[0]
    r = metrics.get_inventory_health(sc(), root=root)
    assert sum(x["units_on_hand"] for x in r.rows) == n
