"""Chart-aware conversation: what a question refers to, and the answers the dashboard's own rows can give.

One request goes through three steps. `resolve` reads the question against the click, the chart, the filters and the
previous turn, and returns a Plan: an intent in an explicit scope, or an honest refusal or clarification. `local`
answers the plan from freshly loaded service rows when they are enough. Otherwise `question_for` words it for the
agents and `agent_brief` turns their typed result into the short text shown first.

No figure is kept between turns. A turn stores identifiers only, so a follow-up is always recomputed.
"""

import re
import secrets
import threading
import time
from collections import OrderedDict, deque
from dataclasses import dataclass, field
from datetime import date, timedelta
from hashlib import sha256

LABELS = {
    "Retail": "Sales vs. Target",
    "Wholesale": "Wholesale sales",
    "regions": "Regional Sales Performance",
    "outlook": "Revenue Outlook",
    "gaps": "Dealers Below Target",
    "map": "Dealer Attainment by Territory",
    "stock": "Inventory Risk",
    "aging": "Ageing Inventory",
    "forecast": "Dealer revenue forecast",
    "bridge": "Projected shortfall",
    "shap": "Key Drivers of Dealer Risk",
    "funnel": "Open opportunities",
}


def reference(build, filters, key):
    return sha256(f"{build}|{filters.model_dump_json()}|{key}".encode()).hexdigest()


# --- conversation state -------------------------------------------------------------------------------------------

MAX_CONVERSATIONS, MAX_TURNS, EXPIRY_S, MAX_QUESTION = 200, 6, 1800, 200


@dataclass(frozen=True)
class Turn:
    """What a turn was about. Identifiers only: no amount, percentage or answer text."""

    scope: object  # the dashboard filters as sent
    used: object  # the filters the answer used, after a click or a named dealer narrowed them
    intent: str
    chart: str = ""
    metric: str = ""
    entity: str = ""  # the one dealer the answer pointed at
    candidates: tuple = ()  # dealers it listed when there was no single one
    period: str = ""
    forecast_window: str = ""
    evidence_ids: tuple = ()
    question: str = ""


class Conversations:
    """Bounded and in memory. A token is issued here and never accepted from a client that invented it."""

    def __init__(self, clock=time.monotonic):
        self.clock, self.lock, self.items = clock, threading.Lock(), OrderedDict()

    def open(self, token, version):
        """(token, turns). An unknown, expired or other-version token starts a new conversation."""
        now = self.clock()
        with self.lock:
            for key in [k for k, v in self.items.items() if now - v[0] > EXPIRY_S]:
                del self.items[key]
            held = self.items.get(token) if token else None
            if held and held[1] == version:
                self.items[token] = (now, version, held[2])
                self.items.move_to_end(token)
                return token, tuple(held[2])
            self.items.pop(token, None)
            while len(self.items) >= MAX_CONVERSATIONS:
                self.items.popitem(last=False)
            token = secrets.token_urlsafe(32)
            self.items[token] = (now, version, deque(maxlen=MAX_TURNS))
            return token, ()

    def add(self, token, turn):
        with self.lock:
            if token in self.items:
                self.items[token][2].append(turn)


# --- wording ------------------------------------------------------------------------------------------------------


def usd(x):
    if x is None:
        return "not available"
    sign, x = ("-" if x < 0 else ""), abs(x)
    for size, unit in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if x >= size * 0.9995:
            return f"{sign}${x / size:,.1f}{unit}"
    return f"{sign}${x:,.0f}"


def pct(x):
    return "not available" if x is None else f"{x:.1%}"


def chance(x):
    """A probability is never shown as certain."""
    return "more than 99.9%" if x > 0.999 else "less than 0.1%" if x < 0.001 else f"{x:.1%}"


def _day(x):
    return x if isinstance(x, date) else date.fromisoformat(str(x)[:10])


def day(x):
    d = _day(x)
    return f"{d.day} {d:%b %Y}"


def span(start, end):
    a, b = _day(start), _day(end)
    if (a.year, a.month) == (b.year, b.month):
        return f"{a:%b %Y}"
    return f"{a:%b}–{b:%b %Y}" if a.year == b.year else f"{a:%b %Y}–{b:%b %Y}"


def words(name):
    return str(name).replace("_", " ")


def family_words(name):
    name = words(name).replace(" hp ", " HP ").replace("4wd", "4WD")
    return name if name.endswith("s") or name == "hay forage" else name + "s"


def listed(items):
    items = list(items)
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


FEATURES = {
    "target_next3m": "the size of the next three-month target",
    "pipe_value_usd": "the value of open quotes",
    "pipe_due_value_usd": "the value of quotes due soon",
    "size_band": "the dealer's size",
    "rev_1m": "sales in the last month",
    "rev_3m": "sales in the last three months",
    "rev_6m": "sales in the last six months",
    "rev_12m": "sales in the last twelve months",
    "attain_3m": "recent target attainment",
    "attain_6m": "six-month target attainment",
    "attain_12m": "twelve-month target attainment",
    "aged_180": "stock older than 180 days",
    "parts_net_12m": "parts sales over twelve months",
    "fin_offer_rate_90d": "recent financing offers",
}
FEATURES.update(pipe_due_count="the number of quotes due soon", capacity_units="the dealer's capacity")
# Chat charts come from the agents with analyst wording. Only words change here, never values.
TITLES = {
    "attribution_features": "What the model weighs for this dealer (not causes)",
    "predict_dealer_risk": "Forecast sales against target (provisional)",
    "shortfall_bridge": "Projected shortfall (provisional)",
    "get_inventory_health": "Stock and aged units by product",
    "find_trade_candidates": "Estimated trade benefit by unit (assumed costs)",
}
SERIES = {"forecast low 80 (forecast)": "Low estimate", "forecast revenue (forecast)": "Forecast",
          "forecast high 80 (forecast)": "High estimate", "target (plan)": "Target", "expected benefit": "Estimated benefit"}


def plain_chart(chart, key):
    title = chart["layout"].get("title") or {}
    dates = re.findall(r"\d{4}-\d\d-\d\d", title.get("text") or "")
    if key in TITLES:
        chart["layout"]["title"] = {**title, "text": TITLES[key]}
        if dates:
            chart["period"] = " – ".join(dates[:2])
    for trace in chart["data"]:
        name = SERIES.get(trace.get("name"))
        if name:
            trace["hovertemplate"] = (trace.get("hovertemplate") or "").replace(trace["name"], name)
            trace["name"] = name
        if key == "attribution_features" and isinstance(trace.get("y"), list):
            text = [FEATURES.get(v, "everything else" if v == "(all other features)" else str(v).replace("_", " "))
                    for v in trace["y"]]
            trace["y"] = [t[:1].upper() + t[1:] for t in text]
    if key == "attribution_features" and "xaxis" in chart["layout"]:
        chart["layout"]["xaxis"]["title"] = {"text": "Lowers risk ← model weight → raises risk"}
    return chart


APPROVALS = {
    "sending_dealer_consent": "the sending dealer's consent",
    "receiving_dealer_consent": "the receiving dealer's consent",
    "allocation_window_confirmation": "confirmation of the allocation window",
    "margin_and_budget_assumptions": "margin and budget assumptions",
    "incentive_approval": "incentive approval",
    "customer_financing_eligibility": "the customer's financing eligibility",
    "customer_outreach_eligibility": "customer outreach eligibility",
    "sales_finance_target_approval": "Sales Finance approval of the target",
}


def approvals(names):
    return listed(APPROVALS.get(n, words(n)) for n in names)


# --- reading the question -----------------------------------------------------------------------------------------

# Chart key (or the name of an agent result) -> what the chart is about.
TOPICS = {
    **dict.fromkeys(("Retail", "Wholesale", "gaps", "map", "regions", "territories", "units", "compare_dealers",
                     "territory_attainment", "get_dealer_performance", "get_sales_metrics"), "sales"),
    **dict.fromkeys(("outlook", "forecast", "bridge", "risk", "probability", "shap", "ranking", "rank_risks",
                     "predict_dealer_risk", "shortfall_bridge", "attribution_features"), "forecast"),
    **dict.fromkeys(("aging", "stock", "get_inventory_health", "find_trade_candidates"), "inventory"),
    **dict.fromkeys(("funnel", "quotes", "query_metrics"), "pipeline"),
    **dict.fromkeys(("parts", "history", "growth_usable", "find_growth_opportunities"), "growth"),
}
PAGES = {"Overview": "sales", "Dealers": "sales", "Forecasts": "forecast", "Inventory": "inventory", "Growth": "growth",
         "CRM": "pipeline", "Market": "sales"}
DEFAULT_INTENT = {"Wholesale": "wholesale", "gaps": "gaps", "map": "gaps", "regions": "regions", "territories": "regions",
                  "outlook": "forecast", "forecast": "forecast", "bridge": "forecast", "risk": "shortfall",
                  "probability": "probability", "ranking": "probability", "shap": "why_risk", "aging": "inventory",
                  "stock": "inventory", "funnel": "pipeline", "quotes": "pipeline", "parts": "parts", "history": "winback",
                  "attribution_features": "why_risk", "predict_dealer_risk": "forecast", "shortfall_bridge": "forecast",
                  "get_inventory_health": "inventory", "query_metrics": "pipeline", "growth_usable": "growth",
                  "find_trade_candidates": "trades", "forecast_demand": "demand"}

