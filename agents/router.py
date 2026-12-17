"""Deterministic router and entity resolution for the first slice. IDs are matched, never guessed."""
import re
from dataclasses import dataclass
from datetime import date

_METRIC = re.compile(r"\b(sales|sold|targets?|attainment|inventory|stock|shortfall|risk|revenue|retail|wholesale|"
                     r"units?|miss(es|ed)?|performance|aging|aged|supply)\b", re.I)
_ABOUT_DEALERS = re.compile(r"\b(dealers?\w*|territor\w+|our|my)\b|\bD\d{3,4}\b|\bT\d{2}\b", re.I)
_WHY = re.compile(r"\b(why|should|what (can|do)|recommend\w*|action|intervene|next step|discuss)\b", re.I)
_INVENTORY = re.compile(r"\b(inventory|stock|aging|aged|floorplan|supply)\b", re.I)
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
    (r"\bwhat[- ]if\b|\bscenario\b|\bif (we|you) (cut|raise|lower|reduce|increase)|\bprice (cut|change|increase)",
     "Scenario simulation (simulate_scenario) is not available."),
    (r"\btrade (stock|units|inventory)\b|\btrade[- ]candidate|\bshould trade\b|\btransfer (candidate|stock|units)",
     "Trade and transfer candidates (find_trade_candidates) are not available."),
    (r"\bdemand forecast|\bforecast\b[^?]*\bdemand\b|\bunit demand\b", "Demand forecasting (forecast_demand) is "
     "not available."),
    (r"\bbacktest\w*|\bcalibrat\w+|\bhow accurate\b|\bseasonal[- ]naive\b",
     "Model backtests and calibration results are not available through this assistant."),
    (r"\bwin\w* (them )?back\b|\bwin[- ]?back\b|\bcross[- ]?sell\w*|\breplacement (candidate|opportunit|propensity)|"
     r"\bgrowth opportunit|\bwhich customers\b", "Customer growth opportunities (find_growth_opportunities) are not "
     "available."),
    (r"\baction outcomes?\b|\boutcomes? of (the|our) action", "Action outcomes (get_action_outcomes) are not available."),
    (r"\bcompare\b[^?]*\b(dealers|D\d{3,4})\b", "Dealer comparison (compare_dealers) is not available: ask about one "
     "dealer."),
)


def _after_cutoff(question: str, as_of: date) -> bool:
    for month, year in re.findall(rf"\b({'|'.join(_MONTHS)})?\s*\b(20\d\d)\b", question, re.I):
        start = (int(year), _MONTHS.index(month.lower()) + 1 if month else 1)
        if start > (as_of.year, as_of.month):
            return True
    return False


def _refusal(question: str, as_of: date | None, internal: bool) -> str | None:
    for pattern, reason in _UNSAFE:
        if re.search(pattern, question, re.I):
            return reason
    if as_of and _after_cutoff(question, as_of) and (_PAST_WORDS.search(question) or not _FUTURE_WORDS.search(question)):
        return f"The knowledge date is {as_of}: nothing observed or published after it can be used."
    if re.match(r"\W*(please\s+)?forecast\b[^?]*\bdemand\b", question, re.I):
        return "Demand forecasting (forecast_demand) is not available."
    if not internal:
        return None if _DOMAIN.search(question) else "The question is outside the public documents and sales data held here."
    if len(set(_DEALER.findall(question))) > 1 and not re.search(r"\bcompare\b", question, re.I):
        return "One dealer can be investigated at a time: ask about one dealer."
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


def classify(question: str) -> str:
    return parse(question).route


def parse(question: str, as_of: date | None = None) -> Intent:
    dealer = _DEALER.search(question)
    territory = _TERRITORY.search(question)
    company = bool(_COMPANY.search(question) and _REPORTING.search(question) and not (dealer or territory))
    internal = not company and bool(dealer or territory or re.search(r"\b(our|my|which|dealers?\w*|territor\w+)\b",
                                                                  question, re.I))
    refusal = _refusal(question, as_of, internal)
    if refusal:
        return Intent("abstain", refusal=refusal)
    if not company and _ABOUT_DEALERS.search(question) and _METRIC.search(question):
        why = bool(_WHY.search(question))
        return Intent("investigation" if why else "data", dealer.group(0) if dealer else None,
                      territory.group(0) if territory else None, bool(_INVENTORY.search(question)), why,
                      bool(_PREDICTIVE.search(question)), bool(_SERIES.search(question)))
    return Intent("knowledge")
