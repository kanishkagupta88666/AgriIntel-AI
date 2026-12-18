"""Anonymous sessions and bounded usage for the public hosted demo.

State is in memory, per replica, and is lost on restart or scale-to-zero. It protects free-tier allowances; it is not an
accounting record. The Product reads `llm_budget_ok()` and reports model calls with `note_llm_call()`.
"""

import hashlib
import hmac
import os
import secrets
import threading
import time
from collections import OrderedDict, deque
from datetime import UTC, datetime

COOKIE = "agri_session"
MAX_AGE = 7200
MAX_SESSIONS = 500


def _env(name, default):
    try:
        return max(1, int(os.environ.get(name, default)))
    except ValueError:
        return default


class Sessions:
    """Signed random identifiers. A valid signature proves this process issued the identifier."""

    def __init__(self, secret=None, clock=time.time, limit=MAX_SESSIONS, ttl=MAX_AGE):
        self.secret = secret or secrets.token_bytes(32)
        self.clock, self.limit, self.ttl = clock, limit, ttl
        self.seen, self.lock = OrderedDict(), threading.Lock()

    def sign(self, sid):
        return hmac.new(self.secret, sid.encode(), hashlib.sha256).hexdigest()[:32]

    def issue(self):
        sid = secrets.token_urlsafe(24)  # 192 bits
        return sid, f"{sid}.{self.sign(sid)}"

    def verify(self, token):
        """Return the session id for a correctly signed, unexpired token, else None."""
        sid, _, mac = (token or "").partition(".")
        if not sid or len(sid) > 64 or not hmac.compare_digest(mac, self.sign(sid)):
            return None
        with self.lock:
            now = self.clock()
            stamp = self.seen.get(sid)
            if stamp is not None and now - stamp > self.ttl:
                del self.seen[sid]
                return None
            self.seen[sid] = now if stamp is None else stamp  # absolute lifetime from first use
            self.seen.move_to_end(sid)
            while len(self.seen) > self.limit:
                self.seen.popitem(last=False)
        return sid

    def header(self, token, secure):
        return f"{COOKIE}={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age={MAX_AGE}" + ("; Secure" if secure else "")


def cookie_value(header):
    for part in (header or "").split(";"):
        name, _, value = part.strip().partition("=")
        if name == COOKIE:
            return value
    return ""


class Usage:
    """Sliding-window ask limits per session and per client, plus global daily caps (UTC day)."""

    def __init__(self, clock=time.time, *, per_min=None, per_hour=None, client_factor=2, daily_asks=None,
                 daily_llm=None, actions_per_min=30, dashboard_per_min=60, max_keys=2048):
        self.clock, self.lock = clock, threading.Lock()
        self.per_min = per_min or _env("AGRI_ASKS_PER_MIN", 8)
        self.per_hour = per_hour or _env("AGRI_ASKS_PER_HOUR", 60)
        self.client_factor = client_factor
        self.daily_asks = daily_asks or _env("AGRI_DAILY_ASKS", 400)
        self.daily_llm = daily_llm or _env("AGRI_DAILY_LLM_CALLS", 250)
        self.actions_per_min, self.dashboard_per_min, self.max_keys = actions_per_min, dashboard_per_min, max_keys
        self.events, self.day, self.asks, self.llm = OrderedDict(), None, 0, 0
        # Optional durable daily counts (the hosted ledger container). With it, the daily caps hold across restarts,
        # model calls are counted before they are made, and any storage failure closes the model allowance.
        self.durable = None

    def _roll(self):
        today = datetime.fromtimestamp(self.clock(), UTC).date()
        if today != self.day:
            self.day, self.asks, self.llm = today, 0, 0

    def _wait(self, key, limit, window):
        """Seconds until one more event is allowed (0 if allowed now). Events are kept for the longest window."""
        now = self.clock()
        q = self.events.get(key)
        if q is None:
            return 0
        while q and q[0] <= now - 3600:
            q.popleft()
        recent = [t for t in q if t > now - window]
        return max(1, int(recent[0] + window - now) + 1) if len(recent) >= limit else 0

    def _record(self, key):
        if key not in self.events:
            if len(self.events) >= self.max_keys:
                self.events.popitem(last=False)
            self.events[key] = deque(maxlen=3600)
        self.events.move_to_end(key)
        self.events[key].append(self.clock())

    def check(self, kind, session, client):
        """Return (allowed, retry_after_seconds, plain message). Records the event only when allowed."""
        with self.lock:
            self._roll()
            if kind == "ask" and max(self.asks, self._stored("asks")) >= self.daily_asks:
                return False, 3600, "The demo has reached its daily question limit. Browse the dashboard, or ask again tomorrow."
            rules = {
                "ask": [(("s", session), self.per_min, 60), (("s", session), self.per_hour, 3600),
                        (("c", client), self.per_min * self.client_factor, 60),
                        (("c", client), self.per_hour * self.client_factor, 3600)],
                "progress": [(("p", session or client), 60, 60)],
                "dashboard": [(("d", session or client), self.dashboard_per_min, 60)],
                "action": [(("a", session or client), self.actions_per_min, 60)],
            }[kind]
            for key, limit, window in rules:
                wait = self._wait((kind,) + key, limit, window)
                if wait:
                    what = "questions" if kind == "ask" else "requests"
                    return False, wait, f"Too many {what} in a short time. Wait {wait} seconds and try again."
            for key in dict.fromkeys(r[0] for r in rules):
                self._record((kind,) + key)
            if kind == "ask":
                self.asks += 1
                if self.durable:
                    self.durable.add("asks")  # a failed write keeps the in-memory count; answers stay deterministic
            return True, 0, ""

    def _stored(self, kind):
        return self.durable.count(kind) if self.durable else 0

    def note_llm_call(self, n=1):
        """Answers report their model use after the fact. With durable counting each call is already counted."""
        if self.durable:
            return
        with self.lock:
            self._roll()
            self.llm += n

    def llm_budget_ok(self):
        if self.durable:
            return self.durable.healthy() and self.durable.count("llm") < self.daily_llm
        with self.lock:
            self._roll()
            return self.llm < self.daily_llm

    def reserve_llm_call(self):
        """Count one model call before it is made. False (refuse the call) when the daily allowance is used or the count
        cannot be stored durably: the answer then falls back to the deterministic path."""
        if not self.durable:
            with self.lock:
                self._roll()
                if self.llm >= self.daily_llm:
                    return False
                self.llm += 1
                return True
        with self.lock:
            if not self.durable.healthy() or self.durable.count("llm") >= self.daily_llm:
                return False
            return self.durable.add("llm")

    def snapshot(self):
        with self.lock:
            self._roll()
            return {"asks": max(self.asks, self._stored("asks")), "daily_asks": self.daily_asks,
                    "llm_calls": self._stored("llm") if self.durable else self.llm, "daily_llm_calls": self.daily_llm}


USAGE = Usage()


def llm_budget_ok():
    """True while the global daily model-call allowance remains. When False, answer deterministically and say so."""
    return USAGE.llm_budget_ok()


def note_llm_call(n=1):
    USAGE.note_llm_call(n)


def attach(server, secret=None, usage=None):
    server.sessions = Sessions(secret or (os.environ.get("AGRI_SESSION_SECRET", "").encode() or None))
    server.usage = usage or USAGE