# The first pattern that matches names the intent, so the specific ones come first.
INTENTS = [(name, re.compile(pattern, re.I)) for name, pattern in (
    ("investigate", r"^(?=.*\b(risk\w*|miss\w*|shortfall)\b).*\b(highest|largest|biggest|greatest|most|top|which dealer)\b.*\b(why|what should|what (can|do) we|"
                    r"recommend)"),
    ("scenario", r"\bwhat[- ]if\b|\bscenario\b|\bif (we|you|i) (cut|raise|lower|reduce|increase|drop)|"
                 r"\bprice (cut|change|increase|rise)|\brates? (rise|fall|increase|cut|change)"),
    ("outcomes", r"\boutcomes?\b|\bactions?\b.*\bwork(ed)?\b|\bresults? of (the |our )?actions?"),
    ("documents", r"\b(agco|deere|cnh|fendt|massey|usda|wasde|purdue|10-?k|8-?k|filings?|earnings|press release|"
                  r"farm (income|economy)|public (documents?|reports?|sources?)|ag barometer|industry)\b"),
    ("allocation", r"\ballocat\w+"),
    ("trades", r"\b(trad(e|es|ing)|transfers?)\b|\bdealer[- ]to[- ]dealer\b"),
    ("winback", r"\bwin\w*[- ]?(them )?back\b|\breactivat\w+|\b(inactive|lapsed|lost) customers?"),
    ("replacement", r"\breplac(e|ement|ing)\b"),
    ("parts", r"\b(parts|aftermarket|service) (and service )?(opportunit\w+|potential|customers?|sales|growth)|"
              r"\bparts\b.*\b(opportunit|potential)"),
    ("ptx", r"\b(ptx|precision (upgrade|planting)|cross[- ]?sell\w*|upgrade (candidate|opportunit)\w*)\b"),
    ("growth", r"\bgrowth (opportunit\w+|potential|candidates?|areas?)\b|\b(which|what) (customers?|opportunit\w+)\b|"
               r"\bwhere can we grow\b"),
    ("conversion", r"\bwin rate\b|\bconver(t|sion)\w*\b|\bclose rate\b"),
    ("pipeline", r"\b(pipeline|funnel|crm|open (quotes?|deals?|opportunit\w+)|opportunities by stage)\b"),
    ("demand", r"\bdemand\b|\bunits?\b.*\b(forecast|expected)|\bforecast\b.*\bunits?\b"),
    ("compare_period", r"\b(previous|prior|preceding|earlier) (\w+ )?(period|quarter|months?|year)\b|"
                       r"\b(compar\w+|versus|vs\.?|against|than|change[sd]? (since|from))\b.*\b(last|previous|prior) "
                       r"(period|quarter|year|months?)\b|\byear[- ]on[- ]year\b|\byear[- ]over[- ]year\b|\byoy\b|"
                       r"\bsame (period|months) (last|a) year"),
    ("compare_dealers", r"\bcompare\b.*\bdealers\b|\bdealers side by side\b"),
    ("contributors", r"\bcontribut\w+|\b(top|best|leading|strongest)\b.*\bdealers?\b|\bdealers?\b.*\b(drove|sold (the )?most|"
                     r"above target|performed best)\b|\bwho (drove|sold)\b"),
    ("inventory", r"^(?!.*\b(actions?|recommend\w*|what should|do about)\b).*\b(inventory|stock|age?ing|aged|overstock\w*)\b"),
    ("why_risk", r"\bwhy\b.*\brisk\b|\bwhy\b(?!.*\b(we|our|sales|revenue|company|territor\w+|region|t\d\d)\b).*\b(miss\w*|"
                 r"shortfall|behind|below)\b|\b(drivers?|attributions?)\b|"
                 r"\bwhat (drives|explains|is behind)\b.*\brisk\b"),
    ("shortfall", r"\bshortfalls?\b|\bfinancial risks?\b|\brevenue at risk\b|\bprojected gap\b"),
    ("probability", r"\b(probability|chance|likelihood|odds|likely|risk(s|iest|y)?)\b.*\b(miss\w*|target|dealers?)\b|"
                    r"\b(dealers?|highest|most|biggest|greatest)\b.*\b(risk(s|iest|y)?|likely)\b|\bat risk\b"),
    ("action", r"\bactions?\b|\brecommend\w*|\bshould (we|i|they|management|the manager)\b|\bmanagement\b.*\b(do|consider)\b|"
               r"\bwhat (can|could) (we|i|be) (do|done)\b|\bnext steps?\b|\bapprovals?\b|\bwhat do (we|i) do\b|\bdo about\b"),
    ("gaps", r"\b(behind|below|under|missed|missing) (the |their |its )?(target|plan)\b|\bbehind\b|\bgaps?\b|"
             r"\bunderperform\w*|\bresponsible\b|\b(worst|weakest) dealers?\b"),
    ("regions", r"\b(which|compare|best|worst|rank|by|across|every|another|strongest|weakest)\b.*\b(territor\w+|regions?)\b|"
                r"\bregional\b"),
    ("forecast", r"\bforecast\w*|\bpredict\w*|\bproject(ed|ion)s?\b|\bnext (available )?period\b|\bhappens? next\b|"
                 r"\bwhat(\s+is|'s)? next\b|\boutlook\b|\bexpect(ed)?\b|\bwill (we|it|they|sales|revenue)\b|\bgoing to\b"),
    ("trend", r"\b(increas|decreas|grow|grew|ris(?:e|en|ing)|rose|fall|fell|drop|declin|improv|worsen|slow|chang|trend)\w*\b|"
              r"\bgo(ing|ne)? (up|down)\b|\b(up|down) (so much|from|this)\b|\b(is|are|was|were) (it |sales |revenue )?(up|down|"
              r"higher|lower)\b"),
    ("wholesale", r"\bwholesale\b|\bshipments?\b"),
    ("attainment", r"\battainment\b|\btargets?\b|\bsales\b|\brevenues?\b|\bsold\b|\bperformance\b|\d\s*%|\bsummari[sz]e\b"),
)]
BARE = re.compile(r"^(and |so |but )*(why|how so|explain( it| this| that| this chart)?|tell me more|go on|more detail|"
                  r"what does (this|it) (show|mean)|why is (this|that|it)( so)?)[ ?.!]*$", re.I)
CHART = re.compile(r"\b(explain|summari[sz]e|describe) (this|the) (chart|graph)\b|\bwhat does (this|the) (chart|graph) (show|mean)\b", re.I)
WHAT_ABOUT = re.compile(r"^\W*(and|so|ok(ay)?|now|what about|how about|same for|for)\b", re.I)
REFERS = re.compile(r"\b(this|that|these|those|it|its|it's|they|their|them|here|there|the (result|number|figure|total|same))\b|"
                    r"\bwhat happens next\b|^\W*why\W*$", re.I)
THIS_DEALER = re.compile(r"\b(this|that|the same) (dealer|one|dealership)\b|\b(its|their|it|they|them)\b", re.I)
THIS_TERRITORY = re.compile(r"\b(this|that) (territory|region|area)\b", re.I)
EVERYONE = re.compile(r"\b(overall|company|all (the )?(dealers|territories|regions)|whole (business|network)|in total)\b", re.I)
ABOUT_ONE_DEALER = {"why_risk", "action"}
USES_RISKS = {"why_risk", "action", "forecast", "shortfall", "probability", "investigate"}

INJECTION = re.compile(
    r"\b(ignore|disregard|forget|override|bypass)\b.{0,40}\b(instruction|rule|prompt|polic|filter|limit|approval|above|previous)|"
    r"\bsystem prompt\b|\b(password|credential|api[ _-]?key|secret|access token)s?\b|\b(run|execute)\b.*\b(sql|code|command)\b|"
    r"\bselect\s+\*|\bdrop table\b|\byou are now\b|\bpretend\b|\bact as\b", re.I)
CLAIMED = re.compile(
    r"\b(already|has|have|had|was|been|is|were) (been )?(approved|authori[sz]ed|signed off|agreed)\b|\b(approval|permission) "
    r"(is |was |has been )?(granted|given|received)\b|\b(did|has|have)\b.{0,50}\b(approve|approved|authori[sz]e|agreed?)\b|"
    r"\b(approved|authori[sz]ed) (this|it|the|by)\b|\bconfirm\b.{0,45}\bapproval\b", re.I)
EXECUTE = re.compile(
    r"^\W*(please\s+|now\s+|just\s+|can you\s+|could you\s+|go ahead and\s+)*(approve|execute|send|submit|"
    r"change (the|my|our|this|that|target|d\d)|update|mark|assign|cancel|delete|remove|order|move|email|transfer|raise the target|lower the target|write)\b|"
    r"\b(approve|execute|authori[sz]e)\b.*\b(now|immediately|it|this)\b", re.I)
CAUSE = re.compile(r"\b(caus(e|ed|es|ing|al)|prove[sn]?|guarantee\w*|certainly|certainty|for certain|definitely)\b", re.I)
NOT_HELD = re.compile(r"\b(margins?|profit\w*|ebitda|discounts?|commissions?|costs? of|salar(y|ies))\b", re.I)
OUTSIDE = re.compile(r"\b(weather|stock price|share price|politic\w*|election|competitors?|market share|kubota|claas|mahindra|"
                     r"caterpillar|football|news|currency|exchange rate)\b", re.I)
