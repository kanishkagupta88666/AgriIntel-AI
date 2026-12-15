"""Deterministic evidence validator for knowledge answers. No model is involved."""
import re

from contracts.models import RetrievedPassage, ValidationResult

_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
_CITED_ID = re.compile(r"\[[^\]]*#\d+\]")


def _norm(text: str) -> str:
    return text.replace(",", "")


def numbers_in(text: str) -> set[str]:
    return {_norm(n).rstrip(".") for n in _NUMBER.findall(_CITED_ID.sub(" ", text))}


def validate_knowledge_answer(answer: str, citations: list[str], passages: list[RetrievedPassage],
                              question: str = "") -> ValidationResult:
    """Every citation must be a retrieved chunk; every number must appear in a cited passage (or the question)."""
    by_id = {p.chunk_id: p for p in passages}
    failures = []
    if not citations:
        failures.append("answer cites no passage")
    for c in citations:
        if c not in by_id:
            failures.append(f"citation {c!r} is not a retrieved chunk")
    cited_text = _norm(" ".join(by_id[c].text for c in citations if c in by_id))
    allowed = numbers_in(question)
    for n in sorted(numbers_in(answer) - allowed):
        if not re.search(rf"(?<![\d.]){re.escape(n)}(?![\d])", cited_text):
            failures.append(f"number {n} is not in any cited passage")
    return ValidationResult(passed=not failures, failures=failures)
