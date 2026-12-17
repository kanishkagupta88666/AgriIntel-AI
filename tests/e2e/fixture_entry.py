"""fixture_*: a labelled stand-in for agents.workflow.investigate, used ONLY by the browser tests through
AGRIINTEL_INVESTIGATE_ENTRY. It answers from invented data and says so. Only explicit sample sessions may load this fixture."""
from contracts.models import (ChartSpec, InvestigationResult, Recommendation, TraceEvent, ValidationResult)
from tests.ui.fixture_results import fixture_evidence, fixture_trend

BUILD = "fixture-build-001"


def investigate(question, scope, incident_id=None):
    if "FAIL" in question:
        raise RuntimeError("fixture backend refused the request")
    dealer = scope.dealer_id or "D0000"
    trend = fixture_trend(build=BUILD)
    trend = trend.model_copy(update={"evidence": [fixture_evidence(BUILD)]})
    rec = Recommendation(action_id="ACT-03", playbook_version="fixture_v1", subject_ids=[dealer], data_build_id=BUILD,
                         rationale="Fixture rationale: hold a performance discussion.", evidence_ids=[trend.evidence[0].evidence_id],
                         feasibility="verified", owner_role="regional_manager")
    return InvestigationResult(
        answer=f"Fixture answer (invented, from the browser-test stand-in): dealer {dealer} is behind plan.",
        route="investigation", mode="deterministic_fallback", validation=ValidationResult(passed=True), evidence=trend.evidence,
        results={"r1": trend}, recommendation=rec,
        chart_specs=[ChartSpec(chart_type="line", title="Fixture trend", result_ref="r1", x="month",
                               y=["actual_usd", "target_usd"])],
        trace=[TraceEvent(tool="fixture.router", duration_ms=1.0), TraceEvent(tool="fixture.get_sales_metrics", duration_ms=2.0)])


def fixture_gate(con, pid, event, role, rec, last):
    """Isolated UI controls only. Never authorizes a published data build."""
    if rec.data_build_id != BUILD or event in ("resolve_approval", "revalidate"):
        raise ValueError("Only the isolated fixture workflow is supported")
