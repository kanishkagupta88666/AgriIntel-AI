"""Contract C3 (docs/architecture/INTERFACE_CONTRACTS.md): types that cross a workstream boundary."""
from datetime import date

import pytest
from pydantic import ValidationError

from contracts.models import (BenchmarkQuestion, ChartSpec, Column, EvidenceRecord, GovernedMetricRequest,
                              GrowthOpportunityRequest, IndexPublicationMetadata, InvestigationResult,
                              Recommendation, Scope, ToolResult, ValidationResult,
                              SnapshotPointer, DemandForecastRequest, DealerComparisonRequest,
                              TradeCandidateRequest, ScenarioSimulationRequest, CRMConversionRequest,
                              PerPredictionExplanation, CommercialRanking)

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


@pytest.mark.parametrize("chart_type", ["heatmap", "funnel", "shap", "waterfall", "before_after"])
def test_codex_chart_contract_extensions(chart_type):
    assert ChartSpec(chart_type=chart_type, title="t", result_ref="r1", x="x", y=["y"]).chart_type == chart_type


def test_index_publication_metadata_contract():
    m = IndexPublicationMetadata(index_id="idx_123456789abc", data_build_id="b1",
                                 corpus_schema_version="rag-v1", knowledge_as_of=date(2026, 10, 31),
                                 published_at=__import__("datetime").datetime(2026, 12, 16),
                                 sha256="a" * 64)
    assert m.index_id == "idx_123456789abc"


def test_independent_benchmark_question_contract():
    q = BenchmarkQuestion(question_id="DLR-01", text="Which dealers are likely to miss?",
                          capability="Dealer sales risk", expected_answer_type="ranked_list",
                          source_author="independent", schema_version="bench-v1")
    assert q.expected_answer_type == "ranked_list"


def test_governed_requests_do_not_accept_sql():
    m = GovernedMetricRequest(metric="target_attainment", scope=SCOPE, grain="dealer")
    assert m.grain == "dealer"
    with pytest.raises(ValidationError):
        GovernedMetricRequest(metric="target_attainment", scope=SCOPE, grain="dealer", sql="select 1")
    g = GrowthOpportunityRequest(opportunity_type="replacement", scope=SCOPE)
    assert g.limit == 100


def test_p03_contract_ids_and_horizons():
    sp = SnapshotPointer(data_build_id="b1", as_of_date=date(2026, 10, 31),
                         risk_model_id="risk-1", forecast_model_id="forecast-1",
                         demand_model_id="demand-1", opportunity_bundle_id="opportunity-1")
    assert sp.demand_model_id == "demand-1"
    d = DemandForecastRequest(scope=SCOPE, horizon_months=3, demand_model_id="demand-1", data_build_id="b1")
    assert d.horizon_months == 3
    with pytest.raises(ValidationError):
        DemandForecastRequest(scope=SCOPE, horizon_months=4, demand_model_id="demand-1", data_build_id="b1")


def test_p03_operation_contract_bounds_and_explanation():
    t = TradeCandidateRequest(scope=SCOPE)
    assert t.require_dealer_consent
    s = ScenarioSimulationRequest(scope=SCOPE, price_change_pct=10, rate_change_points=2)
    assert s.price_change_pct == 10
    with pytest.raises(ValidationError):
        ScenarioSimulationRequest(scope=SCOPE, price_change_pct=20)
    c = CRMConversionRequest(scope=SCOPE)
    assert c.quoted_product_id_required
    e = PerPredictionExplanation(prediction_id="pred-1", model_id="risk-1", data_build_id="b1",
                                  base_value=0.1, margin=0.2, contributions={"age": 0.05})
    assert e.prediction_id == "pred-1"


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
