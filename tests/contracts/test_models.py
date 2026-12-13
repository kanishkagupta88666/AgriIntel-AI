"""Contract C3 (docs/INTERFACE_CONTRACTS.md): types that cross a workstream boundary."""
from datetime import date

import pytest
from pydantic import ValidationError

from contracts.models import (ChartSpec, Column, EvidenceRecord, InvestigationResult, Recommendation, Scope,
                              ToolResult, ValidationResult)

SCOPE = Scope(as_of_date=date(2026, 10, 31), dealer_id="D0001")


def evidence(**kw):
    return EvidenceRecord(**{"evidence_class": "observation", "metric": "retail_usd", "value": 10.0, "unit": "USD",
                             "scope": SCOPE, "source_kind": "synthetic", "data_build_id": "b1"} | kw)


def result(**kw):
    return ToolResult(**{"data_build_id": "b1", "columns": [Column(name="month", type="date"),
                                                             Column(name="retail_usd", type="number", unit="USD")],
                         "rows": [{"month": "2026-10-01", "retail_usd": 10.0}], "evidence": [evidence()]} | kw)


def test_same_question_gives_the_same_evidence_id():
    assert evidence().evidence_id == evidence().evidence_id


@pytest.mark.parametrize("change", [
    {"metric": "target_usd"}, {"data_build_id": "b2"}, {"source_kind": "assumption"},
    {"scope": Scope(as_of_date=date(2026, 10, 31), dealer_id="D0002")},
    {"evidence_class": "prediction", "model_id": "m1"}])
def test_different_evidence_gives_a_different_id(change):
    assert evidence(**change).evidence_id != evidence().evidence_id


def test_two_models_never_share_an_evidence_id():
    a, b = (evidence(evidence_class="prediction", model_id=m) for m in ("m1", "m2"))
    assert a.evidence_id != b.evidence_id


def test_evidence_id_cannot_be_forged():
    with pytest.raises(ValidationError):
        evidence(evidence_id="ev_made_up")


@pytest.mark.parametrize("cls", ["prediction", "attribution"])
def test_model_evidence_needs_a_model_id(cls):
    with pytest.raises(ValidationError, match="model_id"):
        evidence(evidence_class=cls)


def test_public_context_needs_a_passage_and_the_public_label():
    with pytest.raises(ValidationError, match="chunk_id"):
        evidence(evidence_class="public_context", source_kind="public")
    with pytest.raises(ValidationError, match="public"):
        evidence(evidence_class="public_context", source_kind="synthetic", doc_id="d", chunk_id="c")


def test_rows_must_match_declared_columns():
    with pytest.raises(ValidationError, match="columns"):
        result(rows=[{"month": "2026-10-01", "sales": 10.0}])


def test_evidence_from_another_build_is_rejected():
    with pytest.raises(ValidationError, match="data_build_id"):
        result(evidence=[evidence(data_build_id="b2")])


def test_result_survives_a_json_round_trip_through_mcp():
    r = result()
    assert ToolResult.model_validate_json(r.model_dump_json()) == r


def test_scope_rejects_unknown_fields_and_reversed_periods():
    with pytest.raises(ValidationError):
        Scope(as_of_date=date(2026, 10, 31), dealer="D0001")
    with pytest.raises(ValidationError, match="period"):
        Scope(as_of_date=date(2026, 10, 31), period_start=date(2026, 2, 1), period_end=date(2026, 1, 1))


def test_chart_spec_cannot_carry_plotted_values():
    with pytest.raises(ValidationError):
        ChartSpec(chart_type="line", title="t", result_ref="r1", x="month", y=["retail_usd"], values=[1, 2])


def recommendation(**kw):
    return Recommendation(**{"action_id": "ACT-03", "playbook_version": "1", "subject_ids": ["D0001"],
                             "data_build_id": "b1", "rationale": "r", "evidence_ids": ["ev_1"],
                             "feasibility": "verified", "owner_role": "Territory manager"} | kw)


def test_recommendation_needs_evidence_and_cannot_be_verified_with_open_approvals():
    with pytest.raises(ValidationError):
        recommendation(evidence_ids=[])
    with pytest.raises(ValidationError, match="unresolved"):
        recommendation(unresolved_approvals=["dealer consent"])


def test_failed_validation_cannot_carry_a_recommendation():
    ok = dict(answer="a", route="investigation", mode="llm", recommendation=recommendation())
    InvestigationResult(**ok, validation=ValidationResult(passed=True))
    with pytest.raises(ValidationError, match="failed validation"):
        InvestigationResult(**ok, validation=ValidationResult(passed=False, failures=["number not in evidence"]))
