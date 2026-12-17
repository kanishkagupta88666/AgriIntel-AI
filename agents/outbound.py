"""What may leave the machine: the question, facts about synthetic data and public passages. Nothing else.

`private` recognises credentials and common personal data by their form. It cannot recognise a person's name, so it
lowers the risk and does not remove it. A question it flags is answered without a model and is not written to a trace.
"""
import re

_CREDENTIAL = (r"AIza[0-9A-Za-z_-]{20,}|\bsk-[0-9A-Za-z_-]{16,}|\bgh[pousr]_[0-9A-Za-z]{20,}|\bgithub_pat_\w{20,}|"
               r"\bAKIA[0-9A-Z]{16}\b|\bxox[abprs]-[\w-]{10,}|hooks\.slack\.com/services/\S+|-----BEGIN [A-Z ]*PRIVATE KEY|"
               r"\beyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]{5,}")
_PATTERNS = (
    ("credential", _CREDENTIAL + r"|\b(?:password|passcode|pass ?phrase|api[ _-]?key|access token|secret)\b"
                                 r"\s*(?:is|=|:)\s*\S+|\bbearer\s+[\w.-]{16,}"),
    ("email", r"[\w.+-]+@[\w-]+\.[\w.-]+"),
    ("identity number", r"\b\d{3}-\d{2}-\d{4}\b|\b(?:\d{4}[ -]){3}\d{4}\b|\b\d{15,16}\b"),
    ("phone", r"\+\d[\d\s().-]{7,}\d|\(\d{3}\)\s*\d{3}[\s.-]?\d{4}|(?<![\w$.,-])\d{3}[\s.-]\d{3}[\s.-]\d{4}(?![\w-])|"
              r"(?<![\w$.,-])\d{10}(?![\w.,-]\d|\w)"),
)
WITHHELD = "[withheld: the question held private data]"


def private(text: str) -> str | None:
    """The kind of private data found, never the data itself."""
    return next((kind for kind, pattern in _PATTERNS if re.search(pattern, text, re.I)), None)


def credential(text: str) -> bool:
    """For a finished prompt: public filings may print an office phone number, but nothing may carry a key."""
    return bool(re.search(_CREDENTIAL, text))
