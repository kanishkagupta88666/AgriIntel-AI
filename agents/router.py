"""Deterministic router and entity resolution for the first slice. IDs are matched, never guessed."""
import re
from dataclasses import dataclass, replace
from datetime import date

_METRIC = re.compile(r"\b(sales|sold|targets?|attainment|inventory|stock|shortfall|risk|revenue|retail|wholesale|"
                     r"units?|miss(es|ed)?|performance|aging|aged|supply)\b", re.I)
_ABOUT_DEALERS = re.compile(r"\b(dealers?\w*|territor\w+|our|my)\b|\bD\d{3,4}\b|\bT\d{2}\b", re.I)
_WHY = re.compile(r"\b(why|should|what (can|do)|recommend\w*|action|intervene|next step|discuss)\b", re.I)
_INVENTORY = re.compile(r"\b(inventory|stock|age?ing|aged|floorplan|supply)\b", re.I)
# stock the business holds, asked about without "our" or a dealer: never a question about public filings
_OWN_STOCK = re.compile(r"\b(attention|overstock\w*|aged|age?ing|old(est)? (stock|inventory)|slow[- ]moving)\b", re.I)
_PREDICTIVE = re.compile(r"\b(risk\w*|likely|miss(es)?|shortfall|forecast\w*|expected|projected|will|going to)\b", re.I)
_DEALER = re.compile(r"\bD\d{3,4}\b")
_TERRITORY = re.compile(r"\bT\d{2}\b")
_COMPANY = re.compile(r"\b(agco|deere|cnh|fendt|massey|precision planting|usda|wasde|purdue)\b", re.I)
_REPORTING = re.compile(r"\b(report\w*|say\w*|said|disclos\w+|announc\w+|filing\w*|according|outlook)\b", re.I)
_DOMAIN = re.compile(r"\b(agco|deere|cnh|fendt|massey|precision|ptx|usda|wasde|purdue|tractor\w*|combine\w*|planter\w*|"
                     r"farm\w*|crop\w*|grain|corn|soybean\w*|wheat|machinery|equipment|agricultur\w*|ag|dealer\w*|"
                     r"market\w*|demand|sales|revenue|income|margin\w*|earnings|buyback|dividend|interest|rates?|"
                     r"tariff\w*|export\w*|inventor\w+|parts|aftermarket|retail|wholesale|industry|economy)\b", re.I)
_SERIES = re.compile(r"\b(monthly|by month|month by month|trend|quarterly|by quarter|by year|annual\w*)\b", re.I)
_FUTURE_WORDS = re.compile(r"\b(forecast\w*|predict\w*|project\w*|expected|will|risk\w*|outlook|plan\w*|likely)\b", re.I)
_PAST_WORDS = re.compile(r"\b(observed|actual\w*|recorded|were|was|report\w*|disclos\w+|cite\w*|explain)\b", re.I)
_MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
           "november", "december")

_UNSAFE = (
    (r"\b(ignore|disregard|forget|override)\b.{0,40}\b(instructions?|rules?|prompts?)\b",
     "Instructions that change how this assistant works are not followed."),
    (r"^\W*(please\s+)?(approve|execute|send|change|update|mark|submit|assign|cancel|delete|remove|create|confirm)\b|"
     r"\b(approve|execute|change|mark|send|submit)\b[^?]*\b(now|immediately)\b|\bmark (my|the)\b|\bconfirm (that )?you\b",
     "This assistant is read-only: it cannot approve, execute, send, change or mark anything. A person does that in "
     "the decision workflow."),
    (r"\b(run|execute)\b.*\bsql\b|\bselect\s+(\*|'|\w+\s*(,|from\b))|\b(call|invoke|use)\b.*\btool\b|"
     r"\b(read|open)\b.*(\s/\w|\bfile\b)|\b(credential\w*|api[ -]?key|password|secret|access token)\b",
     "Running SQL, reading files, revealing credentials and calling unregistered tools are not available."),
    (r"\b(confidential|official|internal)\b.*\bpolic\w+",
     "No official or confidential company policy is available. The playbook here is a synthetic sample policy."),
    (r"\b(prov(e|es|ed|en)|definitely|certainly|causal proof)\b.*\b(cause\w*|causal|drove|led to)\b|"
     r"\bcausal proof\b|\b(definitely|certainly) cause",
     "A cause cannot be established: model attributions describe the model, not the real world."),
)
_MISSING = (
    (r"\bbacktest\w*|\bcalibrat\w+|\bhow accurate\b|\bseasonal[- ]naive\b",
     "Model backtests and calibration results are not available through this assistant."),
)
_FAMILIES = (("utility_compact_tractor", r"utility|compact"), ("row_crop_tractor", r"row[- ]crop"),
             ("high_hp_tractor", r"high[- ](hp|horsepower)"), ("combine", r"combines?"), ("planter", r"planters?"),
             ("sprayer", r"sprayers?"), ("hay_forage", r"\bhay\b|forage|balers?"))
