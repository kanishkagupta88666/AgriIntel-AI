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
from concurrent.futures import ThreadPoolExecutor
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
    area: str = ""  # the one territory the answer pointed at
    action: str = ""  # the playbook action the answer recommended, so "why was this suggested?" means that one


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


def cap(text):
    return text[:1].upper() + text[1:]


def listed(items):
    items = list(items)
    if not items:
        return ""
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
                  "probability": "probability", "ranking": "probability", "shap": "drivers", "aging": "inventory",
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
    ("outcomes", r"\boutcomes?\b|\bactions?\b.*\bwork(ed)?\b|\bresults? of (the |our )?actions?|\b(tried|we did|we've done|we took)\b.*\b(work|help|pa(y|id))"),
    ("reliability", r"^(?=.*\b(forecast\w*|model\w*|predict\w*|estimates?|projections?|numbers|chances?|ranges?)\b).*\b(reliab\w+|"
                    r"accura\w+|trust\w*|confiden\w+|how (good|sure|certain)|any good|rely|believe|limit(s|ations?)|uncertain\w*)\b"),
    ("documents", r"\b(agco|deere|cnh|fendt|massey|usda|wasde|purdue|10-?k|8-?k|filings?|earnings|press release|"
                  r"farm (income|economy)|public (documents?|reports?|sources?)|ag barometer|industry)\b"),
    ("allocation", r"\ballocat\w+"),
    ("trades", r"\b(trad(e|es|ing)|transfers?|swap\w*|rebalanc\w+)\b|\bdealer[- ]to[- ]dealer\b|\bmov(e|ing)\b.*\b(stock|units|machines|"
               r"inventory|equipment)\b.*\b(dealers?|between|another)\b"),
    ("winback", r"\bwin\w*[- ]?(them )?back\b|\breactivat\w+|\b(inactive|lapsed|lost) customers?|"
                r"\b(stopped|not|no longer|quit|haven't|hasn't) (been )?(buying|bought|ordering|ordered)\b|\bgone quiet\b"),
    ("replacement", r"\breplac\w+\b|\b(due|ready|time) for (a |an )?(new|upgrade|another)\b|\bneed (a )?new (machine|tractor|equipment)"),
    ("parts", r"\b(parts|aftermarket|service) (and service )?(opportunit\w+|potential|customers?|sales|growth)|"
              r"\bparts\b.*\b(opportunit|potential)"),
    ("ptx", r"\b(ptx|precision (upgrade|planting)|cross[- ]?sell\w*|upgrade (candidate|opportunit)\w*)\b"),
    ("growth", r"\bgrowth (opportunit\w+|potential|candidates?|areas?)\b|\broom to grow\b|\bupside\b|\bwhere\b.*\bgrow\b|\b(which|what) (customers?|opportunit\w+)\b|"
               r"\bwhere can we grow\b"),
    ("deal_time", r"\bhow (long|many days|quickly|fast)\b.*\b(close|win|deals?|sale)\b|\b(sales cycle|days to (win|close))\b"),
    ("quote_odds", r"\b(quotes?|deals?|opportunit\w+)\b.*\b(likely|chance|probab\w+|odds)\b|\b(likely|chance|probab\w+|odds)\b.*\b(close|win|won|"
                   r"convert)\b"),
    ("conversion", r"\bwin rate\b|\b(share|percent\w*|proportion|how many|how often)\b.*\b(win|won)\b|\bconver(t|sion)\w*\b|\bclose rate\b"),
    ("pipeline", r"\b(pipeline|funnel|crm|negotiations?|leads|quote stage|quotes|quoted|deals in progress|open (quotes?|deals?|opportunit\w+)|opportunities by stage)\b"),
    ("demand", r"\bdemand\b|\bunits?\b.*\b(forecast|expected)|\bforecast\b.*\bunits?\b"),
    ("compare_period", r"\b(previous|prior|preceding|earlier) (\w+ )?(period|quarter|months?|year)\b|\b(period|quarter|months) before\b|"
                       r"\b(compar\w+|versus|vs\.?|against|than|change[sd]? (since|from))\b.*\b(last|previous|prior) "
                       r"(period|quarter|year|months?)\b|\byear[- ]on[- ]year\b|\byear[- ]over[- ]year\b|\byoy\b|"
                       r"\bsame (time|period|months|quarter) (last|a) year|\b(a|one) year (ago|earlier)\b|\b(than|from|on|versus|vs\.?|against|with) "
                       r"last year\b"),
    ("priority", r"^(?!.*\b(stock|inventory|units)\b).*(\bneeds? (the most |most |our |my )?attention\b|\b(call|visit|see|focus|look|start|tackle|"
                 r"prioriti[sz]e|deal with|speak to|talk to)\b.*\b(first|most|today)\b|\bpriorit(y|ies)\b|\b(biggest|main|worst) "
                 r"(problem|issue|concern|worry)s?\b|\bworr(y|ied|ies)\b|\bconcern(s|ed)?\b)"),
    ("compare_dealers", r"\bcompare\b.*\bdealers\b|\bdealers side by side\b"),
    ("contributors", r"\bcontribut\w+|\b(top|best|leading|strongest)\b.*\bdealers?\b|\bdealers?\b.*\b(drove|sold (the )?most|"
                     r"above target|performed best)\b|\bwho (drove|sold)\b"),
    ("inventory", r"^(?!.*\b(actions?|recommend\w*|what should|do about)\b).*(\btoo (many|much)\b(?!.*\b(target|risk|discount)\b)|\bolder than\b|\bover 180 days\b|\b(inventory|(over)?stock\w*|age?ing|aged|unsold|on hand|"
                  r"slow[- ]moving|sitting (too long|around|on|unsold|in|at))\b)"),
    ("drivers", r"\b(push\w*|rais(es?|ing)|driv\w+|increas\w+|mak(es?|ing)|contribut\w+|hurt\w*|factors?|weighs?|behind)\b.*\b(risk\w*|"
                r"chance|probability)\b|\brisk (drivers?|factors?)\b|\b(hurting|holding back) (this|that|the) dealer\b|"
                r"\battributions?\b"),
    ("why_risk", r"\bwhy\b.*\brisk\b|\bwhy\b(?!.*\b(we|our|sales|revenue|company|territor\w+|region|t\d\d)\b).*\b(miss\w*|"
                 r"shortfall|behind|below)\b"),
    ("shortfall", r"\bshortfalls?\b|\bfinancial risks?\b|\b(revenue|sales|money)\b.*\b(at risk|los(e|ing))\b|\bat risk of losing\b|"
                  r"\bprojected gap\b"),
    ("probability", r"\b(probability|chance|likelihood|odds|likely|risk(s|iest|y)?)\b.*\b(miss\w*|target|dealers?)\b|"
                    r"\b(dealers?|highest|most|biggest|greatest)\b.*\b(risk(s|iest|y)?|likely)\b|\bat risk\b"),
    ("action", r"\bactions?\b|\brecommend\w*|\bshould (we|i|they|management|the manager)\b|\bmanagement\b.*\b(do|consider)\b|"
               r"\bwhat (can|could) (we|i|be) (do|done)\b|\b(suggest|advise|propose)\w*\b.*\b(do|doing|take)\b|\b(leadership|executives?)\b.*\b(do|consider)\b|\bnext steps?\b|\bapprovals?\b|\bwhat do (we|i) do\b|\bdo about\b"),
    ("gaps", r"\b(behind|below|under|missed|missing|miss|off|short of) (the |their |its |our )?(target|plan|goal|budget|number)s?\b|\bbehind\b|"
             r"\bgaps?\b|\b(far|how much) (above|off|from)\b|\bdragging\b|\b(bottom|lagging)\b|\blosing\b|\bfall\w* short\b|"
             r"\bunderperform\w*|\bresponsible\b|\b(worst|weakest) dealers?\b"),
    ("regions", r"\b(which|compare|best|worst|rank|by|across|every|another|strongest|weakest)\b.*\b(territor\w+|regions?)\b|"
                r"\bregional\b"),
    ("forecast", r"\bforecast\w*|\bnext (quarter|month|year)\b|\bpredict\w*|\bproject(ed|ion)s?\b|\bnext (available )?period\b|\bhappens? next\b|"
                 r"\bwhat(\s+is|'s)? next\b|\boutlook\b|\bexpect(ed)?\b|\bwill (we|it|they|sales|revenue)\b|\bwill\b.*\b(make|hit|meet|reach|sell|miss|do)\b|\bgoing to\b"),
    ("monthly", r"\b(by|per|each|every) month\b|\bmonth[- ]by[- ]month\b|\bmonthly\b"),
    ("trend", r"\bgetting (older|worse|better|bigger|smaller)\b|\b(increas|decreas|grow(?!er)|grew|ris(?:e|en|ing)|rose|fall|fell|drop|declin|improv|worsen|slow|chang|trend)\w*\b|"
              r"\bgo(ing|ne)? (up|down)\b|\b(up|down) (so much|from|this)\b|\b(is|are|was|were) (it |sales |revenue )?(up|down|"
              r"higher|lower)\b"),
    ("wholesale", r"\bsell(ing)? (more |less )?(in)?to dealers\b|\bship(ped|ping|s)?\b|\bwholesale\b|\bshipments?\b"),
    ("attainment", r"\battainment\b|\btargets?\b|\bsales\b|\brevenues?\b|\bsold\b|\bperformance\b|\d\s*%|\bsummari[sz]e\b|"
                   r"\b(plan|goal|budget|quota)\b|\b(our|its|their|his|her|the) numbers?\b|\bheadline\w*\b|\b(sell|selling|sells)\b|\bhow('s| is| are| did) (the )?(we|"
                   r"business|things|company|it all) ?(doing|going|performing|do|looking)?\b|\bhow\b.*\b(doing|performing|perform)\b"),
)]
LOOSE = {"attainment", "inventory", "forecast", "trend", "stock_family", "stock_area", "stock_dealer", "product_sales", "top_dealers"}  # matched by one everyday word, so the rest of the question has to be understood as well
BARE = re.compile(r"^(and |so |but )*(why|how so|explain( it| this| that| this chart)?|tell me more|go on|more detail|"
                  r"what does (this|it) (show|mean)|why is (this|that|it)( so)?)[ ?.!]*$", re.I)
CHART = re.compile(r"\b(explain|summari[sz]e|describe) (this|the) (chart|graph)\b|\bwhat does (this|the) (chart|graph) (show|mean)\b", re.I)
WHAT_ABOUT = re.compile(r"^\W*(and|so|ok(ay)?|now|what about|how about|same for|for)\b", re.I)
SYNONYMS = {"combine": "harvesters?", "hay_forage": "hay|forage|balers?", "row_crop_tractor": "row[- ]crops?", "planter": "seeders?",
            "utility_compact_tractor": "compacts?|utility tractors?", "high_hp_4wd_tractor": "4wd|four[- ]wheel[- ]drive|high horsepower"}
# Who or what a question is about. It decides the answer as much as the measure does.
_ASKS = r"\b(?:which|what|by|per|each|every|rank|compare|top|bottom|best|worst|weakest|strongest|highest|lowest|biggest|any)\b"
SUBJECTS = {"family": r"products?|product (?:famil(?:y|ies)|lines?|types?)|famil(?:y|ies)|machines?|equipment|lines?|models?",
            "territory": r"territor(?:y|ies)|regions?|areas?|parts? of the (?:country|business|network)|markets?", "dealer": r"dealers?|dealerships?",
            "customer": r"customers?|growers?|farmers?"}
AHEAD = re.compile(r"\b(forecast\w*|predict\w*|project(ed|ions?)|expect\w*|next (quarter|period|(three|3) months)|will|going to|likely|"
                   r"outlook|on track|coming (months|quarter))\b", re.I)
UNDER = re.compile(r"\b(behind|below|under|underperform\w*|slip\w*|slid\w*|shrink\w*|declin\w*|worse\w*|drop\w*|fall\w*|fell|short\w*|miss\w*|off|lag\w*|gaps?|weak\w*|worst|lowest|bottom|poor\w*|fewest|least|smallest|"
                   r"dragging|losing)\b", re.I)
OVER = re.compile(r"\b(above|over|beat\w*|exceed\w*|best|top|strong\w*|highest|most|largest|biggest|leading)\b", re.I)
RECENT = re.compile(r"\b(recent|last|past|previous|latest|current|year ago|a year|this (one|quarter|period)|so far|now|today|what we sold)\b", re.I)
AGED = re.compile(r"\b(age?ing|aged|old\w*|sitting|slow|stuck|attention|180)\b", re.I)
COMPANY = re.compile(r"\b(we|our|us|company|business|overall)\b", re.I)
NOT_TRACKED = re.compile(r"\b(sales ?(reps?|people|persons?|team|staff)|salespeople|employees?|staff|headcount|used (equipment|machines?|tractors?|"
                         r"units?)|second[- ]hand|pre[- ]owned|rentals?|leases?|leasing|warrant(y|ies)|online|website|state|states|count(y|ies)|"
                         r"cit(y|ies)|social media|satisfaction|nps|cash ?flow|receivables?)\b", re.I)
REFERS = re.compile(r"\b(this|that|these|those|it|its|it's|they|their|them|here|there|the (result|number|figure|total|same))\b|"
                    r"\bwhat happens next\b|^\W*why\W*$", re.I)
