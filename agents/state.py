"""LangGraph state for one investigation (C3: defined here, not in contracts/)."""
import operator
from typing import Annotated, Literal, TypedDict

from contracts.models import RetrievedPassage, Scope, TraceEvent


class InvestigationState(TypedDict, total=False):
    question: str
    scope: Scope
    incident_id: str | None
    route: Literal["data", "knowledge", "investigation", "abstain"]
    abstain_reason: str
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