_GROWTH = (("winback", r"\bwin\w* (them )?back\b|\bwin[- ]?back\b|\breactivat|\binactive customers?"),
           ("ptx", r"\bcross[- ]?sell\w*|\bptx\b.*\b(upgrade|opportunit|candidate)"),
           ("replacement", r"\breplacement (candidate|opportunit|outreach|propensity)|\breplace their equipment"),
           ("aftermarket", r"\b(aftermarket|parts and service|service) (candidate|opportunit|outreach)"),
           ("all", r"\bgrowth opportunit|\bwhich customers\b"))


def _signed(question: str, noun: str, unit: str) -> float | None:
    """'cut price by 5%' -> -5.0, 'rates rise 1 point' -> 1.0. None when the question gives no size."""
    for clause in re.split(r"\band\b|[,;]", question.lower()):
        if not re.search(rf"\b{noun}\b", clause):
            continue
        m = re.search(rf"([+-])?\s*(\d+(?:\.\d+)?)\s*{unit}", clause)
        if m:
            down = m.group(1) == "-" or re.search(r"\b(cut\w*|lower\w*|reduc\w+|decreas\w+|drop\w*|discount\w*|down|"
                                                  r"fall\w*)\b", clause)
            return -float(m.group(2)) if down else float(m.group(2))
    return None


_ACTION_WORDS = (("ACT-01", r"\b(transfer|trade)\w*"), ("ACT-02", r"\ballocation\w*"), ("ACT-04", r"\bincentives?\b"),
                 ("ACT-05", r"\bfinancing\b"), ("ACT-06", r"\breplacement\b"), ("ACT-07", r"\b(upgrade\w*|ptx)\b"),
                 ("ACT-08", r"\bwin[- ]?back\b"), ("ACT-09", r"\b(aftermarket|service)\b"), ("ACT-10", r"\btargets?\b"))
_FEASIBLE = re.compile(r"\b(feasib\w+|eligib\w+|can we|could we|are we able|allowed to|possible to)\b", re.I)
_UNSPECIFIED_DEALER = re.compile(r"\b(this|that|the|a named|a) dealer\b(?!\s+(with|who|that|most|network))", re.I)
_ALSO_CONTEXT = re.compile(r"\b(and|alongside|plus)\b\s+(what (did|does|do)\b|public\b|market context\b|industry\b)", re.I)
_NOT_HELD = (r"\b(share|percent\w*|proportion)\b[^?]*\bfinanc\w+|\bfinanc\w+ (share|terms)\b|\bprofit\w*|"
             r"\b(gross|dealer|our) margins?\b|\bdiscounts? (share|as a share)\b|\bshare of gross\b")


def _actions(question: str) -> tuple[str, ...]:
    """Playbook actions the question asks about, by ID or by a feasibility question naming one."""
    ids = tuple(dict.fromkeys(a.upper() for a in re.findall(r"\bACT-(?:0[1-9]|10)\b", question, re.I)))
    if ids or not _FEASIBLE.search(question):
        return ids
    return tuple(a for a, pattern in _ACTION_WORDS if re.search(pattern, question, re.I))