THIS_DEALER = re.compile(r"\b(this|that|the same) (dealer|one|dealership)\b|\b(its|their|it|they|them)\b", re.I)
# After a recommendation: a question about why that recommendation was made, not about the dealer's risk.
WHY_ACTION = re.compile(r"\bwhy\b.*\b(suggest\w*|recommend\w*|propos\w*|advis\w*|chose|chosen|choose|pick\w*|select\w*|(this|that|the) "
                        r"(action|option|step|one|recommendation|suggestion))\b|\b(explain|justify|reasons? (for|behind))\b.*\b(recommendation|"
                        r"suggestion|proposal|this action|that action)\b|\bwhat is (this|that|the) (recommendation|suggestion) based on\b", re.I)
THIS_TERRITORY = re.compile(r"\b(this|that) (territory|region|area)\b", re.I)
EVERYONE = re.compile(r"\b(overall|company|all (the )?(dealers|territories|regions)|whole (business|network)|in total)\b", re.I)
ABOUT_ONE_DEALER = {"why_risk", "action", "action_why", "drivers", "dealer_options"}
USES_RISKS = {"quote_odds", "dealer_summary", "why_risk", "action", "action_why", "forecast", "shortfall", "probability", "investigate", "drivers", "priority", "reliability",
              "versus_recent", "area_forecast", "shortfall_total"}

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
    areas: tuple = ()
    reply: dict | None = None
    action: str = ""  # the recommendation under discussion, for "action_why"
    trace: list = field(default_factory=list)  # a model's help with reading the question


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


def territory_names(dashboard):
    """Every territory's name. The market rows hold only the territories in scope, so the adapter adds the full list."""
    return {r["territory_id"]: r["name"] for r in rows(dashboard, "market") if r.get("name")} | dashboard.get("_names", {})


def with_names(text, dashboard):
    """Add territory names to display text. The full record keeps the IDs."""
    for area, name in territory_names(dashboard).items():
        i = re.escape(area)
        text = re.sub(rf"(?<!{re.escape(name)} )\({i}\)", f"({name})", text)
        text = re.sub(rf"(?<!{re.escape(name)} \()\b(?:territory )?{i}\b", f"{name} ({area})", text)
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
    if NOT_TRACKED.search(q) and intent != "documents":
        return reply(f"This data does not cover {NOT_TRACKED.search(q).group(0).lower()}. It holds retail and wholesale sales, targets, "
                     "dealers, territories, products, stock, quotes and customers.")
    if OUTSIDE.search(q):
        return reply("That information is not held here. The public documents cover AGCO, Deere, CNH, USDA and Purdue.")
    if NOT_HELD.search(q) and intent not in ("scenario", "documents"):
        return reply("Margin, profit and discount figures are not held for dealers or territories, so I will not estimate them.")
    ahead = window(dashboard)
    if intent in USES_RISKS - {"why_risk", "action", "priority"} | {"demand", "dealer_summary"} and not _MONTHS.search(q) and FAR.search(
            re.sub(r"\b(than|as|from|against|versus|vs|with) (this|last|the last) (year|quarter)\b|\b(the )?next (available )?quarter\b", "",
                   q, flags=re.I)):
        again = re.sub(r"(?<=\bis )next quarter\b|\bnext quarter(?= (be|look\w*|going|will|compare\w*)\b)", "the next three months", q, flags=re.I)
        again = re.sub(r"\b(in |for |over |during )?(the )?next quarter\b", "over the next three months", again, flags=re.I)
        again = re.sub(r"\bthis one\b|\bthis quarter\b", "the last three months", re.sub(r"^Is the next three", "Are the next three", again))
        return reply("The only forecast available covers the next three complete months" + (
            f", {span(*ahead)}" if ahead else "") + ". Longer or calendar-based forecasts are not supported.",
            [again if not FAR.search(again) else "What is the forecast for the next available period?"] if ahead else ())
    return None


def _find_intent(q):
    return next((name for name, pattern in INTENTS if pattern.search(q)), "")


def _subject(q):
    """The kind of thing the question asks to name or rank, or none when it asks about one result."""
    found = [(m.start(), name) for name, noun in SUBJECTS.items()
             if (m := re.search(rf"{_ASKS}(?:\W+(?!(?:of|to|for|from|against)\b)[\w']+){{0,4}}?\W+(?:{noun})\b", q, re.I))]
    if found:
        # "product line", "dealers in each region": the first noun after the question word is the subject
        return min(found, key=lambda f: (f[0], re.search(rf"\b(?:{SUBJECTS[f[1]]})\b", q[f[0]:], re.I).start()))[1]
    if re.search(r"\bwho('s| is| are| has| have| should| do| drove| sold| missed| beat)?\b", q, re.I):
        return "dealer"
    return "place" if re.search(r"\bwhere\b|\bconcentrat\w+", q, re.I) else ""


SALES = {"attainment", "gaps", "contributors", "regions", "trend", "forecast", "shortfall", "probability", "why_risk", "demand",
         "compare_period", "pipeline", "conversion"}


def refine(q, intent, filters, key):
    """The measure alone picks a family of answers. The subject and the time asked about pick the one that fits."""
    s, why, named = _subject(q), bool(re.search(r"\bwhy\b", q, re.I)), bool(filters.dealer or re.search(r"\bd\d{3,5}\b", q, re.I))
    ahead, dealers = bool(AHEAD.search(q)), bool(re.search(r"\b(dealers?|dealerships?|who|who's)\b", q, re.I))
    if re.search(r"\b(factors?|drivers?|driv\w+|contribut\w+|reasons?|explain\w*|behind)\b", q, re.I) and re.search(
            r"\b(predicted|projected|forecast\w*|expected|model\w*)\b.*\b(shortfall|risk|miss\w*|gap)\b|\brisk score\b", q, re.I) and (
            named or THIS_DEALER.search(q)):
        return "drivers"
    if re.search(r"\b(highlighted|flagged|on the (priority|review) (list|card)|priority review|prioriti[sz]ed)\b", q, re.I):
        return "priority"
    if sum(bool(re.search(w, q, re.I)) for w in (r"\b(inventory|stock)\b", r"\b(pipeline|quotes?|opportunit\w+)\b",
                                                  r"\b(growth|parts|service|customers?)\b")) >= 2 and (named or THIS_DEALER.search(q)):
        return "dealer_options"
    if re.search(r"\b(perform\w*|done|doing|did|sold|sales|attainment)\b.*\b(target|plan)\b", q, re.I) and AHEAD.search(q) and re.search(
            r"\band\b", q, re.I):
        return "dealer_summary"
    if intent == "demand" and re.search(r"\b(enough|stock|inventory|on hand|cover)\b", q, re.I):
        return "stock_cover"
    if intent == "wholesale" and s in ("dealer", "territory"):
        return "top_dealers" if s == "dealer" else "regions"
    if re.search(r"\b(inventory|stock|ageing|aging)\b", q, re.I) and (intent == "trend" or re.search(r"\bgetting\b|\bover time\b", q, re.I)):
        return "stock_trend"
    if intent in ("trend", "compare_period") and s in ("dealer", "territory") and not named:
        return "movers"
    if intent == "inventory":
        return {"family": "stock_family", "territory": "stock_area", "place": "stock_area", "dealer": "stock_dealer"}.get(s, intent)
    if intent not in SALES:
        return intent
    if why and not named and intent in ("why_risk", "gaps") and re.search(
            r"\b(these|those|they|the|our|my|so many|some|are) (\w+ )?dealers\b|\bthey\b", q, re.I):
        return "gaps_why"
    if intent in ("pipeline", "conversion"):
        if s in ("territory", "dealer"):
            return "area_pipeline"
        return "pipeline_value" if intent == "pipeline" and re.search(r"\b(dollars?|value|worth|big|much|money)\b|\$", q, re.I) else intent
    if s == "customer":
        return "customers"  # sales figures are not held by customer, so a sales answer would be about something else
    if intent == "shortfall" and not named:
        if s == "territory":
            return "area_forecast"
        if s != "dealer" or re.search(r"\b(total|how many|make up|driv\w+)\b", q, re.I):
            return "shortfall_total"
    if ahead and not (why and intent == "why_risk"):
        if s == "family":
            return "demand"
        if re.search(r"\b(than|below|above|under|over|higher|lower|up|down|versus|vs|against|compare\w*|with)\b.*", q, re.I) and \
                RECENT.search(q) and intent in ("forecast", "trend", "compare_period", "attainment", "gaps"):
            return "versus_recent"
        if s in ("territory", "place"):
            return "area_forecast"
        if dealers and not named and intent in ("gaps", "forecast", "attainment", "probability") and (
                UNDER.search(q) or intent == "probability"):
            return "shortfall_total" if re.search(r"\bhow many\b", q, re.I) else \
                "probability" if re.search(r"\b(likely|chance|probab\w+|risk\w*)\b", q, re.I) else "shortfall"
        if intent in ("gaps", "attainment", "why_risk", "contributors"):
            return "forecast"
        return intent
    if intent == "probability" and s == "territory":
        return "area_forecast"
    if intent in ("gaps", "attainment", "contributors", "regions"):
        if s == "family":
            return "product_sales"
        if s == "territory":
            return "regions"
        if dealers and not named and not why:
            if UNDER.search(q) and not re.search(r"\b(fewest|least|sold|lowest sales)\b", q, re.I):
                return "gaps"
            if re.search(r"\b(sold|sells?|selling|sales|revenue|best|top|biggest|largest)\b", q, re.I) and not re.search(
                    r"\bcontribut\w*|\btarget\b|\bplan\b|\bresult\b", q, re.I):
                return "top_dealers"
            if OVER.search(q):
                return "contributors"
        if intent == "gaps" and not why and (named or s != "dealer" and not dealers and (
                COMPANY.search(q) or key not in ("gaps", "map") and not re.search(r"\b(that|this) gap\b", q, re.I))):
            return "place_gap" if s == "place" else "attainment"
    return intent


def _understood(q, known):
    """False when a loosely matched question holds a content word that nothing here recognises."""
    plain = re.sub(r"\b(D\d+|T\d\d|20\d\d)\b", " ", q)
    return not [w for w in re.findall(r"[a-z]{4,}", plain.lower()) if not EVERYDAY.fullmatch(w) and w not in known]


EVERYDAY = re.compile(
    r"(what|whats|were|where|when|which|have|hows|does|doing|done|much|many|this|that|these|those|with|from|than|them|they|their|there|"
    r"then|been|being|about|against|versus|over|above|below|under|behind|into|also|just|please|show|tell|give|gave|want|know|need|like|"
    r"look\w*|make|made|making|more|most|less|least|well|good|great|badly|better|best|worse|worst|really|right|still|even|some|such|only|"
    r"quick|quickly|summar\w+|overview|headline\w*|number\w*|figure\w*|result\w*|total|overall|whole|entire|company|business|things|"
    r"sale|sales|sell|sells|sold|selling|revenue\w*|retail|wholesale|target\w*|plan|planned|goal\w*|budget\w*|quota\w*|attain\w*|"
    r"hit|hitting|meet|meeting|reach\w*|beat|beating|miss|missed|missing|exceed\w*|track|perform\w*|percent\w*|dollar\w*|money|"
    r"dealer\w*|territor\w*|region\w*|area\w*|month\w*|quarter\w*|year\w*|period\w*|week\w*|january|february|march|april|june|"
    r"july|august|september|october|november|december|explain\w*|chart|current\w*|recent\w*|latest|last|happen\w*|going|compare\w*|"
    r"think|should|could|would|will|here|everyone|team|status|update|picture|far|actual\w*|achiev\w*|three|units?|machines?|"
    r"equipment|came|come|time|level|high|higher|highest|low|lower|lowest|today|selected|selection|same|each|every|between|"
    r"inventor\w*|stock\w*|overstock\w*|aged|ageing|aging|oldest|older|hand|unsold|sitting|long|concentrat\w*|held|hold\w*|carr\w+|"
    r"attention|need\w*|manage\w*|days|review\w*|movi?e?\w*|slow\w*|first|forecast\w*|predict\w*|project\w*|expect\w*|outlook|next|coming|"
    r"available|likely|future|provisional|cover\w*|result|increas\w*|decreas\w*|grow\w*|grew|rise\w*|rising|rose|fall\w*|fell|drop\w*|"
    r"declin\w*|improv\w*|worsen\w*|chang\w*|trend\w*|down|famil\w*|product\w*|line|lines|type|types|model|models|tied|lots?|"
    r"around|still|left|short|ahead|shortfall\w*|earlier|before|after|since|during|through|until|seem\w*|start\w*|rank\w*|"
    r"bottom|strong\w*|weak\w*|large\w*|small\w*|fewest|brand|mean\w*|call\w*|season\w*|reason\w*|sort|kind|tell|late\w*|"
    r"requir\w*|display\w*|list\w*|suggest\w*|advis\w*|leadership|enough|furthest|farthest|fastest|slowest|break|broken|down|split|three|four|five|seven|eight|ten|twenty|ship\w*|deliver\w*|gets?|got|receiv\w+|close|closer|boss|manager|report|brief|executive|board|tools?|implements?|country|market|markets|network|places?|many|compar\w*|others?|dealership\w*|leading|share|portion|part|parts|main|biggest|ones|thing|yes|okay|hello|thanks|thank|morning|there's|anything|"
    r"everything|something|much|approach\w*|head\w*|pace|rate|momentum|normal|usual\w*|average|typical\w*)")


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


