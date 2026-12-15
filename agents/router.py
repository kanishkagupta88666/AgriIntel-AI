"""Deterministic first-slice router. A model-based router belongs to the full three-agent workflow."""
import re

_METRIC = re.compile(r"\b(dealers?|territor\w+|sales|sold|targets?|attainment|inventory|stock|shortfall|"
                     r"risk|forecast|revenue|retail|wholesale|units?)\b", re.I)
_ABOUT_DEALERS = re.compile(r"\b(dealers?|territor\w+|our|my)\b|\bFieldstar|Harvex|Terrafarm|Prairieline", re.I)
_WHY = re.compile(r"\b(why|should|what (can|do)|recommend|action|intervene)\b", re.I)


def classify(question: str) -> str:
    """'knowledge' unless the question needs the company's own (simulated) metrics."""
    if _ABOUT_DEALERS.search(question) and _METRIC.search(question):
        return "investigation" if _WHY.search(question) else "data"
    return "knowledge"
