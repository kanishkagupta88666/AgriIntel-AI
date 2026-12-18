"""Deterministic evidence validator. No model is involved.

An answer passes only if (1) it cites something, (2) every citation is a passage or evidence record that was
actually retrieved or computed in this investigation, and (3) every number it states can be traced to a cited
passage, a cited evidence value (allowing percent and thousand/million/billion scaling and printed rounding) or
the question.

The workflow also runs `check_claims`, which requires every sentence to be supported by one cited item
(agents/entailment.py, fail closed), plus units, dates, forecast and attribution wording and open approvals, and
`check_structure` (charts, evidence build, passage dates). The question is never a source of support.
"""
import re
from datetime import date

from agents.entailment import statement, unsupported  # noqa: F401 - statement is re-exported
from contracts.models import ChartSpec, EvidenceRecord, RetrievedPassage, ToolResult, ValidationResult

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
    # "lowers risk by 2.66" states a negative contribution by its size; the direction is not checked
    values += [abs(float(by_ev[c].value)) for c in citations if c in by_ev and by_ev[c].unit == "log-odds"]
    # policy_text is the deterministic playbook decision. The question is not evidence: echoing it proves nothing.
    allowed = numbers_in(policy_text)
    for n in sorted(numbers_in(answer) - allowed):
        if not number_supported(n, cited_text, values):
            failures.append(f"number {n} is not supported by any cited passage or evidence value")
    return ValidationResult(passed=not failures, failures=failures)


_MONEY = re.compile(r"\$\s?(\d[\d,]*(?:\.\d+)?)")
_PERCENT = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s?(?:%|percent\b)")
_UNIT_RULES = ((_MONEY, ("USD",), "USD"), (_PERCENT, ("ratio", "probability", "percent"), "a ratio or probability"))
_HEDGE = {"prediction": (re.compile(r"forecast|predict|project|model|likel|expected|risk", re.I),
                         "a model forecast is stated without saying it is one"),
          "attribution": (re.compile(r"model|contribut|driver|associated", re.I),
                          "a model attribution is stated without saying it describes the model")}


def check_claims(answer: str, citations: list[str], passages: list[RetrievedPassage],
                 evidence: list[EvidenceRecord], question: str, as_of: date, policy_text: str = "",
                 open_approvals: bool = False) -> list[str]:
    """Checks beyond number tracing. Returns failure messages."""
    cited = [e for e in evidence if e.evidence_id in citations]
    text = " ".join(p.text for p in passages if p.chunk_id in citations)
    background = _norm(f"{text} {policy_text}")
    failures = []
    for pattern, units, label in _UNIT_RULES:
        values = [float(e.value) for e in cited if e.unit in units and isinstance(e.value, (int, float))]
        for n in {_norm(m) for m in pattern.findall(answer)}:
            if not number_supported(n, background, values):
                failures.append(f"{n} is written as {label} but no cited {label} value matches it")
    dates = {as_of} | {p.published_on for p in passages if p.published_on}
    dates |= {d for e in cited for d in (e.scope.as_of_date, e.scope.period_start, e.scope.period_end) if d}
    iso = {d.isoformat() for d in dates} | set(_ISO_DATE.findall(background))
    years = {str(d.year) for d in dates} | {m.group(0) for m in _YEAR.finditer(background)}
    stated = _IDS.sub(" ", answer)
    failures += [f"date {d} is not in the cited evidence" for d in set(_ISO_DATE.findall(stated)) - iso]
    failures += [f"year {y} is not in the cited evidence"
                 for y in {m.group(0) for m in _YEAR.finditer(_ISO_DATE.sub(" ", stated))} - years]
    for cls, (wording, message) in _HEDGE.items():
        if any(e.evidence_class == cls for e in cited) and not wording.search(answer):
            failures.append(message)
    attributions = [e for e in evidence if e.evidence_class == "attribution"]
    if attributions and re.search(r"\bwhy\b", question, re.I) and not any(e in cited for e in attributions):
        failures.append("the question asks why, but no model attribution is cited")
    if open_approvals and any(c.startswith("playbook:") for c in citations) and "approv" not in answer.lower():
        failures.append("the recommended action needs an approval that the answer does not mention")
    failures += [f"sentence is not supported by any single cited item: {s[:160]!r}" for s in
                 unsupported(answer, [p for p in passages if p.chunk_id in citations], cited, policy_text)]
    return failures


def check_structure(charts: list[ChartSpec], results: dict[str, ToolResult], evidence: list[EvidenceRecord],
                    passages: list[RetrievedPassage], as_of: date) -> list[str]:
    """Checks that hold for every result, generated or not."""
    failures = []
    for c in charts:
        res = results.get(c.result_ref)
        if res is None or not res.rows:
            failures.append(f"chart {c.title!r} refers to a result with no rows: {c.result_ref}")
            continue
        missing = [n for n in (c.x, *c.y, *([c.series] if c.series else [])) if n not in {col.name for col in res.columns}]
        if missing:
            failures.append(f"chart {c.title!r} names columns its result does not have: {missing}")
    builds = {r.data_build_id for r in results.values()}
    builds |= {e.data_build_id for e in evidence if e.source_kind == "synthetic"}
    if len(builds) > 1:
        failures.append(f"more than one data build in one answer: {sorted(builds)}")
    failures += [f"passage {p.chunk_id} is dated after the knowledge date" for p in passages
                 if p.published_on and p.published_on > as_of]
    return failures


def validate_knowledge_answer(answer: str, citations: list[str], passages: list[RetrievedPassage],
                              question: str = "") -> ValidationResult:
    """Session-1 entry point, kept: passages only."""
    return validate_answer(answer, citations, passages, None, question)