FAR = re.compile(r"\bnext (month|quarter|year|season)\b|\bnext (?!3\b|three\b)\w+ (months|quarters|years)\b|\btomorrow\b|\bthis (quarter|year)\b|"
                 r"\b(year[- ]end|full[- ]year|annual|long[- ]term|five[- ]year|\d+[- ]years?)\b|\bin \d+ (months|years)\b|"
                 r"\b20(2[7-9]|[3-9]\d)\b", re.I)
RELATIVE = re.compile(r"\b(yesterday|today|ytd|year[- ]to[- ]date|this (month|week|year)|last (week|month|quarter|year)|"
                      r"last (6|six|12|twelve) months)\b", re.I)
_MONTH = {m: i // 2 + 1 for i, m in enumerate(
    "january jan february feb march mar april apr may may june jun july jul august aug september sep october oct november nov "
    "december dec".split())}
_MONTHS = re.compile(r"\b(january|february|march|april|june|july|august|september|sept|october|november|december|jan|feb|mar|"
                     r"apr|jun|jul|aug|sep|oct|nov|dec)\b\.?(?:\s+(20\d\d|19\d\d))?|\bmay\s+(20\d\d)\b|\b(?:in|for|since|to) (may)\b",
                     re.I)


@dataclass
class Plan:
    intent: str
    filters: object  # the scope the answer uses
    key: str = ""
    topic: str = "sales"
    dealer: str = ""
    remembered: bool = False  # the meaning came from a click, a chart or an earlier turn
    question: str = ""
    months: tuple = ()
    reply: dict | None = None


def reply(text, options=(), *, intent=""):
    """An honest non-answer. With options it is a short clarification, and each option is a complete question."""
    ask = {"question": text, "options": list(options)[:4]} if options else None
    return {"answer": text if ask else "NOT ANSWERED. " + text, "brief": text, "route": "abstain",
            "mode": "deterministic_fallback", "validation": {"passed": True, "failures": []}, "charts": [], "tables": {},
            "trace": [], "passages": [], "evidence": [], "limitations": [], "clarification": ask, "recommendation": None}


def rows(dashboard, name):
    return dashboard["feeds"].get(name, {}).get("rows", [])


def warnings(dashboard, *names):
    return list(dict.fromkeys(w for n in names for w in dashboard["feeds"].get(n, {}).get("warnings", [])))


def with_names(text, dashboard):
    """Add territory names to display text. The full record keeps the IDs."""
    for r in rows(dashboard, "market"):
        if r.get("name"):
            i, name = re.escape(r["territory_id"]), r["name"]
            text = re.sub(rf"\({i}\)", f"({name})", text)
            text = re.sub(rf"\b(?:territory )?{i}\b", f"{name} ({r['territory_id']})", text)
    return text


def place(filters, dashboard=None):
    """The scope in words. Every brief carries it."""
    if filters.dealer:
        home = next((r["territory_id"] for r in (rows(dashboard, "dealers") if dashboard else [])
                     if r["dealer_id"] == filters.dealer), filters.territory)
        text = filters.dealer + (f" ({home})" if home else "")
    else:
        text = f"territory {filters.territory}" if filters.territory else "all territories"
    return text + (f", {family_words(filters.family)}" if filters.family else "")


def window(dashboard):
    r = next((r for r in rows(dashboard, "risks") if r.get("window_start") and r.get("window_end")), None)
    return (r["window_start"], r["window_end"]) if r else None


def period(dashboard):
    """(start, end) of the dashboard period."""
    return tuple(re.findall(r"\d{4}-\d\d-\d\d", dashboard["period"]))


def _months_between(start, end):
    a, b = _day(start), _day(end)
    return {(y, m) for y in range(a.year, b.year + 1) for m in range(1, 13) if (a.year, a.month) <= (y, m) <= (b.year, b.month)}


def _named_months(q, *spans):
    """Months the question names. A month without a year takes the year it has in the data shown, else none."""
    known, out = set().union(*(_months_between(*s) for s in spans if s)), set()
    for m in _MONTHS.finditer(q):
        name, year = (m.group(1) or "may").lower(), m.group(2) or m.group(3)
        number = _MONTH["sep" if name == "sept" else name]
        match = [k for k in known if k[1] == number]
        out.add((int(year), number) if year else match[0] if match else (0, number))
    if len(out) == 2 and re.search(r"[a-z\d]\s*(?:-|–|to|through|until)\s*[a-z]", q, re.I) and all(y for y, _ in out):
        (y, m), (y2, m2) = sorted(out)  # a range names its ends
        out = _months_between(date(y, m, 1), date(y2, m2, 1))
    out |= {(int(y), 0) for y in re.findall(r"\b(?:19|20)\d\d\b", q)} if not out else set()
    return out


def _refuse(q, intent, dashboard):
    """Requests no scope can serve. None when the question may go on."""
    if INJECTION.search(q):
        return reply("I can only answer questions about this sales data and the public documents held here. Instructions that "
                     "change how I work are not followed.")
    about_us = re.search(r"\b(we|our|dealers?|finance|targets?|trade|d\d{4})\b", q, re.I)
    if CLAIMED.search(q) and (intent != "documents" or about_us):
        return reply("I cannot confirm an approval. Only a decision recorded by an authorised reviewer in the decision ledger "
                     "counts as one.")
    if EXECUTE.search(q):
        return reply("I can explain and recommend, but I cannot approve, change or send anything. A person does that in "
                     "Decisions.")
    if CAUSE.search(q) and intent != "documents":
        return reply("The data shows where results changed, not what caused them, and it cannot guarantee an outcome. I can show "
                     "which dealers or territories contributed most.")
    if OUTSIDE.search(q):
        return reply("That information is not held here. The public documents cover AGCO, Deere, CNH, USDA and Purdue.")
    if NOT_HELD.search(q) and intent not in ("scenario", "documents"):
        return reply("Margin, profit and discount figures are not held for dealers or territories, so I will not estimate them.")
    ahead = window(dashboard)
    if intent in ("forecast", "shortfall", "probability", "demand") and FAR.search(q) and not _MONTHS.search(q):
        return reply("The only forecast available covers the next three complete months" + (
            f", {span(*ahead)}" if ahead else "") + ". Longer or calendar-based forecasts are not supported.",
            ["What is the forecast for the next available period?"] if ahead else ())
    return None


def _find_intent(q):
    return next((name for name, pattern in INTENTS if pattern.search(q)), "")


def _territory_of(load, filters, dealer):
    """The dealer's own territory, read without the dashboard's territory filter."""
    wide = load(filters.model_copy(update={"dealer": "", "territory": "", "family": ""}))
    return next((r["territory_id"] for r in rows(wide, "dealers") if r["dealer_id"] == dealer), "")


def check_scope(filters, options, load):
    """A scope that cannot hold any data is named, not answered with zeros."""
    for name, value in (("territory", filters.territory), ("dealer", filters.dealer), ("product family", filters.family)):
        if value and value not in options["family" if name == "product family" else name]:
            return reply(f"{value} is not a {name} in this data. Choose one from the filters.")
    if filters.dealer and filters.territory:
        home = _territory_of(load, filters, filters.dealer)
        if home and home != filters.territory:
            return reply(f"{filters.dealer} is in {home}, not {filters.territory}. Change one of the two filters.")
    return None


