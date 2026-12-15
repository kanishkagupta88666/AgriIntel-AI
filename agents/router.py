"""Deterministic router and entity resolution for the first slice. IDs are matched, never guessed."""
import re
from dataclasses import dataclass

_METRIC = re.compile(r"\b(sales|sold|targets?|attainment|inventory|stock|shortfall|risk|revenue|retail|wholesale|"
                     r"units?|miss(es|ed)?|performance|aging|aged|supply)\b", re.I)
_ABOUT_DEALERS = re.compile(r"\b(dealers?\w*|territor\w+|our|my)\b|\bD\d{3,4}\b|\bT\d{2}\b", re.I)
_WHY = re.compile(r"\b(why|should|what (can|do)|recommend\w*|action|intervene|next step|discuss)\b", re.I)
_INVENTORY = re.compile(r"\b(inventory|stock|aging|aged|floorplan|supply)\b", re.I)
_PREDICTIVE = re.compile(r"\b(risk\w*|likely|miss(es)?|shortfall|forecast\w*|expected|projected|will|going to)\b", re.I)
_DEALER = re.compile(r"\bD\d{3,4}\b")
_TERRITORY = re.compile(r"\bT\d{2}\b")


@dataclass(frozen=True)
class Intent:
    route: str                    # knowledge | data | investigation
    dealer_id: str | None = None
    territory_id: str | None = None
    inventory: bool = False       # the data question is about stock rather than sales
    wants_action: bool = False
    predictive: bool = False      # asks about future outcomes: answered from the verified risk and revenue models


def classify(question: str) -> str:
    return parse(question).route


def parse(question: str) -> Intent:
    dealer = _DEALER.search(question)
    territory = _TERRITORY.search(question)
    if _ABOUT_DEALERS.search(question) and _METRIC.search(question):
        why = bool(_WHY.search(question))
        return Intent("investigation" if why else "data", dealer.group(0) if dealer else None,
                      territory.group(0) if territory else None, bool(_INVENTORY.search(question)), why, bool(_PREDICTIVE.search(question)))
    return Intent("knowledge")