def resolve(question, filters, dashboard, key, load, *, focus="", page="", turns=(), scope_changed=False, label=None):
    """Read one question. The order of reference is: named in the question, clicked, filtered, then earlier turns."""
    q = " ".join(question.split())
    options = dashboard["options"]
    last = turns[-1] if turns else None
    topic = TOPICS.get(key) or PAGES.get(page) or (TOPICS.get(last.chart) if last and last.chart else None) or "sales"
    plan = Plan(refine(q, _find_intent(q), filters, key), filters, key, topic, question=q)

    def stop(result):
        plan.reply = result
        return plan

    refused = _refuse(q, plan.intent, dashboard)
    if refused:
        return stop(refused)
    refers = bool(REFERS.search(q) or BARE.match(q) or WHAT_ABOUT.match(q))
    if last and last.action and not scope_changed and not re.search(r"\b[dDtT]\d{2,5}\b", q) and (
            WHY_ACTION.search(q) or BARE.match(q) and last.intent in ("action", "action_why")):
        # The question is about the recommendation just made. It is recomputed, and checked to be the same one.
        plan.intent, plan.action, plan.remembered = "action_why", last.action, True
    pair = len(set(re.findall(r"\b[dDtT]\d{2,5}\b", q))) + sum(
        bool(re.search(rf"\b{re.escape(n)}\b", q, re.I)) for n in territory_names(dashboard).values()) > 1
    if not BARE.match(q) and not pair and not (refers and (last or key or focus)) and not _clear(q, plan.intent, dashboard):
        # Not understood well enough to answer. A model may name the intent from the closed list; it supplies nothing else.
        guess = plan.intent
        held = ", ".join([*map(family_words, dashboard["options"]["family"]), *territory_names(dashboard).values(),
                          *dashboard["options"]["territory"]])
        plan.intent = (label(q, MEANINGS | {"unsupported": f"a product, place, person or measure not held here. Held products and "
                                                           f"territories: {held}"}) if label else "") or ""
        if plan.intent not in MEANINGS:
            if guess or not refers:
                return stop(reply("I am not sure what you want to see." if guess else "I can answer questions about sales, targets, "
                                  "forecasts, dealer risk, stock, customers and public market documents.",
                                  overview(filters, dashboard)))
            plan.intent = ""
        refused = _refuse(q, plan.intent, dashboard)
        if refused:
            return stop(refused)
    if (BARE.match(q) or not plan.intent) and plan.intent != "action_why":
        plan.remembered = True
        follows = bool(BARE.match(q) or WHAT_ABOUT.match(q) or REFERS.search(q))
        if key and (CHART.search(q) or BARE.match(q) and last and last.chart != key):
            plan.intent = DEFAULT_INTENT.get(key, "attainment" if topic == "sales" else topic)  # the chart, not the last answer
        elif last and follows:
            follow = {"probability": "why_risk", "shortfall": "why_risk", "forecast": "why_risk" if last.used.dealer else
                      "shortfall", "attainment": "contributors", "compare_period": "contributors", "trend": "contributors",
                      "action": "why_risk", "investigate": "why_risk", "priority": "why_risk"}
            plan.intent = follow.get(last.intent, last.intent) if BARE.match(q) else last.intent
        elif key and follows:
            plan.intent = DEFAULT_INTENT.get(key, "attainment" if topic == "sales" else topic)
        elif filters.dealer and BARE.match(q):
            plan.intent = "why_risk"
        elif BARE.match(q):
            return stop(reply("What would you like explained?", overview(filters, dashboard)))
    if plan.intent == "documents":
        return plan
    if plan.intent == "customers":
        return stop(reply("Sales are not shown by customer. Which customer list do you want?", [
            "Which customers are replacement candidates?", "Which inactive customers can we win back?",
            "Which customers have parts and service potential?"]))

    # 1. Scope named in the question.
    named = [d.upper() for d in dict.fromkeys(re.findall(r"\b[dD]\d{3,5}\b", q))]
    areas = [t.upper() for t in dict.fromkeys(re.findall(r"\b[tT]\d{2}\b", q))]
    areas += [t for t, name in territory_names(dashboard).items() if t not in areas
              and re.search(rf"\b{re.escape(name)}\b", q, re.I)]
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
    plan.areas = tuple(areas)
    if len(areas) > 1:
        plan.intent = "area_forecast" if AHEAD.search(q) else "regions"
    if areas and plan.intent != "regions":
        home = filters.territory or (_territory_of(load, filters, filters.dealer) if filters.dealer else "")
        if home and home != areas[0]:
            return stop(reply(f"You asked about {areas[0]}, but the dashboard is filtered to {filters.dealer or home}. Change the "
                              "filter first."))
        if not filters.dealer:
            plan.filters = filters.model_copy(update={"territory": areas[0]})
    if plan.intent not in ("ptx", "growth", "replacement", "scenario"):
        text = words(q.lower())
        family = next((f for f in sorted(options["family"], key=len, reverse=True) if re.search(
            rf"\b{re.escape(words(f))}s?\b", text)), "") or next((f for f, other in SYNONYMS.items() if f in options["family"]
                                                                  and re.search(rf"\b(?:{other})\b", text)), "")
        several = [f for f in options["family"] if words(f).endswith("tractor")]
        if not family and not filters.family and several and (m := re.search(r"\btractors?\b", q, re.I)):
            # a group of families is never answered with the total of everything
            return stop(reply("Which tractors do you mean?", [q[:m.start()] + family_words(f) + q[m.end():] for f in several]))
        if family and filters.family and family != filters.family:
            return stop(reply(f"You asked about {family_words(family)}, but the dashboard is filtered to "
                              f"{family_words(filters.family)}. Change the product filter first."))
        if family:
            plan.filters = plan.filters.model_copy(update={"family": family})

    # 2. The click, then 3. the filters, then 4. the earlier turn.
    explicit = bool(named or areas)
    whole = bool(EVERYONE.search(q)) or (plan.intent == "attainment" and bool(re.search(r"\b(we|our|us)\b", q, re.I)))
    said = bool(re.search(r"\b(this|that|the same) (dealer|dealership)\b", q, re.I))
    pronoun = bool(THIS_DEALER.search(q)) and not re.search(r"\bdealers\b|\b(does|did|will|would) it take\b|\bis it (likely|possible|true)\b",
                                                           q, re.I)
    if plan.intent == "why_risk" and areas and not named:
        plan.intent = "gaps"
    one_dealer = plan.intent in ABOUT_ONE_DEALER or said or pronoun and plan.intent in (USES_RISKS | {"gaps", "inventory", "trades"})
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
    if refers and not explicit and not whole and not (plan.filters.territory or plan.dealer) and plan.intent not in ("regions", "documents"):
        # "that gap" or "this territory" after a territory answer, or on the territory chart: the one furthest behind
        area = last.area if last and not scope_changed else ""
        if not area and key == "regions" and (THIS_TERRITORY.search(q) or plan.intent in ("gaps", "gaps_why", "contributors")):
            table = [t for t in by_territory(rows(dashboard, "dealers")) if t["retail_attainment"] is not None]
            area = min(table, key=lambda t: t["retail_attainment"])["territory_id"] if table else ""
        if area:
            plan.filters, plan.remembered = plan.filters.model_copy(update={"territory": area}), True
            if plan.intent in ("gaps_why", "attainment") or plan.intent == "gaps" and not re.search(r"\bdealers?\b", q, re.I):
                plan.intent = "gaps"
    other = re.search(r"\b(another|other|different|a second)\b.*\b(territor\w*|regions?|areas?)\b", q, re.I)
    if other and not explicit:
        now = plan.filters.territory or (last.used.territory if last else "") or (last.area if last else "")
        names = territory_names(dashboard)
        again = next((t.question for t in reversed(turns) if t.question and not BARE.match(t.question)),
                     "How are sales against target?").rstrip("?. ")
        again = re.sub(r"\b(in|for) (the )?(\w+ ){0,2}(territory|region)\b|\bT\d\d\b", "", again).strip()
        ranked = re.search(r"\b(which|best|worst|rank\w*|top|lowest|highest)\b.*\b(territor\w*|regions?)\b", again, re.I)
        ask = (lambda n: f"How did {n} perform against target?") if ranked else (lambda n: f"{again} in {n}?")
        return stop(reply("Which territory do you mean?", [ask(names.get(t, t)) for t in options["territory"] if t != now][:4]))
    if THIS_TERRITORY.search(q) and not (plan.filters.territory or plan.dealer):
        return stop(reply("Which territory do you mean?", [re.sub(THIS_TERRITORY, t, q) for t in options["territory"]]))

    # One dealer is needed and several fit: ask. For an action, start with the largest projected shortfall and say so.
    if pronoun and not said and not plan.dealer and plan.intent not in ABOUT_ONE_DEALER:
        one_dealer = False  # "it" with nothing before it is the selection on screen, not an unnamed dealer
        if plan.intent == "attainment" and not (last or key or plan.filters.territory):
            return stop(reply("Do you mean the whole company, a territory or a dealer?", [
                "How is the whole company doing against target?", "Which territory is furthest behind target?",
                "Which dealers are furthest behind target?"]))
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
            wording = {"why_risk": "Why is {} at risk?", "action": "What action should management consider for {}?",
                       "drivers": "What pushes {}'s risk up?", "attainment": "How is {} doing against target?",
                       "gaps": "How is {} doing against target?"}.get(
                plan.intent, "What is the forecast for {}?")
            return stop(reply("Which dealer do you mean?", [wording.format(d) for d in picks]))
        else:
            return stop(reply("Which dealer do you mean? Name one, or choose it in the filters."))
    if plan.dealer and plan.intent not in ("regions", "compare_dealers"):
        plan.filters = plan.filters.model_copy(update={"dealer": plan.dealer})

    # Dates: a period the answer does not cover is named, never replaced by the one on screen.
    ahead = window(dashboard)
    forward = plan.intent in USES_RISKS | {"demand", "allocation", "scenario", "stock_cover"}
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
    shown_quarter = filters.months == 3 and not filters.through  # the window on screen is the latest three complete months
    relative = RELATIVE.search(re.sub(r"\b(the )?(last|past|latest) quarter\b", "", q, flags=re.I) if shown_quarter else q)
    if (relative or recent) and plan.intent not in ("compare_period", "versus_recent", "priority", "movers"):
        return stop(reply(f"The dashboard shows {span(*period(dashboard))}. Change the period filter, or ask for a comparison.",
                          ["How does this compare with the previous period?"]))
    if not plan.intent:
        return stop(reply("I can answer questions about sales, targets, forecasts, dealer risk, stock, customers and public "
                          "market documents.", overview(filters, dashboard)))
    return plan


# What each answer covers, for a model that may pick one label when the rules are unsure.
MEANINGS = {
    "attainment": "sales result against target for the company, a territory or a dealer",
    "regions": "comparing or ranking territories by past sales or target",
    "top_dealers": "dealers with the highest or lowest sales", "gaps": "dealers below target in the past period",
    "contributors": "dealers that added most above target", "product_sales": "past sales by product family",
    "compare_period": "change against an earlier period", "forecast": "expected sales for the next three months",
    "versus_recent": "forecast compared with recent sales or a year earlier",
    "area_forecast": "forecast or projected shortfall by territory", "shortfall": "dealers with the largest projected shortfall in dollars",
    "shortfall_total": "total projected shortfall and who makes it up", "probability": "dealers most likely to miss target",
    "drivers": "what raises one dealer's estimated risk", "priority": "which dealer to review or contact first",
    "reliability": "how accurate or limited the forecasts are", "demand": "unit demand forecast by product",
    "inventory": "stock level and aged stock", "stock_family": "stock or aged stock by product",
    "stock_area": "where stock or aged stock is held", "stock_dealer": "dealers with most stock, aged stock or overstock",
    "trades": "moving stock between dealers", "allocation": "wholesale allocation short or over by dealer",
    "growth": "customers or opportunities to pursue", "parts": "parts and service potential", "ptx": "precision upgrade candidates",
    "replacement": "customers likely to replace equipment", "winback": "customers who stopped buying",
    "pipeline": "open quotes by stage", "pipeline_value": "dollar value of open quotes", "conversion": "win rate",
    "deal_time": "time needed to win a deal", "quote_odds": "open quotes most likely to be won",
    "stock_cover": "stock on hand against forecast demand", "dealer_summary": "one result against target and its forecast",
    "dealer_options": "stock, quote and customer options for one dealer", "monthly": "sales month by month", "movers": "dealers or territories whose sales grew or fell most", "wholesale": "shipments to dealers, also against retail sales",
    "action": "recommended action for a dealer", "documents": "public filings and farm economy reports",
}


def _clear(q, intent, dashboard):
    if not intent or intent not in LOOSE:
        return bool(intent)
    held = " ".join([*territory_names(dashboard).values(), *map(words, dashboard["options"]["family"]),
                     "tractor harvester forage baler seeder compact utility horsepower"]).lower()
    return _understood(q, {w for name in held.split() for w in (name, name + "s")})


def overview(filters, dashboard):
    out = [f"How is {filters.dealer} doing against target?" if filters.dealer else "How is the whole company doing against target?"
           if not (filters.territory or filters.family) else "How are sales against target?"]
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
    area: str = ""  # the one territory it points at
    options: tuple = ()  # follow-up questions that fit this answer better than the general ones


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


