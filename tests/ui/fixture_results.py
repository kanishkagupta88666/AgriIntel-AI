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