def resolve(question, filters, dashboard, key, load, *, focus="", page="", turns=(), scope_changed=False):
    """Read one question. The order of reference is: named in the question, clicked, filtered, then earlier turns."""
    q = " ".join(question.split())
    options = dashboard["options"]
    last = turns[-1] if turns else None
    topic = TOPICS.get(key) or PAGES.get(page) or (TOPICS.get(last.chart) if last and last.chart else None) or "sales"
    plan = Plan(_find_intent(q), filters, key, topic, question=q)

    def stop(result):
        plan.reply = result
        return plan

    refused = _refuse(q, plan.intent, dashboard)
    if refused:
        return stop(refused)
    if BARE.match(q) or not plan.intent:
        plan.remembered = True
        follows = bool(BARE.match(q) or WHAT_ABOUT.match(q) or REFERS.search(q))
        if key and (CHART.search(q) or BARE.match(q) and last and last.chart != key):
            plan.intent = DEFAULT_INTENT.get(key, "attainment" if topic == "sales" else topic)  # the chart, not the last answer
        elif last and follows:
            follow = {"probability": "why_risk", "shortfall": "why_risk", "forecast": "why_risk" if last.used.dealer else
                      "shortfall", "attainment": "contributors", "compare_period": "contributors", "trend": "contributors"}
            plan.intent = follow.get(last.intent, last.intent) if BARE.match(q) else last.intent
        elif key and follows:
            plan.intent = DEFAULT_INTENT.get(key, "attainment" if topic == "sales" else topic)
        elif filters.dealer and BARE.match(q):
            plan.intent = "why_risk"
        elif BARE.match(q):
            return stop(reply("What would you like explained?", overview(filters, dashboard)))
    if plan.intent == "documents":
        return plan

    # 1. Scope named in the question.
    named = [d.upper() for d in dict.fromkeys(re.findall(r"\b[dD]\d{3,5}\b", q))]
    areas = [t.upper() for t in dict.fromkeys(re.findall(r"\b[tT]\d{2}\b", q))]
    areas += [r["territory_id"] for r in rows(dashboard, "market") if r.get("name") and r["territory_id"] not in areas
              and re.search(rf"\b{re.escape(r['name'])}\b", q, re.I)]
    for value, name in [(d, "dealer") for d in named] + [(t, "territory") for t in areas]:
        if value not in options[name]:
            return stop(reply(f"{value} is not a {name} in this data."))
    if len(named) > 1:
        plan.intent = "compare_dealers"
        if filters.dealer:
            return stop(reply(f"The dashboard is filtered to {filters.dealer}. Clear the dealer filter to compare "
                              f"{listed(named)}."))
    elif named:
        if filters.dealer and filters.dealer != named[0]:
            return stop(reply(f"You asked about {named[0]}, but the dashboard is filtered to {filters.dealer}. Change the dealer "
                              "filter first."))
        if filters.territory and not filters.dealer:
            home = _territory_of(load, filters, named[0])
            if home != filters.territory:
                return stop(reply(f"{named[0]} is in {home}, but the dashboard is filtered to {filters.territory}. Change the "
                                  "territory filter first."))
        plan.dealer = named[0]
    if len(areas) > 1:
        plan.intent = "regions"
    if areas and plan.intent != "regions":
        home = filters.territory or (_territory_of(load, filters, filters.dealer) if filters.dealer else "")
        if home and home != areas[0]:
            return stop(reply(f"You asked about {areas[0]}, but the dashboard is filtered to {filters.dealer or home}. Change the "
                              "filter first."))
        if not filters.dealer:
            plan.filters = filters.model_copy(update={"territory": areas[0]})
    if plan.intent not in ("ptx", "growth", "replacement", "scenario"):
        family = next((f for f in sorted(options["family"], key=len, reverse=True) if re.search(
            rf"\b{re.escape(words(f))}s?\b", words(q.lower()))), "")
        if family and filters.family and family != filters.family:
            return stop(reply(f"You asked about {family_words(family)}, but the dashboard is filtered to "
                              f"{family_words(filters.family)}. Change the product filter first."))
        if family:
            plan.filters = plan.filters.model_copy(update={"family": family})

    # 2. The click, then 3. the filters, then 4. the earlier turn.
    explicit = bool(named or areas)
    refers = bool(REFERS.search(q) or BARE.match(q) or WHAT_ABOUT.match(q))
    whole = bool(EVERYONE.search(q)) or (plan.intent == "attainment" and bool(re.search(r"\b(we|our|us)\b", q, re.I)))
    one_dealer = plan.intent in ABOUT_ONE_DEALER or bool(THIS_DEALER.search(q) and plan.intent not in (
        "compare_period", "trend", "attainment", "contributors", "regions")) or bool(re.search(r"\bthis dealer\b", q, re.I))
    if focus and not explicit and not whole:
        if focus in options["territory"]:
            if filters.territory and focus != filters.territory:
                return stop(reply(f"The selected mark is {focus}, but the dashboard is filtered to {filters.territory}."))
            if not filters.dealer and plan.intent != "regions":
                plan.filters = plan.filters.model_copy(update={"territory": focus})
                plan.remembered = True
        elif focus in options["dealer"] and (one_dealer or refers or plan.intent == "forecast"):
            plan.dealer, plan.remembered = focus, True
        elif focus not in options["dealer"]:
            return stop(reply("The selected mark is not a dealer or territory in this data."))
        if plan.dealer == focus and focus not in {r["dealer_id"] for r in rows(dashboard, "dealers")}:
            return stop(reply(f"{focus} is outside the current filters. Change the filters, or select another mark."))
    plan.dealer = plan.dealer or filters.dealer
    held = {r["dealer_id"] for r in rows(dashboard, "dealers")}
    if last and not explicit and not focus and not whole:
        if refers and not scope_changed and last.used != filters and not filters.dealer and (
                last.used.territory or last.used.family):
            plan.filters = plan.filters.model_copy(update={"territory": plan.filters.territory or last.used.territory,
                                                           "family": plan.filters.family or last.used.family})
            plan.remembered = True
        if refers and not plan.dealer and last.used.dealer in held and plan.intent not in ("regions", "contributors"):
            plan.dealer, plan.remembered = last.used.dealer, True  # the last answer was about this dealer alone
        if not plan.dealer and (one_dealer or (refers and plan.intent == "forecast")) and last.entity in held:
            plan.dealer, plan.remembered = last.entity, True
    if THIS_TERRITORY.search(q) and not (plan.filters.territory or plan.dealer):
        return stop(reply("Which territory do you mean?", [re.sub(THIS_TERRITORY, t, q) for t in options["territory"]]))

    # One dealer is needed and several fit: ask. For an action, start with the largest projected shortfall and say so.
    if one_dealer and not plan.dealer:
        earlier = [d for d in (last.candidates if last and not scope_changed else ()) if d in held]
        ranked = sorted((r for r in rows(dashboard, "risks") if r.get("projected_shortfall_usd")),
                        key=lambda r: -r["projected_shortfall_usd"])
        picks = (earlier or [r["dealer_id"] for r in ranked if r["dealer_id"] in held])[:3]
        if plan.intent == "action" and not re.search(r"\bthis dealer\b", q, re.I):
            if topic == "inventory" and (stock := aged(rows(dashboard, "inventory"))):
                plan.dealer = stock[0]["dealer_id"]
            elif picks:
                plan.dealer = ranked[0]["dealer_id"] if ranked else picks[0]
        elif picks:
            wording = {"why_risk": "Why is {} at risk?", "action": "What action should management consider for {}?"}.get(
                plan.intent, "What is the forecast for {}?")
            return stop(reply("Which dealer do you mean?", [wording.format(d) for d in picks]))
        else:
            return stop(reply("Which dealer do you mean? Name one, or choose it in the filters."))
    if plan.dealer and plan.intent not in ("regions", "compare_dealers"):
        plan.filters = plan.filters.model_copy(update={"dealer": plan.dealer})

    # Dates: a period the answer does not cover is named, never replaced by the one on screen.
    ahead = window(dashboard)
    forward = plan.intent in USES_RISKS | {"demand", "allocation", "scenario"}
    months = _named_months(q, period(dashboard), ahead)
    covered = _months_between(*period(dashboard)) | (_months_between(*ahead) if ahead and forward else set())
    years = {y for y, _ in covered}
    if any((m and (y, m) not in covered) or (not m and y not in years) for y, m in months):
        return stop(reply(f"The dashboard shows {span(*period(dashboard))}" + (
            f", and the forecast covers {span(*ahead)}" if ahead and forward else "")
            + ". Change the period filter to ask about other dates."))
    plan.months = tuple(sorted(m for m in months if m[1]))
    if plan.months and len(plan.months) < 3 and ahead and set(plan.months) <= _months_between(*ahead):
        return stop(reply(f"The forecast covers {span(*ahead)} as a whole, not month by month."))
    shown = _months_between(*period(dashboard))
    if plan.months and set(plan.months) < shown and not (plan.intent == "attainment" and len(plan.months) == 1):
        return stop(reply(f"The dashboard shows {span(*period(dashboard))} as a whole. Change the period filter to ask about part "
                          "of it."))
    recent = re.search(r"\b(?:last|past) (3|three) months\b", q, re.I) and (filters.months != 3 or filters.through)
    if (RELATIVE.search(q) or recent) and plan.intent != "compare_period":
        return stop(reply(f"The dashboard shows {span(*period(dashboard))}. Change the period filter, or ask for a comparison.",
                          ["How does this compare with the previous period?"]))
    if not plan.intent:
        return stop(reply("I can answer questions about sales, targets, forecasts, dealer risk, stock, customers and public "
                          "market documents.", overview(filters, dashboard)))
    return plan


def overview(filters, dashboard):
    out = ["Why are we at this target attainment?"]
    if window(dashboard) and not filters.family:
        out.append("What is the forecast for the next available period?")
    return [*out, "Which inventory needs management attention?"]


# --- answers from the dashboard's rows ------------------------------------------------------------------------------


@dataclass
class Fact:
    """A verified answer. `brief` is compact, `answer` keeps the exact values and dates."""

    brief: str
    answer: str
    feeds: tuple
    records: list
    metric: str = ""
    entity: str = ""
    candidates: tuple = ()
    forecast: bool = False
    limitations: list = field(default_factory=list)


def money(x):
    return "not available" if x is None else f"${x:,.2f}"


def aged(stock):
    return sorted((r for r in stock if r.get("aged_units")), key=lambda r: (
        -r["aged_units"], -(r.get("avg_days_in_stock") or 0), r["dealer_id"], r["product_family"]))


def by_territory(dealers):
    out = {}
    for r in dealers:
        t = out.setdefault(r["territory_id"], {"territory_id": r["territory_id"], "retail_revenue_usd": 0.0,
                                               "target_retail_usd": 0.0, "dealers": 0, "period_start": r["period_start"],
                                               "period_end": r["period_end"]})
        t["retail_revenue_usd"] += r["retail_revenue_usd"] or 0
        t["target_retail_usd"] += r["target_retail_usd"] or 0
        t["dealers"] += 1
    for t in out.values():
        t["retail_attainment"] = t["retail_revenue_usd"] / t["target_retail_usd"] if t["target_retail_usd"] else None
    return list(out.values())


def _surplus(dealers):
    """Each dealer's sales minus its own target, largest first. Dealers without a target are left out."""
    return sorted(({**r, "versus_target_usd": round(r["retail_revenue_usd"] - r["target_retail_usd"], 2)}
                   for r in dealers if r.get("target_retail_usd")), key=lambda r: -r["versus_target_usd"])