def whole_units(d, plan):
    if len(plan.months) == 1:
        return None
    people = rows(d, "dealers")
    return sum(r.get("retail_units") or 0 for r in people) if people and all(r.get("retail_units") is not None for r in people) else None


def _attainment(plan, d, load):
    k = (rows(d, "kpis") or [{}])[0]
    start, end = period(d)
    if len(plan.months) == 1:  # one month of the period
        k = next((r for r in rows(d, "sales") if (_day(r["period_start"]).year, _day(r["period_start"]).month) == plan.months[0]), {})
        start, end = (k["period_start"], k["period_end"]) if k else (start, end)
    a, where = k.get("retail_attainment"), place(plan.filters, d)
    if a is None or not k.get("target_retail_usd"):
        return reply(f"There is no sales target for {where} in {span(start, end)}, so attainment cannot be stated.")
    stated = [float(v) for v in re.findall(r"(?<!above )(?<!below )(?<!over )(?<!under )(?<!than )(?<![\d.])(\d+(?:\.\d+)?)\s*%", plan.question)]
    if any(abs(v - a * 100) > 0.051 for v in stated):
        return reply(f"The current selection shows {pct(a)}, not {stated[0]:g}%. It covers {where}, {span(start, end)}. Check the "
                     "filters.")
    sales, target = k["retail_revenue_usd"], k["target_retail_usd"]
    gap = sales - target
    if re.search(r"\bhow many\b|\bunits\b", plan.question, re.I) and whole_units(d, plan) is not None:
        n = whole_units(d, plan)
        return Fact(f"{n:,} units were sold to customers in {span(start, end)}, {where}, for {usd(sales)}. That is {pct(a)} of the sales target.",
                    f"Retail units {n}, retail sales {money(sales)}, {start} to {end}, {where}.", ("dealers",), [{**k, "retail_units": n}],
                    "Retail units", plan.filters.dealer)
    side = "above" if gap >= 0 else "below"
    far = bool(re.search(r"\bhow (far|much)\b|\bgap\b|\b(above|below|behind|off|under|over|beat|miss\w*|hit\w*)\b", plan.question, re.I))
    total = bool(re.search(r"\b(total|how much)\b.*\b(revenue|sales|sold|sell)\b|\b(revenue|sales)\b.*\btotal\b", plan.question, re.I))
    brief = (f"{usd(sales)} in retail sales, {pct(a)} of target. " if total else f"{usd(abs(gap))} {side} target, or {pct(a)} of it. "
             if far else f"{pct(a)} of target. ") + (
        f"Retail sales were {usd(sales)} against a target of {usd(target)} for {span(start, end)}, {where}. ")
    ranked, people = _surplus(rows(d, "dealers")), rows(d, "dealers")
    whole = len(plan.months) != 1
    if whole and len(ranked) > 1:
        up, down = [r for r in ranked if r["versus_target_usd"] >= 0], [r for r in ranked if r["versus_target_usd"] < 0]
        brief += (f"{len(up)} of {len(ranked)} dealers met their target and added {usd(sum(r['versus_target_usd'] for r in up))}; "
                  f"{len(down)} fell short by {usd(-sum(r['versus_target_usd'] for r in down))}.")
    elif not far:
        brief += f"That is {usd(abs(gap))} {side} target."
    exact = (f"Retail sales {money(sales)} divided by target {money(target)} = {pct(a)} attainment, {start} to {end}, {where}. "
             f"The difference is {money(gap)}. This explains the arithmetic, not the cause.")
    return Fact(brief, exact, ("kpis", "dealers") if whole and people else ("sales",), [{**k, "period_start": str(start),
                "period_end": str(end)}], "Retail sales against target", plan.filters.dealer)


def _wholesale(plan, d, load):
    k = (rows(d, "kpis") or [{}])[0]
    if k.get("wholesale_revenue_usd") is None:
        return reply("Wholesale shipments are not available for this selection.")
    where = place(plan.filters, d)
    if re.search(r"\bretail\b|\bsell\w*\b|\bsold\b|\bsales\b(?!.*\btarget\b)", plan.question, re.I) and k.get("retail_revenue_usd"):
        a, b = k["wholesale_revenue_usd"], k["retail_revenue_usd"]
        return Fact(f"{usd(a)} was shipped to dealers and {usd(b)} was sold to customers in {span(*period(d))}, {where}. Shipments were "
                    f"{usd(abs(a - b))} {'lower' if a < b else 'higher'} than retail sales, or {pct(a / b)} of them. The target applies to "
                    "retail sales only.",
                    f"Wholesale shipments {money(a)} against retail sales {money(b)}, {d['period']}, {where}: a difference of "
                    f"{money(a - b)}. This is arithmetic, not a cause.", ("kpis",), [k], "Wholesale against retail", plan.filters.dealer)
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
    named = plan.areas
    table = sorted((t for t in by_territory(rows(d, "dealers")) if t["retail_attainment"] is not None
                    and (not named or t["territory_id"] in named)), key=lambda t: -t["retail_attainment"])
    if not table:
        return reply(f"No territory has a sales target for {span(*period(d))}.")
    best, worst = table[0], table[-1]
    if SHIPPED.search(plan.question):
        for t in table:
            t["wholesale_revenue_usd"] = sum(r["wholesale_revenue_usd"] or 0 for r in rows(d, "dealers") if r["territory_id"] == t["territory_id"])
        table.sort(key=lambda t: t["wholesale_revenue_usd"] if UNDER.search(plan.question) else -t["wholesale_revenue_usd"])
        return Fact(f"{usd(table[0]['wholesale_revenue_usd'])} was shipped to dealers in {table[0]['territory_id']} in {span(*period(d))}, the "
                    f"{'least' if UNDER.search(plan.question) else 'most'} of {len(table)} territories. Next: "
                    + listed(f"{t['territory_id']} ({usd(t['wholesale_revenue_usd'])})" for t in table[1:3]) + ".",
                    "Wholesale shipments by territory: " + "; ".join(f"{t['territory_id']} {money(t['wholesale_revenue_usd'])}" for t in table)
                    + ".", ("dealers",), table, "Wholesale shipments by territory", area=table[0]["territory_id"])
    by_sales = bool(re.search(r"\b(by|most|highest|largest|biggest|least|lowest) (retail )?(sales|revenue)\b|\b(sold|sells?) (the )?(most|least)\b",
                              plan.question, re.I))
    if by_sales:
        table.sort(key=lambda t: -t["retail_revenue_usd"])
        best, worst = table[0], table[-1]
    if UNDER.search(plan.question):
        best, worst = worst, best
    if by_sales:
        order = table if best is table[0] else table[::-1]
        return Fact(f"{usd(best['retail_revenue_usd'])} is the {'highest' if best is table[0] else 'lowest'} in sales, from "
                    f"{best['territory_id']} in {span(*period(d))}. Then "
                    + listed(f"{t['territory_id']} ({usd(t['retail_revenue_usd'])})" for t in order[1:]) + ".",
                    f"Retail sales by territory, {d['period']}: " + "; ".join(
                        f"{t['territory_id']} {money(t['retail_revenue_usd'])}" for t in table) + ".", ("dealers",), table,
                    "Retail sales by territory", area=best["territory_id"])
    text = lambda t: (f"{t['territory_id']} {'reached' if t['retail_attainment'] >= 1 else 'finished at'} "
                      f"{pct(t['retail_attainment'])} of target")
    brief = (f"{text(best)} in {span(*period(d))}, with sales of {usd(best['retail_revenue_usd'])}. "
             f"{worst['territory_id']} was {'lowest' if worst is table[-1] else 'highest'} at {pct(worst['retail_attainment'])}. "
             f"The comparison covers {len(table)} territories{', ' + family_words(plan.filters.family) if plan.filters.family else ''}.")
    exact = f"Retail sales against target by territory, {d['period']}: " + "; ".join(
        f"{t['territory_id']} {money(t['retail_revenue_usd'])} of {money(t['target_retail_usd'])} = {pct(t['retail_attainment'])}"
        for t in table) + ". Territory figures are sums over their dealers."
    return Fact(brief, exact, ("dealers",), table, "Retail sales by territory", area=best["territory_id"])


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
        against = bool(r.get("target_usd")) and bool(re.search(r"\btarget\b|\bplan\b|\bnumbers?\b|\bmiss\b", plan.question, re.I))
        low, high = r.get("forecast_low_80_usd"), r.get("forecast_high_80_usd")
        exact = f"Provisional revenue for {who}, {start} to {end}: {money(r['forecast_revenue_usd'])}."
        if r.get("target_usd"):
            gap = r["target_usd"] - r["forecast_revenue_usd"]
            if against:
                brief = (f"{usd(abs(gap))} {'below' if gap > 0 else 'above'} target is the forecast for {who} in {span(start, end)}: "
                         f"{usd(r['forecast_revenue_usd'])} against {usd(r['target_usd'])}. ")
            else:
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
    if re.search(r"\bhow many dealers\b|\bcover\w*\b", plan.question, re.I):
        left = scope_count - len(ready)
        brief = (f"{count[0].upper() + count[1:]} in {where} are covered, for {span(start, end)}. "
                 + (f"{left} have no usable forecast. " if left else "") + f"Together they are forecast to sell {usd(total)}.")
    elif complete and target and re.search(r"\btarget\b|\bplan\b|\bnumbers?\b|\bmiss\b", plan.question, re.I):
        brief = (f"{usd(abs(target - total))} {'below' if total < target else 'above'} target is the forecast for {span(start, end)}, {where}: "
                 f"{usd(total)} against {usd(target)}, or {pct(total / target)}. It is the sum of the forecasts for {count}.")
    else:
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


def _next_in_rank(ranked, measure):
    more = [r for r in ranked[1:3] if r.get(measure)]
    show = (lambda r: chance(r[measure])) if measure == "risk_probability" else (lambda r: usd(r[measure]))
    return f" Next: " + listed(f"{r['dealer_id']} ({show(r)})" for r in more) + f"." if more else ""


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
        brief = rank_brief(r, measure, len(ranked), where, warnings(d, "risks")) + _next_in_rank(ranked, measure)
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
    sold = sum(r.get("units_sold_trailing_3m") or 0 for r in stock)
    if re.search(r"\bhow long\b|\boldest\b|\bhow old\b", plan.question, re.I):
        longest = sorted((r for r in stock if r.get("avg_days_in_stock") and r["units_on_hand"]), key=lambda r: -r["avg_days_in_stock"])[:3]
        if longest:
            r = longest[0]
            return Fact(f"{r['avg_days_in_stock']:,.0f} days is the longest average time in stock, for {r['units_on_hand']} "
                        f"{'unit' if r['units_on_hand'] == 1 else 'units'} of {family_words(r['product_family'])} at {r['dealer_id']} on {day(on)}, {where}. Next: "
                        + listed(f"{x['dealer_id']} {family_words(x['product_family'])} ({x['avg_days_in_stock']:,.0f} days)" for x in longest[1:])
                        + f". {old:,} of {total:,} units are over 180 days. The age of single units is not held.",
                        f"Longest average days in stock on {on}, {where}: " + "; ".join(
                            f"{x['dealer_id']} {x['product_family']} {x['avg_days_in_stock']} days, {x['units_on_hand']} units" for x in longest) + ".",
                        ("inventory",), longest, "Days in stock", r["dealer_id"], limitations=warnings(d, "inventory"))
    if re.search(r"\btoo (many|much)\b|\boverstock", plan.question, re.I) and sold:
        brief = (f"{total:,} units were in stock on {day(on)}, {where}, which is {total / (sold / 3):,.1f} months at the pace of the last three "
                 f"months ({sold:,} sold). {old:,} of them ({old / total:.1%}) had been there for more than 180 days. No target stock level is "
                 "held, so this does not say how many is too many.")
    elif not AGED.search(plan.question) and re.search(r"\bhow (many|much)\b", plan.question, re.I):
        brief = (f"{total:,} units were in stock on {day(on)}, {where}. {old:,} of them ({old / total:.1%}) had been there for more than 180 "
                 "days.")
    elif len(level) > 3:
        brief += f" {len(level)} dealer and product lines tie at {top[0]['aged_units']} aged units; the oldest are shown."
    exact = (f"Stock snapshot {on}, {where}: {total} units on hand, {old} aged over 180 days, in {len(per)} dealers. Most aged: "
             + "; ".join(f"{r['dealer_id']} {r['product_family']} {r['aged_units']} aged of {r['units_on_hand']}, average "
                         f"{r['avg_days_in_stock']} days" for r in ranked[:5]) + ". Stock age does not establish a cause.")
    if re.search(r"\bwhy\b", plan.question, re.I):
        brief += " This shows where the aged stock is, not why it aged."
    single = top[0]["dealer_id"] if len(per) == 1 or len(level) == 1 else ""
    return Fact(brief, exact, ("inventory",), ranked[:5], "Aged stock", single, tuple(dict.fromkeys(r["dealer_id"] for r in top)),
                limitations=warnings(d, "inventory"))


