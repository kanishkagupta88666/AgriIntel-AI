"""Types that cross a workstream boundary (docs/INTERFACE_CONTRACTS.md, C3).

Owner: integration lead. Agents import these and request changes; they don't edit them.
Money is stored and summed as DECIMAL in DuckDB and leaves the metric service as a rounded number.
"""
import hashlib
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

EvidenceClass = Literal["observation", "prediction", "attribution", "public_context", "hypothesis",
                        "synthetic_policy", "scenario_estimate"]
# G-16 (DATA_QUALITY_AUDIT section 10). "available" is the default so existing producers stay valid.
Availability = Literal["available", "missing", "not_applicable", "undefined"]
Freshness = Literal["current", "stale", "unknown"]
# Fields added after evidence IDs were first stored. At their defaults they are left out of the ID,
# so records created before the change keep their IDs.
_ID_NEUTRAL_DEFAULTS = {"availability": "available", "assumption_ids": [],
                        "source_version": None, "index_id": None}


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, protected_namespaces=())


class Scope(Contract):
    """Shared filters. Unknown IDs are rejected by the service that resolves them."""
    as_of_date: date
    territory_id: str | None = None
    dealer_id: str | None = None
    product_family: str | None = None
    hp_band: str | None = None
    period_start: date | None = None
    period_end: date | None = None

    @model_validator(mode="after")
    def _ordered(self):
        if self.period_start and self.period_end and self.period_start > self.period_end:
            raise ValueError("period_start is after period_end")
        return self


class EvidenceRecord(Contract):
    """One citable fact. The ID is derived, so the dashboard and the Copilot cite the same one."""
    evidence_id: str = ""
    evidence_class: EvidenceClass
    metric: str | None = None
    value: float | int | str | None = None
    unit: str | None = None
    scope: Scope
    source_kind: Literal["synthetic", "public", "assumption"]
    data_build_id: str
    model_id: str | None = None
    doc_id: str | None = None
    chunk_id: str | None = None
    availability: Availability = "available"
    assumption_ids: list[str] = []
    source_version: str | None = None
    index_id: str | None = None

    @model_validator(mode="after")
    def _identify(self):
        if self.availability != "available" and self.value is not None:
            raise ValueError(f"a {self.availability} value must have no value: show it as not available, never 0")
        if self.evidence_class == "observation" and self.model_id:
            raise ValueError("model output cannot be an observation: use prediction or attribution")
        if self.evidence_class == "scenario_estimate":
            if not self.assumption_ids:
                raise ValueError("scenario_estimate evidence needs assumption_ids")
            if self.source_kind != "assumption":
                raise ValueError("scenario_estimate evidence must have source_kind 'assumption'")
        elif self.assumption_ids:
            raise ValueError("assumption_ids are only for scenario_estimate evidence")
        if self.evidence_class in ("prediction", "attribution") and not self.model_id:
            raise ValueError(f"{self.evidence_class} evidence needs a model_id")
        if self.evidence_class == "public_context":
            if self.source_kind != "public":
                raise ValueError("public_context evidence must have source_kind 'public'")
            if not (self.doc_id and self.chunk_id):
                raise ValueError("public_context evidence needs doc_id and chunk_id")
        drop = {k for k, v in _ID_NEUTRAL_DEFAULTS.items() if getattr(self, k) == v}
        key = self.model_dump_json(exclude={"evidence_id", "value", "unit"} | drop)
        expected = "ev_" + hashlib.sha256(key.encode()).hexdigest()[:16]
        if self.evidence_id not in ("", expected):
            raise ValueError("evidence_id is derived from the record and cannot be set")
        object.__setattr__(self, "evidence_id", expected)
        return self


class Column(Contract):
    name: str
    type: Literal["string", "number", "integer", "date", "boolean"]
    unit: str | None = None


class ToolResult(Contract):
    """Return type of every metric function and MCP tool. Undefined ratios are null plus a warning."""
    data_build_id: str
    columns: list[Column] = []
    rows: list[dict[str, Any]] = []
    evidence: list[EvidenceRecord] = []
    warnings: list[str] = []
    error: str | None = None
    freshness: Freshness = "unknown"  # G-16: "current" only if checked against the active snapshot
    snapshot_published_at: datetime | None = None

    @model_validator(mode="after")
    def _consistent(self):
        if self.freshness == "current" and self.snapshot_published_at is None:
            raise ValueError("a current result needs snapshot_published_at")
        names = {c.name for c in self.columns}
        if any(set(row) != names for row in self.rows):
            raise ValueError("every row must have exactly the declared columns")
        if any(e.data_build_id != self.data_build_id for e in self.evidence):
            raise ValueError("evidence data_build_id differs from the result's")
        return self


def is_current(result: ToolResult, active_build_id: str) -> bool:
    """True only if the result says current and comes from the snapshot that is active now."""
    return result.freshness == "current" and result.data_build_id == active_build_id


class IndexPublicationMetadata(Contract):
    """Published RAG index pointer; separate from the warehouse data build."""
    index_id: str = Field(pattern=r"^idx_[0-9a-f]{12,64}$")
    data_build_id: str
    corpus_schema_version: str
    knowledge_as_of: date
    published_at: datetime
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class DatasetReleaseMetadata(Contract):
    """Private dataset release manifest used for distribution, never activation."""
    data_build_id: str
    schema_version: str
    generator_commit: str
    manifest_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    warehouse_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    parquet_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    released_at: datetime
    private: bool = True