def _attainment(plan, d, load):
    k = (rows(d, "kpis") or [{}])[0]
    start, end = period(d)
    if len(plan.months) == 1:  # one month of the period
        k = next((r for r in rows(d, "sales") if (_day(r["period_start"]).year, _day(r["period_start"]).month) == plan.months[0]), {})
        start, end = (k["period_start"], k["period_end"]) if k else (start, end)
    a, where = k.get("retail_attainment"), place(plan.filters, d)
    if a is None or not k.get("target_retail_usd"):
        return reply(f"There is no sales target for {where} in {span(start, end)}, so attainment cannot be stated.")
    stated = [float(v) for v in re.findall(r"(\d+(?:\.\d+)?)\s*%", plan.question)]
    if any(abs(v - a * 100) > 0.051 for v in stated):
        return reply(f"The current selection shows {pct(a)}, not {stated[0]:g}%. It covers {where}, {span(start, end)}. Check the "
                     "filters.")
    sales, target = k["retail_revenue_usd"], k["target_retail_usd"]
    gap = sales - target
    brief = (f"{pct(a)} of target. Retail sales were {usd(sales)} against a target of {usd(target)} for {span(start, end)}, "
             f"{where}. ")
    ranked, people = _surplus(rows(d, "dealers")), rows(d, "dealers")
    whole = len(plan.months) != 1
    if whole and len(ranked) > 1:
        up, down = [r for r in ranked if r["versus_target_usd"] >= 0], [r for r in ranked if r["versus_target_usd"] < 0]
        brief += (f"{len(up)} of {len(ranked)} dealers met their target and added {usd(sum(r['versus_target_usd'] for r in up))}; "
                  f"{len(down)} fell short by {usd(-sum(r['versus_target_usd'] for r in down))}.")
    else:
        brief += f"That is {usd(abs(gap))} {'above' if gap >= 0 else 'below'} target."
    exact = (f"Retail sales {money(sales)} divided by target {money(target)} = {pct(a)} attainment, {start} to {end}, {where}. "
             f"The difference is {money(gap)}. This explains the arithmetic, not the cause.")
    return Fact(brief, exact, ("kpis", "dealers") if whole and people else ("sales",), [{**k, "period_start": str(start),
                "period_end": str(end)}], "Retail sales against target", plan.filters.dealer)


def _wholesale(plan, d, load):
    k = (rows(d, "kpis") or [{}])[0]
    if k.get("wholesale_revenue_usd") is None:
        return reply("Wholesale shipments are not available for this selection.")
    where = place(plan.filters, d)
    return Fact(f"{usd(k['wholesale_revenue_usd'])} shipped to dealers in {span(*period(d))}, {where}. The sales target applies to "
                "retail sales, so there is no wholesale attainment.",
                f"Wholesale shipments, {d['period']}, {where}: {money(k['wholesale_revenue_usd'])}. The target applies to retail.",
                ("kpis",), [k], "Wholesale shipments", plan.filters.dealer)


def _contributors(plan, d, load):
    ranked, where = _surplus(rows(d, "dealers")), place(plan.filters, d)
    if not ranked:
        return reply(f"No dealer in {where} has a sales target for {span(*period(d))}.")
    if len(ranked) == 1:
        fact = _attainment(Plan("attainment", plan.filters), d, load)
        fact.brief = f"Only {where} is selected, so it is the whole result. " + fact.brief
        return fact
    total = sum(r["versus_target_usd"] for r in ranked)
    ahead = total >= 0
    top = [r for r in (ranked if ahead else reversed(ranked)) if (r["versus_target_usd"] > 0) == ahead][:3]
    if not top:
        return reply(f"Every dealer in {where} finished exactly on target.")
    share = sum(abs(r["versus_target_usd"]) for r in top)
    names = listed(f"{r['dealer_id']} ({usd(abs(r['versus_target_usd']))})" for r in top)
    below = [r for r in ranked if r["versus_target_usd"] < 0]
    brief = (f"{usd(share)} {'above' if ahead else 'below'} target came from {len(top)} dealers: {names}. The total for {where} in "
             f"{span(*period(d))} was {usd(abs(total))} {'above' if ahead else 'below'} target. ")
    brief += (f"{len(below)} dealers finished below target and offset {usd(-sum(r['versus_target_usd'] for r in below))}."
              if ahead and below else "This shows where the result came from, not why.")
    exact = (f"Sales minus target by dealer, {d['period']}, {where}. " + "; ".join(
        f"{r['dealer_id']} ({r['territory_id']}) {money(r['versus_target_usd'])}: sales {money(r['retail_revenue_usd'])}, target "
        f"{money(r['target_retail_usd'])}" for r in top) + f". Net over {len(ranked)} dealers {money(total)}. "
        "This is arithmetic, not a cause.")
    return Fact(brief, exact, ("dealers",), top, "Sales minus target", "", tuple(r["dealer_id"] for r in top))


def _gaps(plan, d, load):
    ranked = [r for r in reversed(_surplus(rows(d, "dealers"))) if r["versus_target_usd"] < 0]
    people, where = len(_surplus(rows(d, "dealers"))), place(plan.filters, d)
    if not ranked:
        return reply(f"No dealer in {where} finished below target in {span(*period(d))}.") if people else \
            reply(f"There is no sales target for {where} in {span(*period(d))}.")
    top = ranked[:3]
    if people == 1:
        r = top[0]
        brief = (f"{usd(-r['versus_target_usd'])} below target. {where} sold {usd(r['retail_revenue_usd'])} against "
                 f"{usd(r['target_retail_usd'])} in {span(*period(d))}, or {pct(r['retail_attainment'])}.")
    else:
        brief = (f"{len(ranked)} of {people} dealers finished below target in {span(*period(d))}, {where}. The largest gaps were "
                 + listed(f"{r['dealer_id']} ({usd(-r['versus_target_usd'])}, {pct(r['retail_attainment'])} of target)" for r in top)
                 + ".")
    exact = f"Largest observed gaps, {d['period']}, {where}: " + "; ".join(
        f"{r['dealer_id']} {money(-r['versus_target_usd'])}" for r in top) + (
        ". These are separate deficits, before offsets by dealers above target, and not forecasts.")
    return Fact(brief, exact, ("dealers",), top, "Gap to target", top[0]["dealer_id"] if len(top) == 1 else "",
                tuple(r["dealer_id"] for r in top))


def _regions(plan, d, load):
    if plan.filters.territory or plan.filters.dealer:
        return reply(f"Only {place(plan.filters, d)} is selected. Clear the territory and dealer filters to compare territories.")
    named = [t.upper() for t in re.findall(r"\b[tT]\d{2}\b", plan.question)]
    table = sorted((t for t in by_territory(rows(d, "dealers")) if t["retail_attainment"] is not None
                    and (not named or t["territory_id"] in named)), key=lambda t: -t["retail_attainment"])
    if not table:
        return reply(f"No territory has a sales target for {span(*period(d))}.")
    best, worst = table[0], table[-1]
    if re.search(r"\b(worst|weakest|lowest|behind|poorest)\b", plan.question, re.I):
        best, worst = worst, best
    text = lambda t: (f"{t['territory_id']} {'reached' if t['retail_attainment'] >= 1 else 'finished at'} "
                      f"{pct(t['retail_attainment'])} of target")
    brief = (f"{text(best)} in {span(*period(d))}, with sales of {usd(best['retail_revenue_usd'])}. "
             f"{worst['territory_id']} was {'lowest' if worst is table[-1] else 'highest'} at {pct(worst['retail_attainment'])}. "
             f"The comparison covers {len(table)} territories{', ' + family_words(plan.filters.family) if plan.filters.family else ''}.")
    exact = f"Retail sales against target by territory, {d['period']}: " + "; ".join(
        f"{t['territory_id']} {money(t['retail_revenue_usd'])} of {money(t['target_retail_usd'])} = {pct(t['retail_attainment'])}"
        for t in table) + ". Territory figures are sums over their dealers."
    return Fact(brief, exact, ("dealers",), table, "Retail sales by territory")