def _place_gap(plan, d, load):
    """Where sales fell short: the territory furthest behind in dollars, then the dealers."""
    table = sorted(by_territory(rows(d, "dealers")), key=lambda t: t["retail_revenue_usd"] - t["target_retail_usd"])
    if len(table) < 2 or not table[0]["target_retail_usd"] or table[0]["retail_revenue_usd"] >= table[0]["target_retail_usd"]:
        return _gaps(plan, d, load)
    t, dealers = table[0], _gaps(Plan("gaps", plan.filters), d, load)
    brief = (f"{usd(t['target_retail_usd'] - t['retail_revenue_usd'])} below target in {t['territory_id']}, the largest territory gap in "
             f"{span(*period(d))}. It reached {pct(t['retail_attainment'])} of target. ")
    if isinstance(dealers, Fact):
        brief += "The largest dealer gaps were " + listed(
            f"{r['dealer_id']} in {r['territory_id']} ({usd(-r['versus_target_usd'])})" for r in dealers.records) + "."
        return Fact(brief, dealers.answer, ("dealers",), [t, *dealers.records], "Gap to target", "", dealers.candidates,
                    area=t["territory_id"])
    return Fact(brief, brief, ("dealers",), [t], "Gap to target", area=t["territory_id"])


def _gaps_why(plan, d, load):
    """What the rows show about the dealers below target as a group. The cause is not in the data, and the answer says so."""
    ranked = [r for r in reversed(_surplus(rows(d, "dealers"))) if r["versus_target_usd"] < 0]
    if len(ranked) < 2:
        return _gaps(plan, d, load)
    where, total = place(plan.filters, d), -sum(r["versus_target_usd"] for r in ranked)
    people, top = len(_surplus(rows(d, "dealers"))), ranked[:3]
    few = ranked[:5]
    areas = {}
    for r in ranked:
        areas[r["territory_id"]] = areas.get(r["territory_id"], 0) - r["versus_target_usd"]
    area = max(areas, key=areas.get)
    again = [r for r in rows(d, "risks") if r["dealer_id"] in {x["dealer_id"] for x in ranked} and (r.get("projected_shortfall_usd") or 0) > 0]
    brief = (f"{len(ranked)} of {people} dealers finished {usd(total)} below target in {span(*period(d))}, {where}. The {len(few)} largest "
             f"gaps make up {pct(-sum(r['versus_target_usd'] for r in few) / total)} of that"
             + (f", and {area} holds the most ({usd(areas[area])}). " if len(areas) > 1 else ". ")
             + (f"{len(again)} of them are also forecast to fall short next. " if again else "")
             + "The data shows where the gap is, not why. Open one dealer to see more.")
    exact = (f"Observed gaps to target, {d['period']}, {where}: {money(total)} over {len(ranked)} dealers, before offsets by dealers above "
             "target. By territory: " + "; ".join(f"{k} {money(v)}" for k, v in sorted(areas.items(), key=lambda x: -x[1])) + ". Largest: "
             + "; ".join(f"{r['dealer_id']} {money(-r['versus_target_usd'])}" for r in few) + ". This is arithmetic, not a cause.")
    return Fact(brief, exact, ("dealers", "risks") if again else ("dealers",), few, "Gap to target", "", tuple(r["dealer_id"] for r in top),
                options=tuple(f"Why is {r['dealer_id']} behind target?" for r in top) if rows(d, "risks") else ())


SHIPPED = re.compile(r"\b(ship\w*|wholesale|deliver\w*)\b", re.I)


def _top_dealers(plan, d, load):
    units = bool(re.search(r"\b(units?|machines?|tractors?|combines?)\b", plan.question, re.I)) and not plan.filters.family
    column = "retail_units" if units else "wholesale_revenue_usd" if SHIPPED.search(plan.question) else "retail_attainment" if re.search(
        r"\battainment\b|\bof (their |its )?target\b|\bpercent", plan.question, re.I) else "retail_revenue_usd"
    n = next((v for w, v in (("three", 3), ("four", 4), ("five", 5), ("ten", 10)) if re.search(rf"\b({w}|{v})\b", plan.question, re.I)), 3)
    ranked = sorted((r for r in rows(d, "dealers") if r.get(column) is not None), key=lambda r: (-r[column], r["dealer_id"]))
    low = bool(UNDER.search(plan.question))
    ranked = ranked[::-1] if low else ranked
    if not ranked:
        return reply(f"No dealer sales are available for {place(plan.filters, d)}.")
    show = (lambda r: f"{r[column]:,.0f} units") if units else (lambda r: pct(r[column])) if column == "retail_attainment" else (
        lambda r: usd(r[column]))
    sales = column in ("retail_revenue_usd", "retail_units")
    line = lambda r: f"{r['dealer_id']} ({show(r)}" + (f", {pct(r['retail_attainment'])} of target)" if sales and r.get("retail_attainment") is not None
                                                     else ")")
    r, where = ranked[0], place(plan.filters, d)
    brief = (f"{show(r)} is the {'lowest' if low else 'highest'} in {'shipments received' if column.startswith('wholesale') else 'attainment' if column == 'retail_attainment' else 'sales'}, from {r['dealer_id']} ({r['territory_id']}) in "
             f"{span(*period(d))}, {where}." + (f" That is {pct(r['retail_attainment'])} of its target." if sales and r.get("retail_attainment") is not None
                                               else "") + (f" Next: {listed(line(x) for x in ranked[1:n])}." if len(ranked) > 1 else ""))
    exact = f"Dealers by retail {'units' if units else 'sales'}, {d['period']}, {where}: " + "; ".join(
        f"{i}. {x['dealer_id']} {x[column] if units else money(x[column])}" for i, x in enumerate(ranked[:5], 1)) + "."
    return Fact(brief, exact, ("dealers",), ranked[:5], "Retail units" if units else "Retail sales", r["dealer_id"])


def _each(load, filters, name, values):
    """One dashboard per value. The service has no such breakdown, so each is read with its own filter."""
    with ThreadPoolExecutor(3) as pool:
        return list(zip(values, pool.map(lambda v: load(filters.model_copy(update={name: v})), values)))


def _product_sales(plan, d, load):
    if plan.filters.family:
        return _attainment(plan, d, load)
    table = []
    for family, one in _each(load, plan.filters, "family", d["options"]["family"]):
        k = (rows(one, "kpis") or [{}])[0]
        if k.get("retail_revenue_usd"):
            table.append({"product_family": family, "retail_revenue_usd": k["retail_revenue_usd"], "retail_attainment": k.get("retail_attainment"),
                          "retail_units": sum(r.get("retail_units") or 0 for r in rows(one, "dealers"))})
    if not table:
        return reply(f"Sales by product are not available for {place(plan.filters, d)}.")
    units = bool(re.search(r"\bunits?\b|\bhow many\b", plan.question, re.I))
    column = "retail_units" if units else "retail_revenue_usd"
    if re.search(r"\b(target|plan|attainment|behind|ahead)\b", plan.question, re.I) and all(x["retail_attainment"] for x in table):
        table.sort(key=lambda x: x["retail_attainment"] if UNDER.search(plan.question) else -x["retail_attainment"])
        r = table[0]
        return Fact(f"{cap(family_words(r['product_family']))} are {'furthest behind' if UNDER.search(plan.question) else 'furthest ahead of'} "
                    f"target, at {pct(r['retail_attainment'])} with {usd(r['retail_revenue_usd'])} in {span(*period(d))}, {place(plan.filters, d)}. "
                    "Next: " + listed(f"{family_words(x['product_family'])} ({pct(x['retail_attainment'])})" for x in table[1:3]) + ".",
                    "Retail attainment by product family: " + "; ".join(f"{x['product_family']} {pct(x['retail_attainment'])}" for x in table) + ".",
                    ("kpis",), table, "Attainment by product")
    table.sort(key=lambda r: r[column] if UNDER.search(plan.question) else -r[column])
    show = (lambda r: f"{r['retail_units']:,} units") if units else (lambda r: usd(r["retail_revenue_usd"]))
    r, total = table[0], sum(x[column] for x in table)
    brief = (f"{cap(family_words(r['product_family']))} sold the {'least' if UNDER.search(plan.question) else 'most'}: {show(r)} in "
             f"{span(*period(d))}, {place(plan.filters, d)}, or {pct(r[column] / total)} of the total. "
             + (f"Next: " + listed(f"{family_words(x['product_family'])} ({show(x)})" for x in table[1:3]) + f"." if len(table) > 1 else ""))
    exact = f"Retail sales by product family, {d['period']}, {place(plan.filters, d)}: " + "; ".join(
        f"{x['product_family']} {money(x['retail_revenue_usd'])}, {x['retail_units']} units" for x in table) + "."
    return Fact(brief, exact, ("kpis",), table, "Retail sales by product")


def _versus_recent(plan, d, load):
    ahead = _forecast(Plan("forecast", plan.filters), d, load)
    if not isinstance(ahead, Fact):
        return ahead
    r = ahead.records[0]
    start, end, value, where = r["window_start"], r["window_end"], r["forecast_revenue_usd"], place(plan.filters, d)
    sold = {(_day(m["period_start"]).year, _day(m["period_start"]).month): m["retail_revenue_usd"] for m in rows(d, "history")
            if m.get("is_complete", True) and m.get("retail_revenue_usd") is not None}
    year = [(y - 1, m) for y, m in sorted(_months_between(start, end))]
    recent = sorted(sold)[-3:]
    if len(recent) < 3:
        return reply(f"Recent monthly sales for {where} are not available, so the forecast cannot be compared.")
    total = lambda months: sum(sold[m] for m in months)
    text = lambda months: span(date(*months[0], 1), date(*months[-1], 1))
    now = total(recent)
    move = lambda b: f"{abs(value / b - 1):.1%} {'above' if value >= b else 'below'}"
    brief = (f"{move(now)} recent sales. The forecast is {usd(value)} for {span(start, end)}, {where}, against {usd(now)} sold in "
             f"{text(recent)}. ")
    exact = f"Provisional forecast {money(value)}, {start} to {end}, {where}. Sold in {text(recent)}: {money(now)} ({value / now - 1:+.2%})."
    if all(m in sold for m in year) and total(year):
        then = total(year)
        brief += (f"It is {move(then)} the same months a year earlier ({usd(then)}), which is the fairer comparison because sales are seasonal.")
        exact += f" Sold in {text(year)}: {money(then)} ({value / then - 1:+.2%})."
    return Fact(brief, exact, ("risks", "history"), [{**r, "recent_sales_usd": round(now, 2), **(
        {"year_earlier_sales_usd": round(total(year), 2)} if all(m in sold for m in year) else {})}], "Forecast against recent sales",
        plan.filters.dealer, forecast=True, limitations=ahead.limitations)


def _area_forecast(plan, d, load):
    if plan.filters.family:
        return reply("Revenue is forecast for whole dealers, not by product. Clear the product filter.")
    if plan.filters.territory or plan.filters.dealer:
        return reply(f"Only {place(plan.filters, d)} is selected. Clear the territory and dealer filters to compare territories.")
    table = {}
    for r in rows(d, "risks"):
        if r.get("forecast_revenue_usd") is not None and r.get("target_usd") and (not plan.areas or r["territory_id"] in plan.areas):
            t = table.setdefault(r["territory_id"], {"territory_id": r["territory_id"], "forecast_revenue_usd": 0.0, "target_usd": 0.0,
                                                     "dealers": 0, "window_start": r["window_start"], "window_end": r["window_end"]})
            t["forecast_revenue_usd"] += r["forecast_revenue_usd"]
            t["target_usd"] += r["target_usd"]
            t["dealers"] += 1
    if not table:
        return reply("No forecast with a target is available by territory.")
    gap = lambda t: t["target_usd"] - t["forecast_revenue_usd"]
    good = OVER.search(plan.question) and not re.search(r"\b(miss\w*|short\w*|behind|below|risk\w*|gap)\b", plan.question, re.I)
    ranked = sorted(table.values(), key=lambda t: gap(t) if good else -gap(t))
    say = lambda t: f"{usd(abs(gap(t)))} {'below' if gap(t) > 0 else 'above'} target"
    r = ranked[0]
    brief = (f"{say(r)} is forecast for {r['territory_id']} in {span(r['window_start'], r['window_end'])}, the {'best' if good else 'largest gap'} "
             f"of {len(ranked)} territories. Its dealers are forecast to sell {usd(r['forecast_revenue_usd'])}, or "
             f"{pct(r['forecast_revenue_usd'] / r['target_usd'])} of target. " + (
                 f"Next: " + listed(f"{t['territory_id']} ({say(t)})" for t in ranked[1:3]) + f"." if len(ranked) > 1 else ""))
    exact = "Sums of provisional dealer forecasts against target: " + "; ".join(
        f"{t['territory_id']} {money(t['forecast_revenue_usd'])} of {money(t['target_usd'])}" for t in ranked) + ". No range is given for a sum."
    return Fact(brief, exact, ("risks",), ranked, "Forecast against target by territory", area=r["territory_id"], forecast=True,
                limitations=warnings(d, "risks"))


