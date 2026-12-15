"""G-16: explicit missing, scenario and stale states (DATA_QUALITY_AUDIT section 10).

Fixtures are invented. Evidence IDs below were computed with the contract before this change:
existing records must keep their IDs, because decisions store them.
"""
from datetime import date, datetime, timezone

import pytest
from pydantic import ValidationError

from contracts.models import EvidenceRecord, Scope, ToolResult, is_current

S = Scope(as_of_date=date(2026, 10, 31), dealer_id="D0001")


def obs(**kw):
    base = dict(evidence_class="observation", metric="retail_usd", value=123.4, unit="USD", scope=S,
                source_kind="synthetic", data_build_id="b1")
    return EvidenceRecord(**(base | kw))


def test_existing_evidence_ids_unchanged():
    assert obs().evidence_id == "ev_0ceec1a8c29dc6d1"
    p = EvidenceRecord(evidence_class="prediction", metric="p_miss", value=0.4, scope=S,
                       source_kind="synthetic", data_build_id="b1", model_id="m1")
    assert p.evidence_id == "ev_00df823565621f8b"
    c = EvidenceRecord(evidence_class="public_context", scope=S, source_kind="public",
                       data_build_id="b1", doc_id="d", chunk_id="c")
    assert c.evidence_id == "ev_e15aebbad70a565c"


@pytest.mark.parametrize("state", ["missing", "not_applicable", "undefined"])
def test_missing_value_cannot_become_zero(state):
    with pytest.raises(ValidationError, match="must have no value"):
        obs(availability=state, value=0)
    assert obs(availability=state, value=None).value is None


def test_missing_and_available_records_have_different_ids():
    assert obs(availability="missing", value=None).evidence_id != obs(value=None).evidence_id


def test_prediction_cannot_be_presented_as_observation():
    with pytest.raises(ValidationError, match="model output"):
        obs(model_id="risk-xgb-1")


def test_scenario_estimate_needs_assumptions():
    with pytest.raises(ValidationError, match="assumption_ids"):
        EvidenceRecord(evidence_class="scenario_estimate", metric="revenue", value=1.0, scope=S,
                       source_kind="assumption", data_build_id="b1")
    with pytest.raises(ValidationError, match="source_kind 'assumption'"):
        EvidenceRecord(evidence_class="scenario_estimate", metric="revenue", value=1.0, scope=S,
                       source_kind="synthetic", data_build_id="b1", assumption_ids=["A1"])
    ok = EvidenceRecord(evidence_class="scenario_estimate", metric="revenue", value=1.0, scope=S,
                        source_kind="assumption", data_build_id="b1", assumption_ids=["demand_minus_15pct"])
    assert ok.assumption_ids == ["demand_minus_15pct"]


def test_assumption_ids_only_on_scenarios():
    with pytest.raises(ValidationError, match="only for scenario_estimate"):
        obs(assumption_ids=["A1"])


def test_current_result_needs_publication_time():
    with pytest.raises(ValidationError, match="snapshot_published_at"):
        ToolResult(data_build_id="b1", freshness="current")


def test_stale_result_cannot_pass_as_current():
    t = datetime(2026, 12, 15, tzinfo=timezone.utc)
    current = ToolResult(data_build_id="b2", freshness="current", snapshot_published_at=t)
    assert is_current(current, active_build_id="b2")
    assert not is_current(current, active_build_id="b3")  # a newer snapshot is active
    assert not is_current(ToolResult(data_build_id="b2"), active_build_id="b2")  # unknown is not current
    assert not is_current(ToolResult(data_build_id="b2", freshness="stale", snapshot_published_at=t), "b2")


def test_defaults_keep_existing_results_valid():
    r = ToolResult(data_build_id="b1")
    assert r.freshness == "unknown" and r.snapshot_published_at is None
    assert obs().availability == "available"