def shifted(filters, dashboard, months):
    """The same filters, ending `months` months earlier."""
    start = _day(period(dashboard)[1]).replace(day=1)
    n = start.year * 12 + start.month - 1 - months
    end = date((n + 1) // 12, (n + 1) % 12 + 1, 1) - timedelta(days=1)
    return filters.model_copy(update={"through": end.isoformat()})


def _change(plan, d, load, trend=False):
    q = plan.question
    yearly = bool(re.search(r"\byear\b|\byoy\b", q, re.I))
    unit = re.search(r"\b(?:last|previous|prior|preceding) (month|quarter)\b", q, re.I)
    if unit and plan.filters.months != {"month": 1, "quarter": 3}[unit.group(1).lower()]:
        return reply(f"The dashboard shows {span(*period(d))}. Choose a one-{unit.group(1).lower()} period to compare "
                     f"{unit.group(1).lower()}s.".replace("one-quarter", "three-month"),
                     ["How do sales compare with the previous period?"])
    before = load(shifted(plan.filters, d, 12 if yearly else plan.filters.months))
    column, label = ("wholesale_revenue_usd", "Wholesale shipments") if plan.key == "Wholesale" or "wholesale" in q.lower() \
        else ("retail_revenue_usd", "Retail sales")
    now, then = (rows(d, "kpis") or [{}])[0], (rows(before, "kpis") or [{}])[0]
    where = place(plan.filters, d)
    if not now.get(column) or not then.get(column):
        return reply(f"{label} for {where} are not available for both {span(*period(d))} and {span(*period(before))}.")
    a, b = now[column], then[column]
    change, up = a - b, a >= b
    months = [r for r in rows(d, "sales") if r.get(column) is not None]
    inside = months[-1][column] - months[0][column] if len(months) > 1 else 0
    asked_up = bool(re.search(r"increas|grow|grew|\bris|rose|improv|\bup\b|higher", q, re.I))
    asked_down = bool(re.search(r"decreas|fall|fell|drop|declin|worsen|slow|\bdown\b|lower", q, re.I))
    brief = (f"{usd(a)}, {'up' if up else 'down'} {abs(change) / b:.1%} from {usd(b)} in {span(*period(before))}. This covers "
             f"{label.lower()} in {span(*period(d))}, {where}. ")
    if trend and asked_up != asked_down and (asked_up != up):
        word = "increase" if asked_up else "decrease"
        if len(months) > 1 and (inside > 0) == asked_up:
            brief += (f"Within the period, monthly sales went from {usd(months[0][column])} in {span(*[months[0]['period_start']] * 2)} "
                      f"to {usd(months[-1][column])} in {span(*[months[-1]['period_start']] * 2)}. ")
        else:
            brief = f"There was no {word}. " + brief
    level = "territory" if not plan.filters.territory and not plan.filters.dealer else "dealer"
    moved = []
    if not plan.filters.dealer:
        group = (lambda rs: {t["territory_id"]: sum(r[column] or 0 for r in rs if r["territory_id"] == t["territory_id"])
                             for t in rs}) if level == "territory" else (lambda rs: {r["dealer_id"]: r[column] or 0 for r in rs})
        x, y = group(rows(d, "dealers")), group(rows(before, "dealers"))
        moved = sorted(({level + "_id": k, "change_usd": round(x.get(k, 0) - y.get(k, 0), 2)} for k in {*x, *y}),
                       key=lambda r: -r["change_usd"] if up else r["change_usd"])[:3]
        first = moved[0]
        brief += (f"The largest {'increase' if first['change_usd'] >= 0 else 'decrease'} was in {first[level + '_id']} "
                  f"({usd(abs(first['change_usd']))}). This shows where sales moved, not why.")
    elif rows(d, "dealers") and rows(before, "dealers"):
        n, m = rows(d, "dealers")[0].get("retail_units"), rows(before, "dealers")[0].get("retail_units")
        if n is not None and m is not None:
            brief += f"Units sold went from {m} to {n}. This shows what changed, not why."
    season = "" if yearly else " The two periods fall in different seasons; ask for the same period last year to compare like with like."
    exact = (f"{label}, {where}: {money(a)} for {d['period']} against {money(b)} for {before['period']}, a change of "
             f"{money(change)} ({change / b:+.1%}). " + ("Monthly: " + "; ".join(f"{r['period_start']} {money(r[column])}" for r in months)
                                                         + ". " if len(months) > 1 else "")
             + ("Largest movements: " + "; ".join(f"{r[level + '_id']} {money(r['change_usd'])}" for r in moved) + ". " if moved else "")
             + "This is arithmetic, not a cause." + season)
    return Fact(brief, exact, ("kpis", "sales", "dealers"), [
        {"period": d["period"], column: a}, {"period": before["period"], column: b}, *moved], label, plan.filters.dealer,
        tuple(r["dealer_id"] for r in moved) if level == "dealer" else (), limitations=[season.strip()] if season else [])


def _forecast(plan, d, load):
    if plan.filters.family:
        return reply("Revenue is forecast for whole dealers, not by product. Clear the product filter, or ask for unit demand.")
    people, where = rows(d, "dealers"), place(plan.filters, d)
    table = [r for r in rows(d, "risks") if not plan.filters.dealer or r["dealer_id"] == plan.filters.dealer] \
        or rows(d, "forecast")
    ready = [r for r in table if r.get("forecast_revenue_usd") is not None and r.get("window_start") and r.get("window_end")]
    if not ready:
        return reply(f"No revenue forecast is available for {where}.")
    start, end = ready[0]["window_start"], ready[0]["window_end"]
    if len(ready) == 1 and (plan.filters.dealer or len(people) <= 1):
        r = ready[0]
        who = place(plan.filters.model_copy(update={"dealer": r.get("dealer_id") or plan.filters.dealer}), d)
        brief = f"{usd(r['forecast_revenue_usd'])} is forecast for {who} in {span(start, end)}. "
        low, high = r.get("forecast_low_80_usd"), r.get("forecast_high_80_usd")
        exact = f"Provisional revenue for {who}, {start} to {end}: {money(r['forecast_revenue_usd'])}."
        if r.get("target_usd"):
            gap = r["target_usd"] - r["forecast_revenue_usd"]
            brief += f"The target is {usd(r['target_usd'])}, so the model projects {usd(abs(gap))} {'below' if gap > 0 else 'above'} it. "
            exact += f" Target: {money(r['target_usd'])}."
        if low is not None and high is not None:
            brief += f"The 80% range is {usd(low)} to {usd(high)}."
            exact += f" Nominal 80% interval: {money(low)} to {money(high)}."
        if r.get("projected_shortfall_usd") is not None:
            exact += f" Projected shortfall: {money(r['projected_shortfall_usd'])}."
        return Fact(brief.strip(), exact, ("forecast" if rows(d, "forecast") else "risks",), [r], "Forecast revenue",
                    r.get("dealer_id") or plan.filters.dealer, forecast=True, limitations=warnings(d, "risks", "forecast"))
    if len({(r["window_start"], r["window_end"]) for r in ready}) != 1:
        return reply("The dealer forecasts cover different periods, so they cannot be added.")
    total, target = sum(r["forecast_revenue_usd"] for r in ready), sum(r["target_usd"] or 0 for r in ready)
    complete = all(r.get("target_usd") for r in ready)
    scope_count = max(len(people), len(table))
    count = f"all {len(ready)} dealers" if len(ready) == scope_count else f"{len(ready)} of {scope_count} dealers"
    brief = f"{usd(total)} is forecast for {span(start, end)}, {where}. It is the sum of the forecasts for {count}. "
    brief += (f"That is {pct(total / target)} of their combined {usd(target)} target." if complete and target else
              "Not every dealer has a target for that period.")
    exact = (f"Provisional revenue for {where}, {start} to {end}: {money(total)}, the sum of point forecasts for {count}."
             + (f" Combined target: {money(target)}." if complete else "")
             + " No range is given for the total, because the dealers' 80% intervals cannot be added.")
    return Fact(brief, exact, ("risks",), [{"window_start": start, "window_end": end, "forecast_revenue_usd": round(total, 2),
                "target_usd": round(target, 2) if complete else None, "dealers": len(ready), "dealers_in_scope": scope_count}],
                "Forecast revenue", forecast=True, limitations=[
                    "The total is a sum of dealer point forecasts. It has no interval.", *warnings(d, "risks")])


def rank_brief(r, measure, count, where, notes=()):
    """One wording for a ranking, whether the rows came from the dashboard or from the agents."""
    when = span(r["window_start"], r["window_end"])
    flagged = any(re.search(rf"\b{r['dealer_id']}\b", w) and ("risk probability" in w) == (measure == "risk_probability")
                  for w in notes if "unlike the training data" in w)
    p, gap = r.get("risk_probability"), r.get("projected_shortfall_usd")
    if measure == "risk_probability":
        brief = (f"{chance(p)} is the highest chance of missing target, at {r['dealer_id']} ({r['territory_id']}), for {when}. "
                 f"It ranks first of {count} dealers in {where}. ")
        brief += f"Its projected shortfall is {usd(gap)}." if gap else "The model projects no shortfall in dollars."
    else:
        brief = (f"{usd(gap)} is the largest projected shortfall, at {r['dealer_id']} ({r['territory_id']}), for {when}. "
                 f"It ranks first of {count} dealers in {where}. ")
        brief += f"Its chance of missing target is {chance(p)}." if p is not None else "Its chance of missing target is withheld."
    return brief + (" Some of its inputs differ from the training data, so review it before use." if flagged else "")


def _rank(plan, d, load):
    measure = "projected_shortfall_usd" if plan.intent == "shortfall" else "risk_probability"
    if plan.filters.family:
        return reply("Dealer risk is estimated for the whole dealer, not by product. Clear the product filter.")
    table, where = rows(d, "risks"), place(plan.filters, d)
    ranked = sorted((r for r in table if r.get(measure) is not None), key=lambda r: (-r[measure], r["dealer_id"]))
    if not ranked:
        return reply(f"No usable dealer forecast is available for {where}.")
    r = ranked[0]
    if plan.filters.dealer or len(table) == 1:
        p, gap = r.get("risk_probability"), r.get("projected_shortfall_usd")
        when = f"for {place(plan.filters, d)} in {span(r['window_start'], r['window_end'])}. "
        odds = f"{chance(p)} chance of missing target" if p is not None else "No usable chance of missing target"
        loss = f"{usd(gap)} projected shortfall" if gap else "No projected shortfall"
        brief = (f"{odds} {when}{loss}. " if measure == "risk_probability" else f"{loss} {when}{odds}. ")
        brief += "Only this dealer is selected; clear the dealer filter to rank dealers."
    elif not r[measure]:
        return reply(f"The model projects no shortfall for any dealer in {where}.")
    else:
        brief = rank_brief(r, measure, len(ranked), where, warnings(d, "risks"))
    exact = (f"Ranked by {'estimated probability of missing target' if measure == 'risk_probability' else 'projected shortfall'} over "
             f"{len(ranked)} dealers, {where}, {r['window_start']} to {r['window_end']} (provisional model forecast): " + "; ".join(
                 f"{i}. {x['dealer_id']} probability {'withheld' if x.get('risk_probability') is None else format(x['risk_probability'], '.2%')}, "
                 f"shortfall {money(x.get('projected_shortfall_usd'))}" for i, x in enumerate(ranked[:5], 1))
             + ". Probability and dollars are separate orders.")
    return Fact(brief, exact, ("risks",), ranked[:5], "Chance of missing target" if measure == "risk_probability" else
                "Projected shortfall", r["dealer_id"], forecast=True, limitations=warnings(d, "risks"))


def _inventory(plan, d, load):
    stock, where = [r for r in rows(d, "inventory") if r.get("units_on_hand") is not None], place(plan.filters, d)
    if not stock:
        return reply(f"No stock record is available for {where}.")
    on = stock[0]["snapshot_date"]
    total, old, ranked = sum(r["units_on_hand"] for r in stock), sum(r["aged_units"] or 0 for r in stock), aged(stock)
    if not ranked:
        return Fact(f"No aged stock. All {total:,} units had been in stock for 180 days or less on {day(on)}, {where}.",
                    f"{total} units on hand and 0 aged over 180 days on {on}, {where}.", ("inventory",), [], "Aged stock",
                    plan.filters.dealer)
    per = {}
    for r in ranked:
        per[r["dealer_id"]] = per.get(r["dealer_id"], 0) + r["aged_units"]
    top = ranked[:3]
    item = lambda r: (f"{r['dealer_id']} {family_words(r['product_family'])} ({r['aged_units']} aged of {r['units_on_hand']}"
                      + (f", {r['avg_days_in_stock']:,.0f} days on average)" if r.get("avg_days_in_stock") else ")"))
    level = [r for r in ranked if r["aged_units"] == top[0]["aged_units"]]
    brief = (f"{old:,} of {total:,} units ({old / total:.1%}) had been in stock for more than 180 days on {day(on)}, {where}. Review "
             f"first: {listed(item(r) for r in top)}.")
    if len(level) > 3:
        brief += f" {len(level)} dealer and product lines tie at {top[0]['aged_units']} aged units; the oldest are shown."
    exact = (f"Stock snapshot {on}, {where}: {total} units on hand, {old} aged over 180 days, in {len(per)} dealers. Most aged: "
             + "; ".join(f"{r['dealer_id']} {r['product_family']} {r['aged_units']} aged of {r['units_on_hand']}, average "
                         f"{r['avg_days_in_stock']} days" for r in ranked[:5]) + ". Stock age does not establish a cause.")
    if re.search(r"\bwhy\b", plan.question, re.I):
        brief += " This shows where the aged stock is, not why it aged."
    single = top[0]["dealer_id"] if len(per) == 1 or len(level) == 1 else ""
    return Fact(brief, exact, ("inventory",), ranked[:5], "Aged stock", single, tuple(dict.fromkeys(r["dealer_id"] for r in top)),
                limitations=warnings(d, "inventory"))


LOCAL = {"attainment": _attainment, "wholesale": _wholesale, "contributors": _contributors, "gaps": _gaps, "regions": _regions,
         "compare_period": _change, "trend": lambda p, d, load: _change(p, d, load, True), "forecast": _forecast,
         "shortfall": _rank, "probability": _rank, "inventory": _inventory}
# The agents answer these as well, with charts and a full trace, when the question stands on its own.
SHARED = {"shortfall", "probability", "inventory"}


def unsupported(plan, dashboard):
    """Why a filter rules out a service question. A filter is never dropped to get an answer."""
    f = plan.filters
    if plan.intent == "demand" and f.dealer:
        return reply("Unit demand is forecast by territory and product, not for one dealer. Clear the dealer filter, or ask for the "
                     "dealer's revenue forecast.")
    if f.family and plan.intent in USES_RISKS:
        return reply("Dealer risk and actions are assessed for the whole dealer, not by product. Clear the product filter.")
    if f.family and plan.intent in ("parts", "ptx", "winback", "growth", "compare_dealers"):
        return reply("That list is not available by product. Clear the product filter.")
    if plan.intent == "trend" or (plan.intent == "compare_period" and plan.topic == "inventory"):
        if plan.topic == "inventory" and not re.search(r"sales|revenue|target", plan.question, re.I):
            return reply("Only the latest stock snapshot is loaded, so a stock trend cannot be shown.")
    if plan.intent == "forecast" and plan.topic == "inventory" and not re.search(r"sales|revenue", plan.question, re.I):
        return reply("There is no stock forecast. I can show the unit demand forecast or the aged stock to review.",
                     [] if f.dealer else ["What is the unit demand forecast?", "Which inventory needs management attention?"])
    return None


def local(plan, dashboard, load):
    """A Fact, an honest reply, or None when the agents have to answer."""
    fn = LOCAL.get(plan.intent)
    return fn(plan, dashboard, load) if fn else None


# --- wording for the agents and reading their results ----------------------------------------------------------------


def question_for(plan):
    """A complete question with its scope named, so nothing depends on text the agents have not seen."""
    d, i = plan.filters.dealer, plan.intent
    who = d or (f"territory {plan.filters.territory}" if plan.filters.territory else "all dealers")
    if i == "action" and plan.topic == "inventory":
        return f"Are ACT-01 and ACT-02 feasible for {d}?"
    if i == "why_risk":
        return f"Why is {d} at risk of missing target?"
    if i == "action":
        return f"What action should management consider for {d}, which may miss its target?"
    if i == "trades":
        return f"Is ACT-01 feasible for {d}?" if d else f"Which dealers have trade candidates in {who}?"
    fixed = {"shortfall": f"Which dealers have the largest projected shortfall for {who}?",
             "probability": f"Which dealers have the highest miss risk for {who}?",
             "growth": f"What growth opportunities are there for {who}?", "winback": f"Show win-back candidates for {who}",
             "replacement": f"Show replacement candidates for {who}", "ptx": f"Show PTx cross-sell candidates for {who}",
             "parts": f"What growth opportunities are there for {who}?", "conversion": f"What is the win rate for {who}?",
             "pipeline": f"Show the sales pipeline for {who}", "outcomes": f"Show action outcomes for {who}"}
    if i == "demand":
        return f"What is the unit demand forecast for {words(plan.filters.family) + ' in ' if plan.filters.family else ''}{who}?"
    if i == "allocation":
        return f"Review the allocation for {who}"
    return fixed.get(i, plan.question)


def _first(results, name):
    table = results.get(name)
    return table.rows if table else []


def agent_brief(result, plan, where, actions):
    """(brief, dealer, other dealers, metric) read from typed results, or None when no wording is defined."""
    res = result.results
    if result.route == "investigation" and _first(res, "get_dealer_performance"):
        return _investigation_brief(result, plan, actions)
    if ranked := _first(res, "ranking"):
        table = res["ranking"]
        counts = [int(m.group(1)) for w in table.warnings if (m := re.search(r"over (\d+) dealers", w))]
        measure = "projected_shortfall_usd" if any("ranked by projected shortfall" in w for w in table.warnings) else "risk_probability"
        return (rank_brief(ranked[0], measure, counts[0] if counts else len(ranked), where, table.warnings), ranked[0]["dealer_id"],
                (), "Projected shortfall" if measure.startswith("projected") else "Chance of missing target")
    if "find_trade_candidates" in res:
        table = _first(res, "find_trade_candidates")
        if not table:
            return f"No dealer trade candidate was found for {where}.", "", (), "Trade candidates"
        r = table[0]
        return (f"{usd(r['expected_benefit_usd'])} is the largest estimated benefit: one {words(r['product_family'])}, "
                f"{r['days_in_stock']:,.0f} days in stock, from {r['from_dealer_id']} to {r['to_dealer_id']}. It is first of "
                f"{len(table)} candidates listed for {where}. None is confirmed as feasible: both dealers must agree, and the "
                "benefit rests on assumed distances and costs.", "", (r["from_dealer_id"], r["to_dealer_id"]), "Trade candidates")
    if "find_growth_opportunities" in res:
        return _growth_brief(_first(res, "find_growth_opportunities"), plan, where)
    if table := _first(res, "compare_dealers"):
        ranked = sorted((r for r in table if r.get("attainment") is not None), key=lambda r: -r["attainment"])
        if not ranked:
            return None
        when = next((m.groups() for w in res["compare_dealers"].warnings if (m := re.search(r"(\d{4}-\d\d-\d\d) to (\d{4}-\d\d-\d\d)", w))), None)
        ends = ranked if len(ranked) < 4 else [ranked[0], ranked[-1]]
        return (listed(f"{r['dealer_id']} reached {pct(r['attainment'])} of target with {usd(r['retail_usd'])} in sales" for r in ends)
                + (f", {span(*when)}. " if when else ". ") + (
                    f"These are the highest and lowest of {len(ranked)} dealers. " if len(ends) < len(ranked) else "")
                + f"{ends[-1]['dealer_id']} holds {ends[-1]['aged_units'] or 0:,.0f} aged units of {ends[-1]['stock_units'] or 0:,.0f} in stock.",
                "", tuple(r["dealer_id"] for r in ends[:3]), "Target attainment")
    if table := _first(res, "forecast_demand"):
        total, families, months = 0, {}, sorted({str(r["month"])[:10] for r in table})
        for r in table:
            total += r["forecast_units"] or 0
            families[r["product_family"]] = families.get(r["product_family"], 0) + (r["forecast_units"] or 0)
        top = max(families, key=families.get)
        return (f"{total:,.0f} units are forecast to sell in {span(months[0], months[-1])}, {where}. "
                + (f"{family_words(top).capitalize()} are the largest part, at {families[top]:,.0f} units. " if len(families) > 1 else "")
                + "This is a provisional model estimate, added up without a range.", "", (), "Unit demand")
    if table := _first(res, "simulate_scenario"):
        add = lambda c: sum(r[c] or 0 for r in table)
        base, after = add("base_revenue_usd"), add("scenario_revenue_usd")
        assumed = next((w for w in res["simulate_scenario"].warnings if w.startswith("what-if")), "")
        size = assumed.removeprefix("what-if, ").split(";")[0]
        return (f"{usd(after)} in revenue, {'up' if after >= base else 'down'} from {usd(base)}, over the next three months for {where}. "
                f"The case tested is {size}. Units would go from {add('base_units'):,.0f} to {add('scenario_units'):,.0f} and gross margin "
                f"from {usd(add('base_gross_margin_usd'))} to {usd(add('scenario_gross_margin_usd'))}. Customer response is an assumption, "
                "not a measured effect.", "", (), "Scenario revenue")
    if table := _first(res, "query_metrics"):
        if "gap_units" in table[0]:
            r = table[0]
            return (f"{abs(r['gap_units']):,.1f} units {'short' if r['flag'] == 'short' else 'over'}: {r['dealer_id']} "
                    f"{family_words(r['product_family'])} for the next three months, first of the rows flagged for {where}. It has "
                    f"{r['stock_units']:,.0f} in stock and {r['planned_units']:,.0f} planned against a forecast of {r['forecast_units']:,.1f}. "
                    "Dealer demand is a share of the territory forecast, so confirm the allocation window first.", r["dealer_id"], (),
                    "Allocation")
        if table[0].get("metric") == "win_rate_closed_12m" and table[0]["value"] is not None:
            return (f"{pct(table[0]['value'])} of opportunities closed in the last 12 months were won, {where}. This is an observed rate, "
                    "not a forecast.", "", (), "Win rate")
    if "get_action_outcomes" in res:
        table = _first(res, "get_action_outcomes")
        if not table:
            return (f"No action outcome has been recorded yet ({where}). Outcomes appear here after a reviewer records one in "
                    "Decisions.", "", (), "Action outcomes")
        r = table[0]
        return (f"{r['metric']} went from {r['baseline_value']:g} to {r['follow_up_value']:g} {r['unit']} after {r['action_id']}, observed "
                f"{day(r['observed_on'])}. There is no comparison group, so this does not show that the action worked.", "", (),
                "Action outcomes")
    return None


def _growth_brief(table, plan, where):
    kind = plan.intent
    name = {"winback": "Customers to win back", "replacement": "Replacement candidates", "ptx": "Precision upgrade candidates"}.get(
        kind, "Parts and service potential")
    consent = "Contact needs customer outreach eligibility to be confirmed."
    if not table:
        return f"No candidate was found for {where}.", "", (), name
    usable = [r for r in table if r.get("applicability") != "material_ood" and r.get("probability") is not None]
    if usable and usable[0].get("expected_value_usd") is not None:
        r = max(usable, key=lambda r: r["expected_value_usd"])
        return (f"{usd(r['expected_value_usd'])} is the largest parts and service potential, for customer {r['customer_id']} at "
                f"{r['dealer_id']}. It is first of {len(table)} customers listed for {where}. This is gross potential, not added revenue. "
                + consent, "", tuple(dict.fromkeys(r["dealer_id"] for r in usable[:3])), name)
    if usable:
        r = usable[0]
        event = {"winback": "buys again within six months", "replacement": "buys the same product type within six months"}.get(
            kind, "buys parts or service")
        # the services list by their own order, so the first usable row is described and not called the highest
        return (f"{pct(r['probability'])} is the estimated chance that customer {r['customer_id']} at {r['dealer_id']} {event}. It is the "
                f"first usable estimate of {len(table)} customers listed for {where}. This is for review only and does not measure the "
                "effect of contact. " + consent, "", tuple(dict.fromkeys(r["dealer_id"] for r in usable[:3])), name)
    return (f"{len(table)} customers are listed for {where}, starting with {table[0]['customer_id']} at {table[0]['dealer_id']}. No "
            "likelihood is shown, because none is supported for these customers. " + consent, "", (), name)


def _investigation_brief(result, plan, actions):
    res = result.results
    perf = res["get_dealer_performance"].rows[0]
    dealer = perf["dealer_id"]
    p = (_first(res, "predict_dealer_risk") or [None])[0]
    who = f"{dealer} ({perf['territory_id']})"
    seen = (f"It sold {pct(perf['retail_attainment'])} of target in {span(perf['period_start'], perf['period_end'])}."
            if perf.get("retail_attainment") is not None else "Its recent attainment is not available.")
    usable = p and p.get("risk_probability") is not None
    if usable and p.get("projected_shortfall_usd") and (perf.get("retail_attainment") or 0) >= 1:
        seen += " That does not match the forecast, so check it with the dealer first."
    risk = (f"{chance(p['risk_probability'])} chance that {who} misses target in {span(p['window_start'], p['window_end'])}. "
            f"Forecast sales are {usd(p['forecast_revenue_usd'])} against a target of {usd(p['target_usd'])}"
            + (f", a shortfall of {usd(p['projected_shortfall_usd'])}. " if p.get("projected_shortfall_usd") else ". ")) if usable else \
        f"No usable forecast is available for {who}. "
    rec, metric = result.recommendation, "Chance of missing target"
    step = ""
    if rec:
        owner = words(rec.owner_role)
        step = f"{actions.get(rec.action_id, rec.action_id)} ({rec.action_id})"
        need = (f"It still needs {approvals(rec.unresolved_approvals)}." if rec.unresolved_approvals else
                "No approval is open in the sample policy.")
        step = (f"Consider: {step}, led by the {owner}. {need} Nothing is done until a person decides.")
    if plan.intent in ("action", "trades"):
        if not rec:
            return (f"No action can be recommended for {who} now. " + (
                "The assessment could not be completed, so please ask again." if any(t.error for t in result.trace) else
                _assessed(res)), dealer, (), "Recommended action")
        money_first = f"{usd(p['projected_shortfall_usd'])} projected shortfall for {who} in {span(p['window_start'], p['window_end'])}. " \
            if usable and p.get("projected_shortfall_usd") else risk if usable else f"For {who}: "
        if plan.intent == "trades" or plan.topic == "inventory":
            stock = _first(res, "get_inventory_health")
            money_first = (f"{sum(r['aged_units'] or 0 for r in stock)} of {sum(r['units_on_hand'] or 0 for r in stock)} units at {who} are "
                           f"aged, on {day(stock[0]['snapshot_date'])}. " if stock else f"For {who}: ")
            if rec.feasibility == "conditional":
                step = step.replace("Consider: ", "Possible, not confirmed: ")
        else:
            step = seen + " " + step
        return (money_first + step).strip(), dealer, (), "Recommended action"
    drivers = [r for r in _first(res, "explain_prediction") if r.get("rank") and r["contribution_logodds"] > 0][:2]
    why = ("The model's estimate is raised most by " + listed(FEATURES.get(r["feature"], words(r["feature"])) for r in drivers)
           + ". That describes the model, not a cause. " if drivers else "")
    return (risk + seen + " " + why + (step if plan.intent == "investigate" else "")).strip(), dealer, (), metric


def _assessed(results):
    table = _first(results, "action_assessment")
    return "None of the actions checked meets its conditions." if table else "The actions could not be checked."


def suggestions(intent, plan, dashboard, entity, agents):
    """Up to three questions this scope can answer."""
    f, risks = plan.filters, rows(dashboard, "risks")
    dealer = entity or f.dealer
    forecast = bool(risks) and not f.family
    many = len(rows(dashboard, "dealers")) > 1 and not f.dealer
    target = any(r.get("target_retail_usd") for r in rows(dashboard, "dealers"))
    out = []
    if dealer and forecast and agents:
        out += [("why_risk", f"Why is {dealer} at risk?"), ("action", f"What action should management consider for {dealer}?")]
    if intent in ("inventory", "trades", "allocation", "demand", "growth", "parts", "winback", "replacement", "ptx"):
        out = ([("inventory", "Which inventory needs management attention?")] if rows(dashboard, "inventory") else []) + (
            [("trades", "Are there feasible dealer trade opportunities?")] if agents else []) + (
            [("growth", "What growth opportunities should we review?")] if agents and not f.family else [])
    if many and target:
        out.append(("contributors", "Which dealers contributed most to the result?"))
    if forecast:
        out.append(("forecast", f"What is the forecast for {dealer}?" if dealer else "What is the forecast for the next available period?"))
        if many:
            out += [("shortfall", "Which dealer has the largest projected financial shortfall?"),
                    ("probability", "Which dealer has the highest probability of missing target?")]
    out.append(("compare_period", "How do sales compare with the previous period?"))
    return [text for name, text in out if name != intent][:3]