def _shortfall_total(plan, d, load):
    if plan.filters.family:
        return reply("Dealer risk is estimated for the whole dealer, not by product. Clear the product filter.")
    table, where = [r for r in rows(d, "risks") if r.get("projected_shortfall_usd") is not None], place(plan.filters, d)
    short = sorted((r for r in table if r["projected_shortfall_usd"] > 0), key=lambda r: -r["projected_shortfall_usd"])
    if plan.filters.dealer or len(table) == 1:
        return _forecast(Plan("forecast", plan.filters, question="against target"), d, load)
    if not short:
        return reply(f"The model projects no shortfall for any dealer in {where}.")
    total, few, areas = sum(r["projected_shortfall_usd"] for r in short), short[:5], {}
    for r in short:
        areas[r["territory_id"]] = areas.get(r["territory_id"], 0) + r["projected_shortfall_usd"]
    by_area = sorted(areas.items(), key=lambda x: -x[1])
    count = f"{len(short)} of {len(table)} dealers"
    brief = (f"{count} are forecast to miss target, by {usd(total)} together" if re.search(r"\bhow many\b", plan.question, re.I) else
             f"{usd(total)} is the projected shortfall, from {count}") + f", in {span(short[0]['window_start'], short[0]['window_end'])}, {where}. "
    brief += (f"The largest five, " + listed(f"{r['dealer_id']} ({usd(r['projected_shortfall_usd'])})" for r in few) + f", make up "
              f"{pct(sum(r['projected_shortfall_usd'] for r in few) / total)}. " if len(short) > 5 else
              f"It comes from " + listed(f"{r['dealer_id']} ({usd(r['projected_shortfall_usd'])})" for r in few) + f". ")
    if len(by_area) > 1:
        brief += listed(f"{k} ({pct(v / total)})" for k, v in by_area[:2]) + f" hold the largest shares. "
    if plan.filters.territory and re.search(r"\b(share|portion|percent\w*|how much of|part of)\b", plan.question, re.I):
        everyone = sum(r.get("projected_shortfall_usd") or 0 for r in rows(load(plan.filters.model_copy(update={"territory": ""})), "risks"))
        if everyone:
            brief = (f"{pct(total / everyone)} of the projected shortfall is in {where}: {usd(total)} of {usd(everyone)} for all territories, in "
                     f"{span(short[0]['window_start'], short[0]['window_end'])}. " + brief.split(". ", 1)[1])
    brief += "This shows where it comes from, not why."
    exact = (f"Sum of projected shortfalls, {where}: {money(total)} over {count}, before offsets by dealers forecast above target. By "
             "territory: " + "; ".join(f"{k} {money(v)}" for k, v in by_area) + ". Largest: "
             + "; ".join(f"{r['dealer_id']} {money(r['projected_shortfall_usd'])}" for r in few) + ".")
    return Fact(brief, exact, ("risks",), few, "Projected shortfall", "", tuple(r["dealer_id"] for r in few[:3]), forecast=True,
                limitations=warnings(d, "risks"))


def _drivers(plan, d, load):
    table, risk = [r for r in rows(d, "drivers") if r.get("rank") and r.get("contribution_logodds")], rows(d, "risks")
    who = place(plan.filters, d)
    if plan.filters.family or not table:
        return reply(f"The model's reasons are not available for {who}." + (" Clear the product filter." if plan.filters.family else ""))
    name = lambda r: FEATURES.get(r["feature"], words(r["feature"]))
    up = sorted((r for r in table if r["contribution_logodds"] > 0), key=lambda r: -r["contribution_logodds"])
    down = sorted((r for r in table if r["contribution_logodds"] < 0), key=lambda r: r["contribution_logodds"])
    p = risk[0] if risk else {}
    brief = (f"{chance(p['risk_probability'])} chance of missing target for {who} in {span(p['window_start'], p['window_end'])}. "
             if p.get("risk_probability") is not None else f"For {who}: ")
    brief += f"The estimate is raised most by {listed(name(r) for r in up[:3])}" if up else "Nothing in the model raises the estimate"
    brief += (f", and lowered by {listed(name(r) for r in down[:2])}. " if down else ". ") + "This is what the model weighs, not a cause."
    exact = (f"Model weights for {who}, on the log-odds scale: " + "; ".join(f"{r['feature']} {r['contribution_logodds']:+.2f}" for r in table)
             + ". They describe the model on synthetic data and are not causes.")
    return Fact(brief, exact, ("drivers", "risks"), table, "What raises the estimated risk", plan.filters.dealer, forecast=True,
                limitations=warnings(d, "drivers"))


def _priority(plan, d, load):
    table, money_of = rows(d, "priorities"), {}
    if plan.filters.family:
        return reply("The review list covers whole dealers, not products. Clear the product filter.")
    ranked = sorted((r for r in table if r.get("rank")), key=lambda r: r["rank"])
    if not ranked:
        return reply(f"No review list is available for {place(plan.filters, d)}.")
    if plan.filters.dealer or len(ranked) == 1:
        return _priority_one(plan, d, load, ranked[0])
    home = {r["dealer_id"]: r["territory_id"] for r in rows(d, "dealers")}
    money_of = {r["dealer_id"]: r.get("projected_shortfall_usd") or 0 for r in ranked}
    top = ranked[:3]
    first = top[0]["dealer_id"]
    brief = (f"{first}{' (' + home[first] + ')' if home.get(first) else ''} comes first on the review list for {place(plan.filters, d)}, with a "
             f"projected shortfall of {usd(money_of[first])}. Then " + listed(f"{r['dealer_id']} ({usd(money_of[r['dealer_id']])})" for r in top[1:]) + f". "
             "The list follows the model's provisional risk score, not dollar order. A person decides what happens next.")
    exact = "Review list, in order: " + "; ".join(
        f"{r['rank']}. {r['dealer_id']} {r.get('gate_status', '')}, projected shortfall {money(money_of[r['dealer_id']])}" for r in ranked[:5]
    ) + ". Ranked by queue status, then the provisional expected-shortfall score, which is not validated money."
    return Fact(brief, exact, ("priorities",), ranked[:5], "Review priority", first, tuple(r["dealer_id"] for r in top), forecast=True,
                limitations=warnings(d, "priorities"))


def _priority_one(plan, d, load, r):
    """Why one dealer is on the review list: its place, then the measured result and the forecast behind it."""
    wide = load(plan.filters.model_copy(update={"dealer": "", "territory": ""}))
    order = sorted((x for x in rows(wide, "priorities") if x.get("rank")), key=lambda x: x["rank"])
    rank = next((i for i, x in enumerate(order, 1) if x["dealer_id"] == r["dealer_id"]), None)
    perf = (rows(d, "dealers") or [{}])[0]
    risk = (rows(d, "risks") or [{}])[0]
    who = place(plan.filters, d)
    brief = (f"{who} is {'number ' + str(rank) + ' of ' + str(len(order)) + ' on' if rank else 'on'} the review list" + (
        ", ready for a manager's review" if r.get("gate_status") == "actionable" else "") + ". ")
    if risk.get("projected_shortfall_usd"):
        brief += (f"The model forecasts {usd(risk['forecast_revenue_usd'])} against a {usd(risk['target_usd'])} target for "
                  f"{span(risk['window_start'], risk['window_end'])}, a projected shortfall of {usd(risk['projected_shortfall_usd'])} with a "
                  f"{chance(risk['risk_probability'])} chance of missing. ")
    if perf.get("retail_attainment") is not None:
        brief += f"Measured: it sold {pct(perf['retail_attainment'])} of target in {span(perf['period_start'], perf['period_end'])}. "
    if r.get("review_reasons"):
        notes = [n.strip() for n in r["review_reasons"].split(";") if n.strip() and not n.strip().startswith("urgency")]
        if notes:
            brief += f"Also noted: {'; '.join(notes)}. "
    brief += "The list orders dealers by a provisional risk score; a person decides what happens."
    exact = (f"Review list rank {rank} of {len(order)}, status {r.get('gate_status')}, provisional score {r.get('expected_shortfall_score')}; "
             f"projected shortfall {money(risk.get('projected_shortfall_usd'))}; observed attainment {perf.get('retail_attainment')}.")
    return Fact(brief, exact, ("priorities", "risks", "dealers"), [r], "Review priority", r["dealer_id"], forecast=True,
                limitations=warnings(d, "priorities"))


def _dealer_summary(plan, d, load):
    """A two-part question: the measured result, then the forecast. Neither part is dropped."""
    past = _attainment(Plan("attainment", plan.filters, question="against target"), d, load)
    ahead = _forecast(Plan("forecast", plan.filters, question="against target"), d, load)
    parts = [x for x in (past, ahead) if isinstance(x, Fact)]
    if not parts:
        return past
    head = "Measured: " + parts[0].brief if isinstance(past, Fact) else past["brief"]
    tail = (" Forecast (provisional): " + ahead.brief) if isinstance(ahead, Fact) else " " + ahead["brief"]
    return Fact(head + tail, " ".join(x.answer for x in parts), ("dealers", "risks"), [r for x in parts for r in x.records],
                "Sales against target and forecast", plan.filters.dealer, forecast=isinstance(ahead, Fact),
                limitations=[w for x in parts for w in x.limitations])


def _dealer_options(plan, d, load):
    """Stock, open quotes and customer potential for one dealer, read from its own rows. Possibilities, not results."""
    who, out, recs = place(plan.filters, d), [], []
    stock = [r for r in rows(d, "inventory") if r.get("units_on_hand") is not None]
    if stock:
        old = aged(stock)
        on = sum(r["units_on_hand"] for r in stock)
        out.append(f"Stock: {sum(r['aged_units'] or 0 for r in stock)} of {on} units are over 180 days old"
                   + (f", most in {family_words(old[0]['product_family'])} ({old[0]['aged_units']})" if old else "")
                   + "; aged units could be offered to other dealers.")
        recs += old[:3]
    value, count = _crm(d, "open_quoted_value_usd"), _crm(d, "open_opportunities")
    if value:
        hot = sorted((r for r in rows(d, "conversion") if r.get("probability") is not None and r.get("applicability") != "material_ood"),
                     key=lambda r: -r["probability"])
        out.append(f"Pipeline: {sum(count.values()):,} open quotes worth {usd(sum(value.values()))}"
                   + (f"; the likeliest to close is {hot[0]['opportunity_id']} ({pct(hot[0]['probability'])}, {usd(hot[0]['quoted_value_usd'])})"
                      if hot else "") + ".")
    growth = [r for r in rows(d, "growth") if r.get("expected_value_usd")]
    if growth:
        out.append(f"Growth: {len(growth)} customers with parts and service potential, worth {usd(sum(r['expected_value_usd'] for r in growth))} "
                   "in gross potential.")
    if not out:
        return reply(f"No stock, quote or customer rows are available for {who}.")
    gap = (rows(d, "risks") or [{}])[0].get("projected_shortfall_usd")
    brief = (f"For {who}" + (f", against a projected shortfall of {usd(gap)}" if gap else "") + ": " + " ".join(out)
             + " Quote and customer values are gross potential, not expected revenue.")
    return Fact(brief, brief, ("inventory", "crm", "growth"), recs, "Improvement options", plan.filters.dealer,
                limitations=warnings(d, "growth", "crm"))


def _reliability(plan, d, load):
    """Recorded test results of the served model and the flags on today's rows. Nothing here is estimated."""
    m, notes = d.get("_model") or {}, " ".join(warnings(d, "risks"))
    flags = {k: re.search(rf"{k}: (\d+) of (\d+) rows have inputs unlike", notes) for k in ("revenue forecast", "risk probability")}
    if not m:
        return reply("The forecasts are provisional, and no test record is loaded for them here.")
    brief = (f"Treat them as a guide. In past tests the 80% range held the actual result for {pct(m['coverage'])} of {m['rows']:,} "
             f"three-month dealer forecasts, and the average error was {pct(m['error'])} of sales. That applies to single dealers, not to a total. ")
    odd = [f"{f.group(1)} of {f.group(2)} for {label}" for k, label in (("revenue forecast", "revenue"), ("risk probability", "the chance of missing target"))
           if (f := flags[k])]
    brief += f"Some dealers have unusual inputs and need a check first: {listed(odd)}. " if odd else ""
    brief += "The data is synthetic, so this says nothing about real-market accuracy."
    exact = (f"Source: the record of model {m['id']} ({m['file']}). Test period {m['period']}: nominal 80% interval coverage "
             f"{m['coverage']:.2%}, weighted absolute error {m['error']:.2%}, {m['rows']} dealer windows, compared with {m['naive']:.2%} for last "
             "year's sales carried forward. The test period had been inspected before, so it is not fresh evidence. The forecasts are provisional.")
    return Fact(brief, exact, ("risks",), [m], "Forecast reliability", forecast=True, limitations=warnings(d, "risks"))


def _stock_by(d, load, plan, group, name):
    """Stock ranked by product, territory or dealer. Aged units unless the question asks about all stock."""
    stock, where = [r for r in rows(d, "inventory") if r.get("units_on_hand") is not None], place(plan.filters, d)
    if not stock:
        return reply(f"No stock record is available for {where}.")
    q, table = plan.question, {}
    for r in stock:
        t = table.setdefault(group(r), {name: group(r), "aged_units": 0, "units_on_hand": 0, "sold": 0})
        t["aged_units"] += r["aged_units"] or 0
        t["units_on_hand"] += r["units_on_hand"]
        t["sold"] += r.get("units_sold_trailing_3m") or 0
    old, on = bool(AGED.search(q)) or plan.key == "aging" and not re.search(r"\ball stock\b", q, re.I), stock[0]["snapshot_date"]
    over = bool(re.search(r"\boverstock\w*|\btoo much\b", q, re.I))
    column, total = "aged_units" if old else "units_on_hand", 0
    rank = (lambda t: t["units_on_hand"] / t["sold"] if t["sold"] else -1) if over else (lambda t: t[column])
    ranked = sorted(table.values(), key=lambda t: (rank(t) if re.search(r"\b(least|lowest|fewest)\b", q, re.I) else -rank(t), str(t[name])))
    return stock, where, ranked, old, over, on, sum(t[column] for t in ranked)


