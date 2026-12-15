"""Deterministic evidence validator. No model is involved.

An answer passes only if (1) it cites something, (2) every citation is a passage or evidence record that was
actually retrieved or computed in this investigation, and (3) every number it states can be traced to a cited
passage, a cited evidence value (allowing percent and thousand/million/billion scaling and printed rounding) or
the question. Dates and years are not checked: a stated limitation.
"""
import re

from contracts.models import EvidenceRecord, RetrievedPassage, ValidationResult

_NUMBER = re.compile(r"(?<![A-Za-z_\d.])\d[\d,]*(?:\.\d+)?")  # digits inside labels such as D0049 or Q3 are not figures
_IDS = re.compile(r"\[[^\]]*#\d+\]|\bev_[0-9a-f]{8,}\b|\b[a-z0-9_]+#\d{4}\b|\bACT-\d{2}\b|\bplaybook:ACT-\d{2}\b")
_ISO_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
_YEAR = re.compile(r"\b(19|20)\d{2}\b")
SCALES = (1.0, 100.0, 1e-3, 1e-6, 1e-9)  # value as is, as a percent, in thousands, millions, billions


def _norm(text: str) -> str:
    return text.replace(",", "")


def numbers_in(text: str) -> set[str]:
    cleaned = _YEAR.sub(" ", _ISO_DATE.sub(" ", _IDS.sub(" ", text)))
    return {_norm(n).rstrip(".") for n in _NUMBER.findall(cleaned)}


def _matches_value(printed: str, value: float) -> bool:
    n = float(printed)
    decimals = len(printed.split(".")[1]) if "." in printed else 0
    tol = 0.5 * 10 ** (-decimals) + 1e-9
    return any(abs(n - value * s) <= tol * (1 if s <= 1 else 1) + abs(value * s) * 1e-9 for s in SCALES)


def number_supported(printed: str, passages_text: str, values: list[float]) -> bool:
    if re.search(rf"(?<![\d.]){re.escape(printed)}(?![\d])", passages_text):
        return True
    return any(_matches_value(printed, v) for v in values)


def validate_answer(answer: str, citations: list[str], passages: list[RetrievedPassage],
                    evidence: list[EvidenceRecord] | None = None, question: str = "",
                    policy_text: str = "", extra_ids: frozenset[str] = frozenset()) -> ValidationResult:
    by_chunk = {p.chunk_id: p for p in passages}
    by_ev = {e.evidence_id: e for e in (evidence or [])}
    failures = []
    if not citations:
        failures.append("answer cites no passage or evidence record")
    for c in citations:
        if c not in by_chunk and c not in by_ev and c not in extra_ids:
            failures.append(f"citation {c!r} was not retrieved or computed in this investigation")
    cited_text = _norm(" ".join(by_chunk[c].text for c in citations if c in by_chunk))
    values = [float(by_ev[c].value) for c in citations
              if c in by_ev and isinstance(by_ev[c].value, (int, float)) and not isinstance(by_ev[c].value, bool)]
    allowed = numbers_in(question) | numbers_in(policy_text)  # policy_text: the deterministic playbook decision
    for n in sorted(numbers_in(answer) - allowed):
        if not number_supported(n, cited_text, values):
            failures.append(f"number {n} is not supported by any cited passage or evidence value")
    return ValidationResult(passed=not failures, failures=failures)


def validate_knowledge_answer(answer: str, citations: list[str], passages: list[RetrievedPassage],
                              question: str = "") -> ValidationResult:
    """Session-1 entry point, kept: passages only."""
    return validate_answer(answer, citations, passages, None, question)
