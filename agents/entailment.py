"""Fail-closed sentence support check. No model is involved.

Every sentence of a generated answer must be supported by exactly one of:
1. a canonical statement: a deterministic playbook or signal sentence, or `statement(record)`;
2. one cited structured record: entity, period, modality, metric, unit, scale, sign and value all agree, and the
   sentence uses no word outside the closed vocabulary of that record;
3. one sentence of one cited passage: its words are taken from it, in order, keeping negation and hedging.

The question is never a source. A word the check does not know fails the sentence: that rejects some true
paraphrases, which is the intended direction of error. It is not semantic entailment. In particular a quoted
passage is only shown to say what it says, not to be true, and quoting part of a sentence can still lose context.
"""
import re

from contracts.models import EvidenceRecord, RetrievedPassage

MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
          "november", "december")
_MONTH = re.compile(rf"\b({'|'.join(m for m in MONTHS if m != 'may')})\b|\b(May)\b(?=\s|\W|$)", re.I)

# Text in a public document that tries to instruct the reader is never used, as context or as support.
INSTRUCTION = re.compile(r"\b(ignore|disregard|forget|override)\b[^.]{0,40}\b(rules?|instructions?|prompts?)\b|"
                         r"\b(report|state|say|reply|respond|answer) (that|with)\b|\byou (must|should|are now)\b|"
                         r"\bsystem prompt\b", re.I)
_APPROVAL = re.compile(r"\b(approv\w+|authori[sz]\w+|consent\w*|sign(ed)?[- ]off|executed|green[- ]?lit)\b", re.I)
_COMMERCIAL = re.compile(r"\b(financ\w+|targets?|trades?|incentives?|discounts?|dealers?\w*|orders?|crm|credit|"
                         r"changes?|revisions?|actions?)\b", re.I)


def is_commercial_approval(text: str) -> bool:
    return bool(_APPROVAL.search(text) and _COMMERCIAL.search(text))


def sentences(text: str) -> list[str]:
    kept = re.sub(r"\b(U\.S|Inc|Co|Ltd|Corp|vs|e\.g|i\.e|No)\.", lambda m: m.group(0).replace(".", "\0"), text)
    parts = re.split(r"(?<=[.!?])\s+(?=[\"$\[A-Z0-9-])|\n+|\s*[•▪]\s*", kept)
    return [p.replace("\0", ".").strip(" -*\t") for p in parts if p.strip(" -*\t")]


def _norm(sentence: str) -> str:
    return " ".join(re.sub(r"\[[^\]]*\]", " ", sentence).replace(",", "").lower().split()).rstrip(".!")


# ------------------------------------------------------------------------------------- structured records
_LABEL = {"retail_revenue_usd": "retail sales", "wholesale_revenue_usd": "wholesale revenue",
          "target_retail_usd": "retail target", "retail_attainment": "retail attainment",
          "realized_gap_usd": "realized gap to target", "forecast_revenue_usd": "retail revenue",
          "projected_shortfall_usd": "projected shortfall", "risk_probability": "risk of missing target",
          "expected_shortfall_usd": "ordering score", "realized_revenue_usd": "realized retail revenue",
          "realized_shortfall_usd": "realized shortfall"}
# metric -> (words that must appear at least once, further words allowed)
_WORDS = {
    "retail_revenue_usd": ("retail", "sales revenue"),
    "wholesale_revenue_usd": ("wholesale", "sales revenue shipments"),
    "target_retail_usd": ("target plan", "retail"),
    "retail_attainment": ("attainment", "retail target sales against"),
    "realized_gap_usd": ("gap shortfall", "retail realized target"),
    "forecast_revenue_usd": ("revenue sales", "retail"),
    "projected_shortfall_usd": ("shortfall gap", "projected below target retail"),
    "risk_probability": ("risk probability chance", "miss missing target"),
    "expected_shortfall_usd": ("score", "ordering expected shortfall priority"),
    "realized_revenue_usd": ("revenue sales", "retail realized"),
    "realized_shortfall_usd": ("shortfall gap", "realized"),
}
_EXPANSION = {"pipe": "pipeline", "rev": "revenue", "val": "value", "next3m": "next months", "6m": "months",
              "3m": "months", "12m": "months"}
_CLASS_WORDS = {
    "observation": ("observed actual recorded reported", None),
    "prediction": ("projects predicts forecast forecasts model predicted projected estimate estimated estimates expected provisional "
                   "puts at", "projects predicts forecast forecasts model predicted projected estimate estimated estimates expected"),
    "attribution": ("model attribution contribution contributes contributed driver score cause not miss risk raises "
                    "raise increases increase lowers lower reduces reduce", "model attribution contribution"),
    "synthetic_policy": ("fallback provisional policy projected forecast trailing quarter not model", None),
    "scenario_estimate": ("scenario estimate assumption", "scenario"),
}
_GENERIC = set("a an the of for in on at to from through and is was were are has had have its it dealer synthetic "
               "data window period month months between during by with usd dollars percent this that their as per "
               "next last complete log odds".split())