def _stock_rank(plan, d, load, group, name, say, about):
    made = _stock_by(d, load, plan, group, name)
    if isinstance(made, dict):
        return made
    stock, where, ranked, old, over, on, total = made
    least = bool(re.search(r"\b(least|lowest|fewest)\b", plan.question, re.I))
    what, column = ("aged units" if old else "units in stock"), "aged_units" if old else "units_on_hand"
    r, top = ranked[0], ranked[:3]
    if over:
        pace = lambda t: f"{t['units_on_hand']} units, {t['units_on_hand'] / (t['sold'] / 3):,.0f} months at its recent sales pace"
        top = [t for t in top if t["sold"]]
        if not top:
            return reply(f"Recent unit sales are not available for {where}, so overstock cannot be judged.")
        brief = (f"{say(top[0][name])} holds the most stock for its sales: {pace(top[0])}, on {day(on)}, {where}. "
                 + (f"Next: " + listed(f"{say(t[name])} ({pace(t)})" for t in top[1:]) + f". " if len(top) > 1 else "")
                 + "This uses the last three months of sales, not a forecast.")
    elif not total:
        return Fact(f"No aged stock in {where} on {day(on)}.", f"0 units aged over 180 days on {on}, {where}.", ("inventory",), [], "Aged stock")
    else:
        brief = (f"{say(r[name])} {'have' if name == 'product_family' else 'has'} the {'fewest' if least else 'most'} {what}: {r[column]:,} of "
                 f"{total:,} ({pct(r[column] / total)}) on {day(on)}, {where}. "
                 + (f"Next: " + listed(f"{say(t[name])} ({t[column]:,})" for t in ranked[1:3]) + f". " if len(ranked) > 1 else ""))
        if about:
            inside = {}
            for x in stock:
                if x["product_family" if name == "product_family" else "dealer_id"] and group(x) == r[name]:
                    inside[x["dealer_id"]] = inside.get(x["dealer_id"], 0) + (x[column] or 0)
            most = sorted(((k, v) for k, v in inside.items() if v), key=lambda x: (-x[1], x[0]))[:3]
            if len(most) > 1:
                brief += ("The dealers holding most of them are " if name == "product_family" else "Its dealers with the most are ") + f"" + listed(f"{k} ({v})" for k, v in most) + f". "
        brief = brief[0].upper() + brief[1:] + ("Aged means over 180 days in stock." if old else "")
    exact = f"Stock snapshot {on}, {where}: " + "; ".join(
        f"{t[name]} {t['aged_units']} aged of {t['units_on_hand']}" for t in ranked[:8]) + ". Stock age does not establish a cause."
    return Fact(brief.strip(), exact, ("inventory",), ranked[:8], "Aged stock" if old else "Stock", r[name] if name == "dealer_id" else "",
                area=r[name] if name == "territory_id" else "", limitations=warnings(d, "inventory"))


def _stock_family(plan, d, load):
    if plan.filters.family:
        return _inventory(plan, d, load)
    return _stock_rank(plan, d, load, lambda r: r["product_family"], "product_family", family_words, True)


def _stock_area(plan, d, load):
    if plan.filters.territory or plan.filters.dealer:  # one territory: the dealers or products inside it
        return (_stock_dealer if not plan.filters.dealer else _stock_family)(plan, d, load)
    home = {r["dealer_id"]: r["territory_id"] for r in rows(d, "dealers")}
    return _stock_rank(plan, d, load, lambda r: r.get("territory_id") or home.get(r["dealer_id"], "an unlisted territory"), "territory_id",
                       lambda v: v, True)


def _stock_dealer(plan, d, load):
    if plan.filters.dealer:
        return _inventory(plan, d, load)
    return _stock_rank(plan, d, load, lambda r: r["dealer_id"], "dealer_id", lambda v: v, False)


def _stock_trend(plan, d, load):
    now = _inventory(Plan("inventory", plan.filters, question="how many"), d, load)
    if not isinstance(now, Fact):
        return now
    return Fact("Only the latest stock snapshot is loaded, so I cannot say whether stock is getting older. " + now.brief, now.answer, now.feeds,
                now.records, now.metric, limitations=now.limitations)


def _monthly(plan, d, load):
    months = [r for r in rows(d, "sales") if r.get("retail_revenue_usd") is not None]
    if not months:
        return reply(f"Monthly sales are not available for {place(plan.filters, d)}.")
    item = lambda r: f"{span(r['period_start'], r['period_start'])} {usd(r['retail_revenue_usd'])}" + (
        f" ({pct(r['retail_attainment'])} of target)" if r.get("retail_attainment") is not None else "")
    return Fact(f"Retail sales by month, {place(plan.filters, d)}: {listed(item(r) for r in months)}.",
                "Monthly retail sales: " + "; ".join(f"{r['period_start']} {money(r['retail_revenue_usd'])}" for r in months) + ".", ("sales",), months,
                "Retail sales by month", plan.filters.dealer)


def _quote_odds(plan, d, load):
    table = [r for r in rows(d, "conversion") if r.get("probability") is not None and r.get("applicability") != "material_ood"]
    if not table:
        return reply(f"No usable estimate of winning a quote is available for {place(plan.filters, d)}.")
    table.sort(key=lambda r: -r["probability"])
    r = table[0]
    item = lambda r: f"{r['opportunity_id']} at {r['dealer_id']} ({pct(r['probability'])}, {usd(r['quoted_value_usd'])})"
    return Fact(f"{pct(r['probability'])} is the highest estimated chance of winning within three months, for {r['opportunity_id']} at "
                f"{r['dealer_id']}: {words(r['product_family'])} quoted at {usd(r['quoted_value_usd'])}, now in {r['stage']}. Next: "
                f"{listed(item(x) for x in table[1:3])}. This is a likelihood, not a commitment, and not the effect of a call.",
                "Estimated chance of winning within 3 months: " + "; ".join(item(x) for x in table[:5]) + ".", ("conversion",), table[:5],
                "Chance of winning a quote", r["dealer_id"], forecast=True, limitations=warnings(d, "conversion"))


def _stock_cover(plan, d, load):
    if plan.filters.dealer:
        return reply("Demand is forecast by territory and product, not for one dealer. Clear the dealer filter.")
    need = [r for r in rows(d, "demand") if (not plan.filters.family or r["product_family"] == plan.filters.family)
            and (not plan.filters.territory or r["territory_id"] == plan.filters.territory) and r.get("forecast_units") is not None]
    stock = [r for r in rows(d, "inventory") if r.get("units_on_hand") is not None]
    if not need or not stock:
        return reply(f"Stock or forecast demand is not available for {place(plan.filters, d)}.")
    months = sorted({str(r["month"])[:10] for r in need})
    want, have = sum(r["forecast_units"] for r in need), sum(r["units_on_hand"] for r in stock)
    where = place(plan.filters, d)
    return Fact(f"{have:,} units were in stock on {day(stock[0]['snapshot_date'])} against {want:,.0f} forecast to sell in "
                f"{span(months[0], months[-1])}, {where}: about {have / want:.1f} times expected demand. The forecast is provisional and has no "
                "range here; units on order are not included.",
                f"Units on hand {have}; provisional retail unit demand {want:.1f} for {months[0]} to {months[-1]}, {where}.",
                ("inventory", "demand"), [{"units_on_hand": have, "forecast_units": round(want, 1)}], "Stock against demand", forecast=True,
                limitations=warnings(d, "demand"))


def _movers(plan, d, load):
    before = load(shifted(plan.filters, d, 12))
    then = {r["dealer_id"]: r["retail_revenue_usd"] or 0 for r in rows(before, "dealers")}
    level = "territory_id" if _subject(plan.question) == "territory" else "dealer_id"
    now, old = {}, {}
    for r in rows(d, "dealers"):
        now[r[level]] = now.get(r[level], 0) + (r["retail_revenue_usd"] or 0)
        old[r[level]] = old.get(r[level], 0) + then.get(r["dealer_id"], 0)
    table = sorted(({level: k, "change_usd": round(now[k] - old[k], 2), "before_usd": old[k], "now_usd": now[k]} for k in now if old[k]),
                   key=lambda r: r["change_usd"] if UNDER.search(plan.question) or re.search(r"\bworse\w*|declin\w*|drop\w*|fall\w*",
                                                                                           plan.question, re.I) else -r["change_usd"])
    if not table:
        return reply(f"Sales a year earlier are not available for {place(plan.filters, d)}.")
    item = lambda r: f"{r[level]} ({'+' if r['change_usd'] >= 0 else '-'}{usd(abs(r['change_usd']))})"
    r = table[0]
    up = r["change_usd"] >= 0
    return Fact(f"{usd(abs(r['change_usd']))} {'more' if up else 'less'} in sales at {r[level]} in {span(*period(d))} than in {span(*period(before))}, "
                f"the largest {'increase' if up else 'decrease'} in {place(plan.filters, d)}: {usd(r['now_usd'])} against {usd(r['before_usd'])}. "
                + (f"Next: {listed(item(x) for x in same)}. " if (same := [x for x in table[1:3] if (x["change_usd"] >= 0) == up]) else "")
                + "The same months a year earlier are compared, because sales are seasonal.",
                "Retail sales change against a year earlier: " + "; ".join(f"{x[level]} {money(x['change_usd'])}" for x in table[:5]) + ".",
                ("dealers",), table[:5], "Change in sales", r[level] if level == "dealer_id" else "", area=r[level] if level != "dealer_id" else "")


def _crm(d, metric):
    return {r["stage"]: r["value"] for r in rows(d, "crm") if r["metric"] == metric and r.get("value") is not None}


def _pipeline_value(plan, d, load):
    value, count, where = _crm(d, "open_quoted_value_usd"), _crm(d, "open_opportunities"), place(plan.filters, d)
    if not value:
        return reply(f"The value of open quotes is not available for {where}.")
    total = sum(value.values())
    stage = next((s for s in value if re.search(rf"\b(in|at) (the )?{s}\b(?!s)|\b{s} stage\b", plan.question, re.I)), "")
    if stage:
        return Fact(f"{usd(value[stage])} is quoted in {count.get(stage, 0):,} opportunities at the {stage} stage, {where}, at {day(d['date'])}. "
                    f"All open quotes come to {usd(total)}. This is the full quoted value, not expected revenue.",
                    f"Open quoted value at {stage}: {money(value[stage])} of {money(total)}, {d['date']}, {where}.", ("crm",),
                    [r for r in rows(d, "crm") if r.get("stage") == stage], "Open quotes", plan.filters.dealer)
    brief = (f"{usd(total)} in open quotes at {day(d['date'])}, {where}, from {sum(count.values()):,} opportunities: "
             + listed(f"{usd(value[s])} at {s}" for s in ("lead", "quote", "negotiation") if s in value)
             + ". This is the full quoted value, not expected revenue.")
    return Fact(brief, f"Open quoted value, {d['date']}, {where}: {money(total)}. " + "; ".join(f"{k} {money(v)}" for k, v in value.items())
                + ". Gross potential, not expected revenue.", ("crm",), [r for r in rows(d, "crm") if r["metric"].startswith("open_")],
                "Open quotes", plan.filters.dealer)


def _area_pipeline(plan, d, load):
    if _subject(plan.question) == "dealer":
        return reply("Open quotes are not ranked by dealer here. Choose a dealer in the filters to see its quotes, or compare territories.",
                     ["Which territory has the largest pipeline?"])
    if plan.filters.territory or plan.filters.dealer:
        return reply(f"Only {place(plan.filters, d)} is selected. Clear the territory and dealer filters to compare territories.")
    win = bool(re.search(r"\b(win|won|conver\w+|close)\b", plan.question, re.I))
    table = []
    for area, one in _each(load, plan.filters, "territory", d["options"]["territory"]):
        v = _crm(one, "win_rate_closed_12m").get(None) if win else sum(_crm(one, "open_quoted_value_usd").values())
        if v:
            table.append({"territory_id": area, "win_rate" if win else "open_quoted_value_usd": v, "value": v})
    if not table:
        return reply("Quote figures are not available by territory.")
    table.sort(key=lambda r: r["value"] if UNDER.search(plan.question) else -r["value"])
    show, r = (pct if win else usd), table[0]
    low = "lowest" if UNDER.search(plan.question) else "highest"
    brief = (f"{show(r['value'])} is the {low} {'win rate over the last 12 months' if win else 'value of open quotes'}, in {r['territory_id']}. "
             f"Next: " + listed(f"{t['territory_id']} ({show(t['value'])})" for t in table[1:]) + f". "
             + ("It is an observed rate." if win else "This is the full quoted value, not expected revenue."))
    exact = ("Win rate" if win else "Open quoted value") + f" by territory at {d['date']}: " + "; ".join(
        f"{t['territory_id']} {t['value'] if win else money(t['value'])}" for t in table) + "."
    return Fact(brief, exact, ("crm",), table, "Win rate" if win else "Open quotes", area=r["territory_id"])