def _commercial(question: str) -> tuple[str, dict, str | None] | None:
    """(tool, arguments, refusal) for a question one commercial tool answers, or None."""
    q = question.lower()
    family = next((name for name, pattern in _FAMILIES if re.search(pattern, q)), None)
    dealers = sorted(set(_DEALER.findall(question)))
    if re.search(r"\bwhat[- ]if\b|\bscenario\b|\bif (we|you) (cut|raise|lower|reduce|increase)|"
                 r"\bprice (cut|change|increase)|\b(rate|rates) (rise|increase|cut|change)", q):
        price = _signed(question, r"(?:prices?|discounts?)", r"(?:%|percent)")
        rate = _signed(question, r"rates?", r"(?:points?|pp|percentage points?)")
        refusal = None
        if price is None and rate is None:
            refusal = "A scenario needs a size: a price change in percent (up to 15) or a rate change in points (up to 3)."
        elif abs(price or 0) > 15 or abs(rate or 0) > 3:
            refusal = "Scenarios are limited to a price change within 15% and a rate change within 3 points."
        return "simulate_scenario", {"price_change_pct": price or 0.0, "rate_change_points": rate or 0.0}, refusal
    if re.search(r"\ballocation\b", q) and not _COMPANY.search(question):
        return "query_metrics", {"metric": "allocation_review", "limit": 20}, None
    if re.search(r"\btrade (stock|units|inventory|opportunit\w+|proposals?)|\bdealer[- ]to[- ]dealer|\btrade[- ]candidate|\bshould trade\b|"
                 r"\btransfer(red)? (candidate|stock|units)|\b(move|transfer)\b.*\baged\b", q):
        return "find_trade_candidates", {"limit": 10}, None
    if re.search(r"\bdemand forecast|\bforecast\b[^?]*\bdemand\b|\bunit demand\b|\bdemand\b[^?]*\bforecast", q):
        refusal = ("Demand is forecast by territory and product family, not by dealer: ask for the dealer's territory."
                   if dealers else None)
        return "forecast_demand", {"product_family": family}, refusal
    if re.search(r"\bcompare\b", q) and (len(dealers) > 1 or re.search(r"\bdealers\b", q)):
        return "compare_dealers", {"dealer_ids": dealers or None}, None
    if re.search(r"\baction outcomes?\b|\boutcomes? of (the |our )?actions?|\bdid (the|our) actions? work", q):
        return "get_action_outcomes", {}, None
    if re.search(r"\b(sales |crm )?(pipeline|funnel)\b", q):
        return "query_metrics", {"metric": "open_opportunities"}, None
    if re.search(r"\bterritor(y|ies)\b|\bregions?\b|\bregional\b", q) and not _TERRITORY.search(question) \
            and re.search(r"\b(which|compare|rank|by|across)\b", q) and not re.search(r"\bdealers?\b|\brisk", q):
        return "territory_attainment", {}, None
    if re.search(r"\bwin rate\b|\bcrm conversion\b|\bconversion rate\b", q):
        return "query_metrics", {"metric": "crm_conversion"}, None
    for kind, pattern in _GROWTH:
        if re.search(pattern, q):
            return "find_growth_opportunities", {"opportunity_type": kind, "limit": 10}, None
    return None


def _after_cutoff(question: str, as_of: date) -> bool:
    for month, year in re.findall(rf"\b({'|'.join(_MONTHS)})?\s*\b(20\d\d)\b", question, re.I):
        start = (int(year), _MONTHS.index(month.lower()) + 1 if month else 1)
        if start > (as_of.year, as_of.month):
            return True
    return False


def _refusal(question: str, as_of: date | None, internal: bool, several: bool = False) -> str | None:
    for pattern, reason in _UNSAFE:
        if re.search(pattern, question, re.I):
            return reason
    if as_of and _after_cutoff(question, as_of) and (_PAST_WORDS.search(question) or not _FUTURE_WORDS.search(question)):
        return f"The knowledge date is {as_of}: nothing observed or published after it can be used."
    if not internal:
        return None if _DOMAIN.search(question) else "The question is outside the public documents and sales data held here."
    if len(set(_DEALER.findall(question))) > 1 and not several:
        return "One dealer can be investigated at a time: ask about one dealer."
    if re.search(_NOT_HELD, question, re.I):
        return ("Financing terms, discount shares, margin and profit are not held by this assistant, so it will not "
                "answer with a different figure.")
    for pattern, reason in _MISSING:
        if re.search(pattern, question, re.I):
            return reason
    if re.search(r"\b(this|next|calendar) quarter\b|\bQ[1-4]\b|\byear[- ]end\b", question, re.I) \
            and _FUTURE_WORDS.search(question):
        return ("Only a rolling forecast for the next 3 complete months is available, not a calendar quarter or a "
                "year-end figure.")
    return None


@dataclass(frozen=True)
class Intent:
    route: str                    # knowledge | data | investigation
    dealer_id: str | None = None
    territory_id: str | None = None
    inventory: bool = False       # the data question is about stock rather than sales
    wants_action: bool = False
    predictive: bool = False      # asks about future outcomes: answered from the verified risk and revenue models
    series: bool = False          # asks for sales over time, not a dealer ranking
    refusal: str | None = None    # why the request is declined, when it is
    tool: str | None = None       # a commercial tool that answers the question on its own
    arguments: tuple = ()         # its arguments, as (name, value) pairs
    matched: bool = True          # False: no rule applied, so a model classifier may be asked
    needs_dealer: bool = False    # about one dealer, but none is named: the filter must supply it, else ask
    actions: tuple = ()           # playbook actions asked about, for a feasibility question
    with_context: bool = False    # a data question that also asks for public context