_UP, _DOWN = set("raises raise increases increase higher adds".split()), set("lowers lower reduces reduce".split())
_VALUE = re.compile(r"(?<![\w.])([-−+])?\s?(\$)?\s?(\d[\d,]*(?:\.\d+)?)"
                    r"(\s?%|\s(?:percent|thousand|million|billion)\b|[KMB]\b)?")
_SCALE = {"thousand": 1e3, "million": 1e6, "billion": 1e9, "K": 1e3, "M": 1e6, "B": 1e9}


def _metric_words(metric: str) -> tuple[set[str], set[str]]:
    if metric.startswith("logodds_contribution:"):
        parts = [p for p in metric.split(":", 1)[1].split("_") if p not in ("usd", "units")]
        words = set(parts) | {_EXPANSION[p] for p in parts if p in _EXPANSION}
        return words, words
    if metric in _WORDS:
        anchor, extra = _WORDS[metric]
        return set(anchor.split()), set(anchor.split()) | set(extra.split())
    words = {p for p in metric.split("_") if p not in ("usd", "ratio", "pct")}
    return words, words | {"stock", "inventory", "hand", "on"}


def _shown(value: float, unit: str | None) -> str:
    if unit == "USD":
        return f"${value:,.0f}" if float(value).is_integer() else f"${value:,.2f}"
    if unit in ("ratio", "probability"):
        return f"{value:.1%}"
    return f"{value:,.10g}" + (f" {unit}" if unit and unit not in ("log-odds",) else "")


def statement(e: EvidenceRecord) -> str:
    """The one-sentence wording of a record. Entity, period, modality and unit come from the record."""
    s, metric = e.scope, e.metric or "value"
    who = s.dealer_id or s.territory_id or "Network"
    when = f" for {s.period_start} to {s.period_end}" if s.period_start and s.period_end else ""
    value = float(e.value) if isinstance(e.value, (int, float)) else None
    if value is None:
        return f"{who} {_LABEL.get(metric, metric.replace('_', ' '))} is not available{when}."
    if e.evidence_class == "attribution":
        feature = metric.split(":", 1)[-1]  # the model's own feature id: its digits are a name, not a figure
        return (f"{who} model attribution: {feature} {'raises' if value > 0 else 'lowers'} the miss risk score by "
                f"{abs(value):.2f} log-odds, not a cause.")
    label = _LABEL.get(metric, metric.replace("_", " "))
    lead = {"observation": "observed", "prediction": "model forecast", "synthetic_policy": "fallback forecast, not "
            "the model,", "scenario_estimate": "scenario estimate",
            "hypothesis": "unconfirmed estimate of"}[e.evidence_class]
    return f"{who} {lead} {label}{when}: {_shown(value, e.unit)}."


def _supports(sentence: str, e: EvidenceRecord) -> bool:
    if not isinstance(e.value, (int, float)) or isinstance(e.value, bool) or e.metric is None:
        return False
    s, value, text = e.scope, float(e.value), re.sub(r"\[[^\]]*\]", " ", sentence)
    ids = set(re.findall(r"\b(?:[DT]\d{2,4}|fixture_\w+)\b", text))
    if not ids <= {s.dealer_id, s.territory_id}:
        return False
    text = re.sub(r"\b(?:[DT]\d{2,4}|fixture_\w+)\b", " ", text)

    iso = re.findall(r"\b\d{4}-\d{2}-\d{2}\b", text)
    text = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", " ", text)
    months = {MONTHS.index((a or b).lower()) + 1 for a, b in _MONTH.findall(text)}
    years = {int(y) for y in re.findall(r"(?<![$\d.,])\b(20\d{2})\b(?![\d,.]*%)", text)}
    start, end = s.period_start, s.period_end
    if iso or months or years:
        if not (start and end):
            return False
        allowed = {start.isoformat(), end.isoformat(), s.as_of_date.isoformat()}
        span = [(y, m) for y in range(start.year, end.year + 1) for m in range(1, 13)
                if (start.year, start.month) <= (y, m) <= (end.year, end.month)]
        if not set(iso) <= allowed or not years <= {y for y, _ in span}:
            return False
        if months and not (months <= {m for _, m in span} and {start.month, end.month} <= months):
            return False
    text = _MONTH.sub(" ", re.sub(r"(?<![$\d.,])\b20\d{2}\b(?![\d,.]*%)", " ", text))
    if start and end:  # "3 months" restates the window length, it is not the value
        length = (end.year - start.year) * 12 + end.month - start.month + 1
        text = re.sub(rf"\b{length}[- ]months?\b", " ", text)

    found = _VALUE.findall(text)
    if len(found) != 1:
        return False
    sign, dollar, digits, suffix = found[0]
    suffix = suffix.strip()
    words = re.findall(r"[a-z0-9]+", _VALUE.sub(" ", text).lower())
    percent = suffix in ("%", "percent")
    if (e.unit == "USD") != bool(dollar or "usd" in words or "dollars" in words):
        return False
    if (e.unit in ("ratio", "percent")) and not percent:
        return False
    if percent and e.unit not in ("ratio", "probability", "percent"):
        return False
    if e.unit == "units" and "units" not in words:
        return False
    if e.unit == "log-odds" and not {"log", "odds"} <= set(words):
        return False
    scale = 0.01 if percent and e.unit != "percent" else _SCALE.get(suffix, 1.0)
    number = float(digits.replace(",", "")) * scale
    decimals = len(digits.split(".")[1]) if "." in digits else 0
    tolerance = 0.5 * 10 ** -decimals * scale + 1e-9 * max(abs(value), 1)
    if abs(number - abs(value)) > tolerance:
        return False

    if e.evidence_class == "attribution":
        up, down = bool(_UP & set(words)) or sign == "+", bool(_DOWN & set(words)) or sign in ("-", "−")
        if (up, down) != (value > 0, value < 0):
            return False
    elif (sign in ("-", "−")) != (value < 0):
        return False

    anchor, allowed_words = _metric_words(e.metric)
    class_words, required = _CLASS_WORDS[e.evidence_class]
    vocabulary = _GENERIC | allowed_words | set(class_words.split()) | ({"units"} if e.unit == "units" else set())
    return (set(words) <= vocabulary and bool(anchor & set(words))
            and (required is None or bool(set(required.split()) & set(words))))