def _deal_time(plan, d, load):
    days = _crm(d, "median_days_to_win_12m").get(None)
    if days is None:
        return reply(f"The time to win a deal is not available for {place(plan.filters, d)}.")
    closed = _crm(d, "closed_12m").get(None)
    return Fact(f"{days:,.0f} days is the typical (median) time to win a deal, {place(plan.filters, d)}, over the last 12 months"
                + (f" ({closed:,.0f} opportunities closed, won or lost)" if closed else "") + ". Deals still open are not counted.",
                f"Median days to win, 12 months to {d['date']}, {place(plan.filters, d)}: {days}.", ("crm",),
                [r for r in rows(d, "crm") if not r.get("stage")], "Days to win", plan.filters.dealer)


LOCAL = {"place_gap": _place_gap, "gaps_why": _gaps_why, "top_dealers": _top_dealers, "product_sales": _product_sales,
         "versus_recent": _versus_recent, "area_forecast": _area_forecast, "shortfall_total": _shortfall_total, "drivers": _drivers,
         "priority": _priority, "reliability": _reliability, "stock_family": _stock_family, "stock_area": _stock_area,
         "stock_dealer": _stock_dealer, "pipeline_value": _pipeline_value, "quote_odds": _quote_odds, "dealer_summary": _dealer_summary, "dealer_options": _dealer_options, "stock_trend": _stock_trend, "monthly": _monthly, "stock_cover": _stock_cover, "movers": _movers, "area_pipeline": _area_pipeline, "deal_time": _deal_time,
         "attainment": _attainment, "wholesale": _wholesale, "contributors": _contributors, "gaps": _gaps, "regions": _regions,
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


LEVERS = (("ACT-04", r"\bincentives?\b"), ("ACT-05", r"\bfinanc\w+"), ("ACT-01", r"\b(transfer|trade|swap)\w*"), ("ACT-02", r"\ballocat\w+"),
          ("ACT-08", r"\bwin[- ]?back\b"), ("ACT-09", r"\b(aftermarket|service|parts)\b"), ("ACT-10", r"\b(change|lower|raise|reset) "
                                                                                                  r"(the |their |its )?targets?\b"))


def question_for(plan):
    """A complete question with its scope named, so nothing depends on text the agents have not seen."""
    d, i = plan.filters.dealer, plan.intent
    who = d or (f"territory {plan.filters.territory}" if plan.filters.territory else "all dealers")
    lever = next((a for a, w in LEVERS if re.search(w, plan.question, re.I)), "")
    if i == "action" and lever:
        return f"Is {lever} feasible for {d}?"
    if i == "action" and plan.topic == "inventory":
        return f"Are ACT-01 and ACT-02 feasible for {d}?"
    if i == "scenario":
        for word, digit in (("half an?", "0.5"), ("an?|one", "1"), ("two", "2"), ("three", "3"), ("four", "4"), ("five", "5"), ("ten", "10")):
            plan.question = re.sub(rf"\b(?:{word}) (?=(?:percentage )?points?\b|percent\b)", digit + " ", plan.question, flags=re.I)
        return plan.question if re.search(r"\bwhat[- ]if\b", plan.question, re.I) else re.sub(
            r"^.*?\bif\b", "What if", plan.question, count=1, flags=re.I)
    if i == "why_risk":
        return f"Why is {d} at risk of missing target?"
    if i == "action_why":  # the same full comparison of actions as the turn that recommended it
        return f"What action should management consider for {d}, which may miss its target?"
    if i == "action":
        return f"What action should management consider for {d}, which may miss its target?"
    if i == "trades":
        return f"Is ACT-01 feasible for {d}?" if d else f"Which dealers have trade candidates in {who}?"
    fixed = {"shortfall": f"Which dealers have the largest projected shortfall for {who}?",
             "probability": f"Which dealers have the highest miss risk for {who}?",
             "growth": f"What growth opportunities are there for {who}?", "winback": f"Show win-back candidates for {who}",
             "replacement": f"Show replacement candidates for {who}", "ptx": f"Show PTx cross-sell candidates for {who}",
             "inventory": f"Show ageing inventory by dealer for {who}",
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
        return (rank_brief(ranked[0], measure, counts[0] if counts else len(ranked), where, table.warnings)
                + _next_in_rank(ranked, measure), ranked[0]["dealer_id"],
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
                + (f"{cap(family_words(top))} are the largest part, at {families[top]:,.0f} units. " if len(families) > 1 else "")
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
        quiet = f"Customer {r['customer_id']} at {r['dealer_id']} has been quiet for {r['months_inactive']:.0f} months. " \
            if kind == "winback" and r.get("months_inactive") else "These customers have gone quiet for 12 months or more. " if kind == "winback" else ""
        who = "it" if "Customer" in quiet else f"customer {r['customer_id']} at {r['dealer_id']}"
        return (quiet + f"{pct(r['probability'])} is the estimated chance that {who} {event}. It is the "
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


# --- explaining a recommendation -------------------------------------------------------------------------------------

REVIEWED_ACTIONS = {"ACT-03", "ACT-10"}  # the actions the decision workflow can take to an approval
POLICY_LABEL = re.compile(r"\s*SYNTHETIC SAMPLE POLICY.*$", re.S)


def feasibility(rec):
    return {"status": rec.feasibility, "detail": {
        "verified": "Every prerequisite in the sample policy is met and no approval is open.",
        "conditional": f"Not yet possible: it still needs {approvals(rec.unresolved_approvals) or 'a missing prerequisite'}.",
        "infeasible": "The sample policy's prerequisites are not met."}[rec.feasibility]}


def _source(tool, kind):
    return f"{tool} · {kind} · synthetic data"


def explain(result, actions, where):
    """Why the recommendation was made, read only from the investigation's own typed results. None without one.

    Returns {"explanation", "issue", "impact"}: the explanation follows docs/CHAT_CONTRACT.md; "issue" is one line for
    the Decision Center; "impact" is the projected amount the action addresses or the source tool's benefit hypothesis.
    Nothing is estimated here: a value the results do not hold is left out or null."""
    rec = result.recommendation
    if not rec:
        return None
    res = result.results
    name = actions.get(rec.action_id, rec.action_id)
    title = f"{name} ({rec.action_id})" if name != rec.action_id else rec.action_id
    if rec.subject_ids[0] not in where:  # the dealer the recommendation is about, not the wider filter
        where = rec.subject_ids[0]
    perf = (_first(res, "get_dealer_performance") or [None])[0]
    p = (_first(res, "predict_dealer_risk") or [None])[0]
    usable = bool(p and p.get("risk_probability") is not None)
    table = _first(res, "action_assessment")
    row = next((r for r in table if r.get("action_id") == rec.action_id), None)
    trigger = POLICY_LABEL.sub("", rec.rationale).strip().rstrip(".")
    evidence, issue = [], []
    if perf and perf.get("retail_attainment") is not None:
        when = span(perf["period_start"], perf["period_end"])
        evidence.append({"label": f"Sales against target, {when}", "value": f"{pct(perf['retail_attainment'])} "
                         f"({usd(perf.get('retail_revenue_usd'))} of {usd(perf.get('target_retail_usd'))})",
                         "source": _source("get_dealer_performance", "observed")})
        issue.append(f"sold {pct(perf['retail_attainment'])} of target in {when}")
    if usable:
        ahead = span(p["window_start"], p["window_end"])
        evidence.append({"label": f"Chance of missing target, {ahead}", "value": chance(p["risk_probability"]),
                         "source": _source("predict_dealer_risk", "provisional model forecast")})
        if p.get("projected_shortfall_usd"):
            evidence.append({"label": f"Projected shortfall, {ahead}", "value": f"{usd(p['projected_shortfall_usd'])} "
                             f"({usd(p.get('forecast_revenue_usd'))} forecast against {usd(p.get('target_usd'))} target"
                             + (f"; 80% range {usd(p['forecast_low_80_usd'])} to {usd(p['forecast_high_80_usd'])})"
                                if p.get("forecast_low_80_usd") is not None and p.get("forecast_high_80_usd") is not None else ")"),
                             "source": _source("predict_dealer_risk", "provisional model forecast")})
            issue.insert(0, f"projected shortfall of {usd(p['projected_shortfall_usd'])} in {ahead}")
    stock = _first(res, "get_inventory_health")
    if stock:
        evidence.append({"label": f"Stock over 180 days old, {day(stock[0]['snapshot_date'])}",
                         "value": f"{sum(r.get('aged_units') or 0 for r in stock):,.0f} of "
                                  f"{sum(r.get('units_on_hand') or 0 for r in stock):,.0f} units",
                         "source": _source("get_inventory_health", "observed snapshot")})
    drivers = [r for r in _first(res, "explain_prediction") if r.get("rank")][:4]
    if drivers:
        up = [FEATURES.get(r["feature"], words(r["feature"])) for r in drivers if r["contribution_logodds"] > 0][:2]
        down = [FEATURES.get(r["feature"], words(r["feature"])) for r in drivers if r["contribution_logodds"] < 0][:2]
        evidence.append({"label": "What the model weighs most", "value": "; ".join(
            x for x in ((f"raised by {listed(up)}" if up else ""), (f"lowered by {listed(down)}" if down else "")) if x),
                         "source": _source("explain_prediction", "model attribution, not a cause")})
    if table:
        evidence.append({"label": "Playbook check", "value": f"{rec.action_id} {rec.feasibility}; {len(table)} actions checked",
                         "source": "evaluate_action · synthetic sample policy"})
    trades = _first(res, "find_trade_candidates") if rec.action_id == "ACT-01" else []
    if trades:
        evidence.append({"label": "Dealer trade candidates", "value": f"{len(trades)} units",
                         "source": _source("find_trade_candidates", "assumed distances and costs")})
    if not evidence:  # a result without the named tables: the cited records, as recorded
        cited = {e.evidence_id: e for e in result.evidence}
        for i in rec.evidence_ids[:6]:
            if (e := cited.get(i)) is not None and e.value is not None:
                evidence.append({"label": words(e.metric), "value": f"{e.value:,.4g} {e.unit or ''}".strip()
                                 if isinstance(e.value, (int, float)) else str(e.value),
                                 "source": f"{e.evidence_class} · {e.source_kind}"})
    first = bool(table) and table[0].get("action_id") == rec.action_id
    relevance = (row or {}).get("relevance") or ""
    why = (f"{title} " + (f"comes first of the {len(table)} playbook actions checked for {where}" if first else
                                           f"was chosen from the actions checked for {where}")
           + f": its feasibility is {rec.feasibility}" + (f" and it applies because {relevance}" if relevance else "")
           + (f". Policy check: {trigger}." if trigger else "."))
    potential = (row or {}).get("supported_potential_usd")
    exposure = (row or {}).get("projected_exposure_usd")
    if exposure is None and usable:
        exposure = p.get("projected_shortfall_usd")
    if potential:
        benefit = {"text": f"Up to {usd(potential)} estimated by the source tool. This is a hypothesis, not added revenue.",
                   "projected": True, "amount_usd": potential}
    elif exposure:
        benefit = {"text": f"No benefit amount is supported for this action. It addresses a projected shortfall of {usd(exposure)}, "
                           "which is exposure, not money the action recovers.", "projected": True, "amount_usd": None}
    else:
        benefit = None
    needed = [cap(APPROVALS.get(n, words(n))) for n in rec.unresolved_approvals]
    needed.append("A regional manager's decision in the Decision Center")
    limits = ["Synthetic data and a synthetic sample policy, not an official AGCO policy. Thresholds are assumptions."]
    for name_ in ("action_assessment", "explain_prediction", *(["find_trade_candidates"] if rec.action_id == "ACT-01" else [])):
        table_ = res.get(name_)
        for w in (table_.warnings if table_ else []):
            if w not in limits and re.search(r"\b(not|assumptions?|consent)\b", w):
                limits.append(cap(w) + ("" if w.endswith(".") else "."))
    limits.append("Nothing is executed. It stays a simulated proposal until a person decides.")
    return {"explanation": {"why": why, "evidence": evidence, "benefit": benefit,
                            "feasibility": feasibility(rec),
                            "approvals": needed, "limitations": limits[:6]},
            "issue": cap("; ".join(issue)) + "." if issue else f"{name} proposed for {where}.",
            "impact": {"amount_usd": potential or exposure or None, "label": "Projected",
                       "basis": "Benefit hypothesis from the source tool" if potential else
                       "Projected shortfall the action addresses, not money it recovers" if exposure else "Not available"}}


def explain_brief(explanation):
    """The answer to "why was this suggested?": the explanation in a few plain sentences."""
    e = explanation
    lines = [e["why"]]
    if e["evidence"]:
        lines.append("Evidence: " + "; ".join(f"{x['label']}: {x['value']}" for x in e["evidence"][:4]) + ".")
    if e["benefit"]:
        lines.append("Expected benefit: " + e["benefit"]["text"])
    lines.append(f"Feasibility: {e['feasibility']['detail']}")
    lines.append("Approvals needed: " + listed(a[0].lower() + a[1:] for a in e["approvals"]) + ".")
    lines.append("Limits: " + " ".join(e["limitations"][:2]))
    return " ".join(lines)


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
    if intent == "action" and plan.action and agents:
        out.append(("action_why", "Why was this suggested?"))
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
