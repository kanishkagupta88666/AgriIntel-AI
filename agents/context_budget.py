"""Fits facts, notes and passages into the limits in model_config, dropping whole lines so that a figure never loses
its unit, date, ID or class. What was left out is counted and told to the model and the trace."""
import math
import re

from contracts.models import RetrievedPassage

_WORD = re.compile(r"[a-z]{4,}|\b[a-z]\d{2,}\b", re.I)


def tokens(text: str) -> int:
    """A deliberately high estimate: IDs, dates and figures take more tokens per character than prose."""
    return math.ceil(len(text) / 3)


def _words(text: str) -> set[str]:
    return {w.lower().rstrip("s") for w in _WORD.findall(text)}


def relevance(text: str, question: str) -> int:
    """Shared words, with a dealer, territory, customer or family named in the question counting most."""
    shared = _words(text.replace("_", " ")) & _words(question.replace("_", " "))
    return sum(10 if any(c.isdigit() for c in w) else 1 for w in shared)


def fit_lines(lines: list[str], budget: int, question: str) -> tuple[list[str], int]:
    """The most relevant lines that fit, in their original order, and how many were left out."""
    order = sorted(range(len(lines)), key=lambda i: (-relevance(lines[i], question), i))
    kept, used = set(), 0
    for i in order:
        cost = tokens(lines[i])
        if used + cost <= budget:
            kept.add(i)
            used += cost
    return [lines[i] for i in sorted(kept)], len(lines) - len(kept)


def fit_passages(passages: list[RetrievedPassage], budget: int) -> list[RetrievedPassage]:
    """Equal shares, cut at the end of a sentence. The start of a passage is kept, so a quote still matches it."""
    out = []
    for i, p in enumerate(passages):
        share = budget // (len(passages) - i)
        text = p.text
        if tokens(text) > share:
            head = text[:share * 3]
            ends = [m.end() for m in re.finditer(r"[.!?](?=\s|$)", head)]
            text = head[:ends[-1]] if ends else ""
        if text:
            out.append(p if text == p.text else p.model_copy(update={"text": text}))
            budget -= tokens(text)
    return out