class SnapshotPointer(Contract):
    """Active snapshot and optional model/index compatibility pointers."""
    data_build_id: str
    as_of_date: date
    risk_model_id: str | None = None
    forecast_model_id: str | None = None
    demand_model_id: str | None = None
    opportunity_bundle_id: str | None = None
    index_id: str | None = None
    published_at: datetime | None = None
    status: Literal["published", "preview"] = "preview"


class DemandForecastRequest(Contract):
    scope: Scope
    horizon_months: Literal[1, 2, 3] = 3
    demand_model_id: str
    data_build_id: str


class DealerComparisonRequest(Contract):
    scope: Scope
    dealer_ids: list[str] | None = None
    horizon_months: Literal[1, 3, 12] = 12


class TradeCandidateRequest(Contract):
    scope: Scope
    limit: int = Field(default=20, ge=1, le=1000)
    require_dealer_consent: bool = True


class ScenarioSimulationRequest(Contract):
    scope: Scope
    price_change_pct: float = Field(default=0.0, ge=-15.0, le=15.0)
    rate_change_points: float = Field(default=0.0, ge=-3.0, le=3.0)


class CRMConversionRequest(Contract):
    scope: Scope
    horizon_months: Literal[3] = 3
    quoted_product_id_required: bool = True


class PerPredictionExplanation(Contract):
    prediction_id: str
    model_id: str
    data_build_id: str
    base_value: float
    margin: float
    contributions: dict[str, float]


class RetrievedPassage(Contract):
    doc_id: str
    chunk_id: str
    title: str
    publisher: str
    url: str
    text: str
    published_on: date | None = None  # None means the source states no date
    score: float
    index_id: str | None = None
    source_version: str | None = None


class ChartSpec(Contract):
    """What to draw, never the values: those come from the referenced ToolResult."""
    chart_type: Literal["line", "bar", "scatter", "heatmap", "funnel", "shap",
                        "waterfall", "before_after"]
    title: str
    result_ref: str
    x: str
    y: list[str] = Field(min_length=1)
    series: str | None = None
    forecast_columns: list[str] = []


class Recommendation(Contract):
    action_id: str = Field(pattern=r"^ACT-\d{2}$")
    playbook_version: str
    subject_ids: list[str] = Field(min_length=1)
    data_build_id: str
    rationale: str
    evidence_ids: list[str] = Field(min_length=1)
    feasibility: Literal["verified", "conditional", "infeasible"]
    unresolved_approvals: list[str] = []
    owner_role: str
    outcome_metric: str | None = None
    outcome_horizon_days: int | None = None

    @model_validator(mode="after")
    def _feasible(self):
        if self.feasibility == "verified" and self.unresolved_approvals:
            raise ValueError("a recommendation with unresolved approvals cannot be 'verified'")
        return self


class ValidationResult(Contract):
    passed: bool
    failures: list[str] = []


class TraceEvent(Contract):
    tool: str
    arguments: dict[str, Any] = {}
    duration_ms: float
    error: str | None = None


class BenchmarkQuestion(Contract):
    """Versioned independent Copilot evaluation item."""
    question_id: str = Field(pattern=r"^[A-Z]+-[0-9]+$")
    text: str
    capability: str
    expected_answer_type: Literal["metric", "ranked_list", "series", "passage", "abstain"]
    source_author: Literal["independent"]
    schema_version: str


class GovernedMetricRequest(Contract):
    """Typed read-only analytical request; no SQL text is accepted."""
    metric: Literal["retail_revenue", "wholesale_revenue", "target_attainment",
                    "inventory_units", "aged_inventory", "crm_conversion",
                    "customer_revenue", "dealer_service_revenue"]
    scope: Scope
    grain: Literal["territory", "dealer", "family", "customer", "month", "quarter"]
    limit: int = Field(default=100, ge=1, le=1000)


class GrowthOpportunityRequest(Contract):
    opportunity_type: Literal["replacement", "ptx", "winback", "aftermarket"]
    scope: Scope
    limit: int = Field(default=100, ge=1, le=1000)


class GrowthOpportunity(Contract):
    opportunity_id: str
    opportunity_type: Literal["replacement", "ptx", "winback", "aftermarket"]
    subject_ids: list[str] = Field(min_length=1)
    gross_potential_usd: float | None = None
    score: float | None = None
    evidence_ids: list[str] = Field(min_length=1)
    data_build_id: str


class CommercialRanking(Contract):
    ranking_id: str
    ranking_version: str
    data_build_id: str
    model_ids: list[str]
    opportunity_bundle_id: str | None = None
    subject_ids: list[str] = Field(min_length=1)
    score: float
    denominator_unit: Literal["expected_shortfall_usd", "probability", "gross_potential_usd"]
    evidence_ids: list[str] = Field(min_length=1)


class InvestigationResult(Contract):
    """Return type of agents.workflow.investigate()."""
    answer: str
    route: Literal["data", "knowledge", "investigation", "abstain"]
    mode: Literal["llm", "deterministic_fallback"]
    validation: ValidationResult
    evidence: list[EvidenceRecord] = []
    passages: list[RetrievedPassage] = []
    results: dict[str, ToolResult] = {}
    chart_specs: list[ChartSpec] = []
    recommendation: Recommendation | None = None
    review_options: list[Recommendation] = []
    trace: list[TraceEvent] = []

    @model_validator(mode="after")
    def _fail_closed(self):
        if self.recommendation and not self.validation.passed:
            raise ValueError("a result with failed validation cannot carry a recommendation")
        return self