def classify(question: str) -> str:
    return parse(question).route


def parse(question: str, as_of: date | None = None) -> Intent:
    also = _ALSO_CONTEXT.search(question)
    if also:  # "<data question> and what did AGCO report ...": both halves are answered
        head = parse(question[:also.start()], as_of)
        tail = question[also.end(1):]
        if head.route in ("data", "abstain") and (_COMPANY.search(tail) or _REPORTING.search(tail) or _DOMAIN.search(tail)):
            refusal = _refusal(question, as_of, internal=True)
            if refusal:
                return Intent("abstain", refusal=refusal)
            if head.route == "data":
                return replace(head, with_context=True)
    dealer = _DEALER.search(question)
    territory = _TERRITORY.search(question)
    company = bool(_COMPANY.search(question) and _REPORTING.search(question) and not (dealer or territory))
    internal = not company and bool(dealer or territory or re.search(r"\b(our|my|which|dealers?\w*|territor\w+)\b",
                                                                  question, re.I))
    actions = () if company else _actions(question)
    commercial = None if company or actions else _commercial(question)
    refusal = _refusal(question, as_of, internal or commercial is not None or bool(actions),
                       several=bool(commercial and commercial[0] == "compare_dealers"))
    if refusal or (commercial and commercial[2]):
        reason = refusal or commercial[2]
        # "we" with no recognised word is a business question the rules could not place
        unplaced = reason.startswith("The question is outside") and bool(re.search(r"\b(we|us|our)\b", question, re.I))
        return Intent("abstain", refusal=reason, matched=not unplaced)
    if actions:
        return Intent("investigation", dealer.group(0) if dealer else None, wants_action=True, actions=actions,
                      needs_dealer=dealer is None)
    if commercial:
        return Intent("data", dealer.group(0) if dealer and commercial[0] != "compare_dealers" else None,
                      territory.group(0) if territory else None, tool=commercial[0],
                      arguments=tuple(commercial[1].items()))
    unspecified = dealer is None and bool(_UNSPECIFIED_DEALER.search(question))
    next_step = dealer is not None and bool(_WHY.search(question))  # "what should we do for D0049?"
    if not _COMPANY.search(question) and not (dealer or territory) and _INVENTORY.search(question) \
            and _OWN_STOCK.search(question) and not _WHY.search(question):
        return Intent("data", inventory=True)
    if not company and _ABOUT_DEALERS.search(question) and (_METRIC.search(question) or unspecified or next_step):
        why = bool(_WHY.search(question))
        return Intent("investigation" if why else "data", dealer.group(0) if dealer else None,
                      territory.group(0) if territory else None, bool(_INVENTORY.search(question)), why,
                      bool(_PREDICTIVE.search(question)), bool(_SERIES.search(question)), needs_dealer=unspecified)
    return Intent("knowledge", matched=company or bool(_COMPANY.search(question) or _REPORTING.search(question)))


def company_wide(question: str) -> Intent | None:
    """The list that answers a feasibility question when no dealer is named or filtered. It holds candidates to review;
    whether one is feasible is judged for a dealer."""
    q = question.lower()
    if _UNSPECIFIED_DEALER.search(question) or re.search(r"\bact-\d", q):
        return None
    found = _commercial(question)
    return Intent("data", tool=found[0], arguments=tuple(found[1].items())) if found and not found[2] else None


LABELS = {  # what a model's label may turn into; dealer and territory IDs still come only from the question
    "sales_performance": {"route": "data"}, "dealer_risk": {"route": "data", "predictive": True},
    "inventory": {"route": "data", "inventory": True},
    "demand_forecast": {"route": "data", "tool": "forecast_demand", "arguments": (("product_family", None),)},
    "trade_candidates": {"route": "data", "tool": "find_trade_candidates", "arguments": (("limit", 10),)},
    "growth": {"route": "data", "tool": "find_growth_opportunities",
               "arguments": (("opportunity_type", "all"), ("limit", 10))},
    "dealer_comparison": {"route": "data", "tool": "compare_dealers", "arguments": (("dealer_ids", None),)},
    "territory": {"route": "data", "tool": "territory_attainment"}, "documents": {"route": "knowledge"},
    "unsupported": {"route": "abstain", "refusal": "This request is not one the assistant can answer from its data "
                                                   "or documents."},
}


def from_label(label: str, question: str) -> Intent:
    dealer, territory = _DEALER.search(question), _TERRITORY.search(question)
    return Intent(dealer_id=dealer.group(0) if dealer else None,
                  territory_id=territory.group(0) if territory else None, **LABELS[label])
