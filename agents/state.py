"""LangGraph state for one investigation (C3: defined here, not in contracts/)."""
import operator
from typing import Annotated, Literal, TypedDict

from typing import Any

from contracts.models import ChartSpec, EvidenceRecord, RetrievedPassage, Scope, ToolResult, TraceEvent


class InvestigationState(TypedDict, total=False):
    question: str
    scope: Scope
    incident_id: str | None
    intent: Any                                    # agents.router.Intent
    route: Literal["data", "knowledge", "investigation", "abstain"]
    abstain_reason: str
    results: dict[str, ToolResult]
    evidence: list[EvidenceRecord]
    subjects: list[str]
    charts: list[ChartSpec]
    sufficient: bool
    tool_name: str
    decisions: list[dict]
    chosen: dict
    signal: str                                    # deterministic check of the forecast against observed results
    unavailable: str                               # why a model forecast could not be served
    outage: bool                                   # generation failed or ran out of time
    index_id: str
    passages: list[RetrievedPassage]
    answerable: bool
    answer: str
    citations: list[str]
    mode: Literal["llm", "deterministic_fallback"]
    attempt: int                                   # generation attempts so far (1 + retries)
    failures: list[str]                            # validator failures from the latest attempt
    passed: bool
    trace: Annotated[list[TraceEvent], operator.add]
