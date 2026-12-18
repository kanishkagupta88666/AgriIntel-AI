"""G-16 adoption (A1-DQ1): missing, undefined and not-applicable evidence never carries a value; freshness is checked."""
import json
from datetime import date, datetime

import pytest

from contracts.models import Scope, is_current
from services.metrics import get_dealer_performance, get_sales_metrics
from tests.services import fixture_snapshot


@pytest.fixture()
def root(tmp_path):
    return fixture_snapshot.make(tmp_path)


def sc(**kw):
    return Scope(as_of_date=kw.pop("as_of_date", date(2026, 10, 31)), **kw)


def ev(res, metric, dealer=None):
    return [e for e in res.evidence if e.metric == metric and (dealer is None or e.scope.dealer_id == dealer)]


def test_zero_target_is_undefined_and_has_no_value(root):
    r = get_sales_metrics(sc(dealer_id="D0004", period_start=date(2026, 8, 1), period_end=date(2026, 8, 31)), "total", root=root)
    att = ev(r, "retail_attainment")
    assert [(e.availability, e.value) for e in att] == [("undefined", None)]
    assert ev(r, "target_retail_usd")[0].availability == "available" and ev(r, "target_retail_usd")[0].value == 0


def test_dealer_without_target_rows_is_missing_not_zero(root):
    r = get_dealer_performance(sc(period_start=date(2026, 8, 1), period_end=date(2026, 8, 31)), root=root)
    assert [(e.availability, e.value) for e in ev(r, "target_retail_usd", "D0003")] == [("missing", None)]
    assert [(e.availability, e.value) for e in ev(r, "retail_attainment", "D0003")] == [("missing", None)]
    assert [e.availability for e in ev(r, "retail_attainment", "D0004")] == ["undefined"]
    assert ev(r, "retail_attainment", "D0000")[0].availability == "available"


def test_hp_band_scope_makes_targets_not_applicable(root):
    r = get_sales_metrics(sc(hp_band="300+", period_start=date(2026, 8, 1), period_end=date(2026, 8, 31)), "total", root=root)
    states = {e.metric: e.availability for e in r.evidence if e.metric.startswith(("target", "retail_att"))}
    assert states and set(states.values()) == {"not_applicable"}


def test_available_values_are_unchanged_by_state_handling(root):
    r = get_sales_metrics(sc(dealer_id="D0000", period_start=date(2026, 8, 1), period_end=date(2026, 9, 30)), "total", root=root)
    assert ev(r, "retail_revenue_usd")[0].value == 350000.0 and ev(r, "target_retail_usd")[0].value == 370000.0   # fixture hand sums
    assert all(e.availability == "available" for e in r.evidence)


def test_result_from_active_snapshot_is_current_and_carries_publication_time(root):
    r = get_sales_metrics(sc(), "total", root=root)
    assert r.freshness == "current" and r.snapshot_published_at == datetime.fromisoformat("2026-12-15T00:00:00+00:00")
    assert is_current(r, r.data_build_id)


def test_a_result_whose_build_is_no_longer_active_is_not_current(root):
    r = get_sales_metrics(sc(), "total", root=root)
    p = root / "gold" / "active.json"
    a = json.loads(p.read_text()); a["data_build_id"] = "some-newer-build"; p.write_text(json.dumps(a))
    assert not is_current(r, "some-newer-build")          # the earlier answer names the old build


def test_missing_active_pointer_timestamp_gives_unknown_never_current(root):
    p = root / "gold" / "active.json"
    a = json.loads(p.read_text()); a.pop("published_at"); p.write_text(json.dumps(a))
    assert get_sales_metrics(sc(), "total", root=root).freshness == "unknown"