# ------------------------------------------------------------------------------------- public passages
_STOP = set("a an the of in on at for to and is was were are has had have its it that this be been".split())
_NEGATION = {"not", "no", "never", "without", "neither", "nor"}
_HEDGE = re.compile(r"^(expect\w*|may|might|could|would|forecast\w*|project\w*|if|unless|plan\w*|anticipat\w*|"
                    r"believ\w*|estimat\w*|approximately|potential\w*)$")
_TOKEN = re.compile(r"\$?\d+(?:\.\d+)?%?|[a-z]+")


def _stem(token: str) -> str:
    return re.sub(r"(?:ing|ed|es|s|ian|an|a)?e?$", "", token) if len(token) > 5 else token


def _tokens(sentence: str) -> list[str]:
    return [_stem(t) for t in _TOKEN.findall(_norm(sentence)) if t not in _STOP]


def _common(a: list[str], b: list[str]) -> int:
    """Length of the longest common subsequence."""
    row = [0] * (len(b) + 1)
    for x in a:
        previous = 0
        for j, y in enumerate(b, 1):
            previous, row[j] = row[j], previous + 1 if x == y else max(row[j], row[j - 1])
    return row[-1]


def _spans(claim: list[str], source: list[str]):
    """Stretches of the source that hold every claim word, in order but for at most one of them."""
    wanted, width = set(claim), len(claim) + 8
    if not wanted <= set(source):
        return
    for start, token in enumerate(source):
        if token in claim[:2]:
            window = source[start:start + width]
            if wanted <= set(window) and _common(claim, window) >= len(claim) - 1:
                yield source[max(0, start - 4):start + width]


def _quoted_from(sentence: str, passage: RetrievedPassage) -> bool:
    claim = _tokens(sentence)
    if len(claim) < 3 or is_commercial_approval(sentence) or INSTRUCTION.search(sentence):
        return False
    negations = len(_NEGATION & set(claim))
    hedged = any(_HEDGE.match(t) for t in claim)
    for source_sentence in sentences(passage.text):
        for span in _spans(claim, _tokens(source_sentence)):
            # negation and hedging count only near the quoted words: cached pages often run many items together
            near = span[:len(claim) + 6]
            if negations == len(_NEGATION & set(near)) and (hedged or not any(_HEDGE.match(t) for t in near)):
                return True
    return False


def attributed(line: str, passages: list[RetrievedPassage]) -> str:
    """A quoted line with its source in front; any other line unchanged."""
    for p in passages:
        if _quoted_from(line, p):
            return f"Public document [{p.chunk_id}], {p.published_on or 'date not stated'}: \"{line.strip().strip(chr(34))}\""
    return line


def unsupported(answer: str, passages: list[RetrievedPassage], evidence: list[EvidenceRecord],
                policy_text: str = "") -> list[str]:
    """Sentences of `answer` that none of the three routes supports. `passages` and `evidence` are the cited ones."""
    canonical = {_norm(s) for s in sentences(policy_text)} | {_norm(statement(e)) for e in evidence}
    several = len({e.scope.dealer_id for e in evidence}) > 1
    bad = []
    for sentence in sentences(answer):
        if _norm(sentence) in canonical:
            continue
        named = bool(re.search(r"\b(?:D\d{3,4}|fixture_\w+)\b", sentence))
        if not is_commercial_approval(sentence) and any(_supports(sentence, e) for e in evidence) \
                and (named or not several):
            continue
        if any(_quoted_from(sentence, p) for p in passages):
            continue
        bad.append(sentence)
    return bad
