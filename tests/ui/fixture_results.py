"""fixture_*: invented data for tests only. Never import this from application code."""
from datetime import date

from contracts.models import Column, EvidenceRecord, Scope, ToolResult

fixture_scope = Scope(as_of_date=date(2026, 10, 31), territory_id="T01")
FIXTURE_BUILD = "fixture_build_1"


def fixture_evidence(build=FIXTURE_BUILD, metric="retail_usd"):
    return EvidenceRecord(evidence_class="observation", metric=metric, value=1.0, unit="USD", scope=fixture_scope,
                          source_kind="synthetic", data_build_id=build)


def fixture_trend(build=FIXTURE_BUILD, rows=None):
    """Invented monthly trend: actual to October, forecast after, target throughout."""
    rows = rows if rows is not None else [
        {"month": "2026-09-01", "actual_usd": 100.0, "target_usd": 110.0, "forecast_usd": None},
        {"month": "2026-10-01", "actual_usd": 90.0, "target_usd": 110.0, "forecast_usd": 90.0},
        {"month": "2026-11-01", "actual_usd": None, "target_usd": 120.0, "forecast_usd": 95.0},
    ]
    return ToolResult(data_build_id=build, columns=[
        Column(name="month", type="date"), Column(name="actual_usd", type="number", unit="USD"),
        Column(name="target_usd", type="number", unit="USD"), Column(name="forecast_usd", type="number", unit="USD")],
        rows=rows, evidence=[fixture_evidence(build)])


def fixture_dealers(build=FIXTURE_BUILD):
    rows = [{"dealer_id": "D1", "shortfall_usd": 5.0, "risk": 0.2}, {"dealer_id": "D2", "shortfall_usd": 30.0, "risk": 0.7},
            {"dealer_id": "D3", "shortfall_usd": 12.0, "risk": 0.4}]
    return ToolResult(data_build_id=build, columns=[
        Column(name="dealer_id", type="string"), Column(name="shortfall_usd", type="number", unit="USD"),
        Column(name="risk", type="number", unit="probability")], rows=rows, evidence=[fixture_evidence(build)])


def fixture_kpis(build=FIXTURE_BUILD):
    from contracts.models import Column, ToolResult
    return ToolResult(data_build_id=build, columns=[
        Column(name="retail_revenue", type="number", unit="USD"), Column(name="target_attainment", type="number", unit="ratio"),
        Column(name="projected_shortfall", type="number", unit="USD"), Column(name="dealers_at_risk", type="integer")],
        rows=[{"retail_revenue": 24_800_000.0, "target_attainment": None, "projected_shortfall": 3_200_000.0,
               "dealers_at_risk": 18}], warnings=["target_attainment is null: target is zero or missing"],
        evidence=[fixture_evidence(build)])


def fixture_recommendation(feasibility="verified", approvals=()):
    from contracts.models import Recommendation
    return Recommendation(action_id="ACT-03", playbook_version="fixture_v1", subject_ids=["D0001"],
                          data_build_id=FIXTURE_BUILD, rationale="fixture rationale", evidence_ids=["ev_1"],
                          feasibility=feasibility, unresolved_approvals=list(approvals), owner_role="regional_manager")


def fixture_investigation(mode="deterministic_fallback"):
    from contracts.models import ChartSpec, InvestigationResult, RetrievedPassage, TraceEvent, ValidationResult
    return InvestigationResult(
        answer="Fixture answer: dealer D0001 is behind plan.", route="investigation", mode=mode,
        validation=ValidationResult(passed=True), evidence=fixture_trend().evidence,
        passages=[RetrievedPassage(doc_id="doc1", chunk_id="c1", title="Fixture doc", publisher="Fixture publisher",
                                   url="https://example.invalid/doc", text="fixture passage", published_on=None, score=0.5)],
        results={"r1": fixture_trend()},
        chart_specs=[ChartSpec(chart_type="line", title="Fixture trend", result_ref="r1", x="month",
                               y=["actual_usd", "forecast_usd"], forecast_columns=["forecast_usd"])],
        recommendation=fixture_recommendation(),
        trace=[TraceEvent(tool="get_sales_metrics", arguments={"grain": "month"}, duration_ms=12.5)])
