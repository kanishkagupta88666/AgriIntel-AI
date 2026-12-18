"""LangGraph state for one investigation (C3: defined here, not in contracts/).

Each agent writes its own keys; the others read them. Records that cross the boundary are the contract types.
"""
import operator
from typing import Annotated, Any, Literal, TypedDict

from contracts.models import ChartSpec, EvidenceRecord, RetrievedPassage, Scope, ToolResult, TraceEvent


class InvestigationState(TypedDict, total=False):
    investigation_id: str
    question: str
    scope: Scope                                   # includes the as-of date
    incident_id: str | None
    intent: Any                                    # agents.router.Intent: what to run and with which arguments
    route: Literal["data", "knowledge", "investigation", "abstain"]
    abstain_reason: str
    # query and analytics agent
    results: dict[str, ToolResult]                 # typed tool results, by tool or derived name
    evidence: list[EvidenceRecord]
    subjects: list[str]
    charts: list[ChartSpec]
    sufficient: bool
    tool_name: str
    signal: str                                    # deterministic check of the forecast against observed results
    unavailable: str                               # why a model forecast could not be served
    limitations: list[str]
    # context and research agent
    index_id: str
    passages: list[RetrievedPassage]
    # commercial recommendation agent
    decisions: list[dict]                          # feasibility and approvals per action, in comparison order
    chosen: dict
    policy_evidence: list[EvidenceRecord]          # the synthetic rules the decisions rest on
    requests: dict[str, list[str]]                 # what it still needs: {"analytics": tools, "context": actions}
    # generation, validation and budgets
    outage: bool                                   # generation failed or ran out of time
    answerable: bool
    answer: str
    citations: list[str]
    mode: Literal["llm", "deterministic_fallback"]
    attempt: int                                   # generation attempts so far (1 + retries)
    failures: list[str]                            # validator failures from the latest attempt
    passed: bool
    tokens_used: Annotated[int, operator.add]
    trace: Annotated[list[TraceEvent], operator.add]
