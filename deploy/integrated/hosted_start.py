"""Hosted additions mounted beside the approved image. The image entrypoint and its checks run unchanged.

Adds a durable decision ledger (required), Gemini (optional), allowlisted Slack alerts (optional), an optional
once-per-day Slack briefing (AGRI_SLACK_BRIEFING=1) and exposure hardening: failed sign-in throttling (review mode),
a request rate, bounded concurrency and security headers. The app is public (no sign-in) unless AGRI_PUBLIC_ACCESS=0.
Every acknowledged ledger write has been saved to private Blob Storage first.
"""

import io
import ipaddress
import json
from datetime import datetime, timezone
import os
import re
import sqlite3
import sys
import tarfile
import threading
import time
from collections import OrderedDict, deque
from contextlib import closing, contextmanager
from pathlib import Path

KEYS = Path("/run/keys")
LIMIT = 100_000_000
TRACE = re.compile(r"traces/[a-f0-9]{32}\.json")


def ledger_url():
    url = os.environ["AGRI_LEDGER_URL"]
    if not re.fullmatch(
        r"https://[a-z0-9]{3,24}\.blob\.core\.windows\.net/[a-z0-9-]{3,63}/ledger\.tar",
        url,
    ):
        raise ValueError("Expected the private ledger blob")
    return url


def identity():
    """Capture the identity endpoint before the entrypoint removes it from the environment."""
    import requests

    endpoint, header = os.environ["IDENTITY_ENDPOINT"], os.environ["IDENTITY_HEADER"]
    client = os.environ["AGRI_BLOB_CLIENT_ID"]
    cached = {"expires": 0}

    def token():
        if cached["expires"] - time.time() < 300:
            with requests.Session() as s:
                s.trust_env = False
                r = s.get(
                    endpoint,
                    headers={"X-IDENTITY-HEADER": header},
                    params={
                        "resource": "https://storage.azure.com/",
                        "api-version": "2019-08-01",
                        "client_id": client,
                    },
                    timeout=10,
                    allow_redirects=False,
                )
            if r.status_code != 200:
                raise RuntimeError("Managed identity unavailable")
            body = r.json()
            cached.update(value=body["access_token"], expires=int(body["expires_on"]))
        return cached["value"]

    return token


class Ledger:
    """One private blob holds the SQLite ledger and the traces its receipts require."""

    def __init__(self, url, token):
        self.url, self.token = url, token
        self.etag, self.dirty, self.lock = None, False, threading.Lock()

    def _call(self, method, body=None, **headers):
        import requests

        with requests.Session() as s:
            s.trust_env = False
            return s.request(
                method,
                self.url,
                data=body,
                headers={
                    "Authorization": "Bearer " + self.token(),
                    "x-ms-version": "2023-11-03",
                    **headers,
                },
                timeout=15,
                allow_redirects=False,
            )

    def restore(self, ops):
        r = self._call("GET")
        if r.status_code == 404 and r.headers.get("x-ms-error-code") == "BlobNotFound":
            print("Decision ledger: new", flush=True)
            return
        if r.status_code != 200 or len(r.content) > LIMIT:
            raise RuntimeError("Decision ledger unavailable")
        with tarfile.open(fileobj=io.BytesIO(r.content), mode="r:") as tar:
            for entry in tar:
                if not entry.isfile() or not (
                    entry.name == "ops.sqlite" or TRACE.fullmatch(entry.name)
                ):
                    raise ValueError("Unexpected ledger member")
                out = ops / entry.name
                out.parent.mkdir(parents=True, exist_ok=True)
                with out.open("xb") as f:
                    f.write(tar.extractfile(entry).read())
        with closing(sqlite3.connect(ops / "ops.sqlite")) as con:
            if con.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("Damaged ledger")
            counts = [con.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in ("decisions", "notification_log")]
        self.etag = r.headers["ETag"]
        print(f"Decision ledger: restored ({counts[0]} decision events, {counts[1]} notifications)", flush=True)

    def save(self, path):
        with self.lock:
            self.dirty = True
            with closing(sqlite3.connect(path, timeout=10)) as con:
                copy = sqlite3.connect(":memory:")
                with closing(copy):
                    con.backup(copy)
                    data = copy.serialize()
                    traces = [
                        r[0]
                        for r in copy.execute(
                            "SELECT trace_id FROM investigation_receipts"
                        )
                    ]
            buffer = io.BytesIO()
            with tarfile.open(fileobj=buffer, mode="w") as tar:
                members = [("ops.sqlite", data)] + [
                    (f"traces/{t}.json", (path.parent / f"traces/{t}.json").read_bytes())
                    for t in sorted(set(traces))
                ]
                for name, content in members:
                    info = tarfile.TarInfo(name)
                    info.size = len(content)
                    tar.addfile(info, io.BytesIO(content))
            match = {"If-Match": self.etag} if self.etag else {"If-None-Match": "*"}
            r = self._call(
                "PUT", buffer.getvalue(), **match, **{"x-ms-blob-type": "BlockBlob"}
            )
            if r.status_code in (409, 412):
                # Another replica or an unconfirmed earlier upload won. Restart from the saved copy.
                print("Decision ledger changed elsewhere. Restarting.", flush=True)
                os._exit(1)
            if r.status_code != 201:
                raise RuntimeError("Decision not saved. Retry.")
            self.etag, self.dirty = r.headers["ETag"], False

    def attach(self, store, owner):
        """Return from a transaction on the owner ledger at `owner` only once its changes are stored outside the container.

        Only that one ledger is durable. Any other store, such as a public visitor's disposable practice ledger, is
        never uploaded and never waits on the owner ledger's save state."""
        original, ledger, owner = store._tx, self, Path(owner).resolve()

        @contextmanager
        def durable(this):
            if Path(this.path).resolve() != owner:
                with original(this) as con:
                    yield con
                return
            with original(this) as con:
                before = con.total_changes
                yield con
                changed = con.total_changes != before
            if changed or ledger.dirty:
                ledger.save(this.path)

        store._tx = durable


class DailyCounts:
    """Questions and model calls per UTC day, in one small blob beside the ledger, so the public caps hold across
    restarts. ETag-conditional writes. Any read or write failure marks the store unhealthy until a reload succeeds."""

    def __init__(self, blob, clock=lambda: datetime.now(timezone.utc)):
        self.blob, self.clock, self.lock = blob, clock, threading.Lock()
        self.etag, self.state, self.ok = None, {"day": "", "asks": 0, "llm": 0}, False
        self._load()

    def _today(self):
        return self.clock().date().isoformat()

    def _load(self):
        try:
            r = self.blob._call("GET")
            if r.status_code == 404:
                data, self.etag = {}, None
            elif r.status_code == 200 and len(r.content) <= 4096:
                data, self.etag = json.loads(r.content), r.headers["ETag"]
            else:
                raise RuntimeError("Daily counts unavailable")
            self.state = {"day": str(data.get("day", "")), "asks": int(data.get("asks", 0)), "llm": int(data.get("llm", 0))}
            self.ok = True
        except Exception:  # noqa: BLE001 - never echo storage errors
            self.ok = False

    def healthy(self):
        with self.lock:
            if not self.ok:
                self._load()
            return self.ok

    def count(self, kind):
        with self.lock:
            return self.state[kind] if self.state["day"] == self._today() else 0

    def add(self, kind, n=1):
        """Store n more of `kind` ("asks" or "llm"). True only once the new total is saved."""
        with self.lock:
            for _ in range(2):  # one reload after a concurrent change, then give up
                if not self.ok:
                    self._load()
                    if not self.ok:
                        return False
                today = self._today()
                state = dict(self.state) if self.state["day"] == today else {"day": today, "asks": 0, "llm": 0}
                state[kind] += n
                match = {"If-Match": self.etag} if self.etag else {"If-None-Match": "*"}
                try:
                    r = self.blob._call("PUT", json.dumps(state).encode(), **match, **{"x-ms-blob-type": "BlockBlob"})
                except Exception:  # noqa: BLE001
                    r = None
                if r is not None and r.status_code == 201:
                    self.state, self.etag = state, r.headers["ETag"]
                    return True
                self.ok = False
                if r is None or r.status_code not in (409, 412):
                    return False
            return False


def counts_url():
    return ledger_url().rsplit("/", 1)[0] + "/usage.json"


class ModelAllowanceClosed(Exception):
    """The daily model allowance is used, or its count could not be stored. The caller answers deterministically."""


def guard_gemini(usage):
    """Every Gemini generation is counted durably before it is made, and refused when the daily allowance is used or
    cannot be recorded. The agents treat the refusal like any provider failure and fall back to deterministic text."""
    from google.genai import models

    def allow():
        if not usage.reserve_llm_call():
            raise ModelAllowanceClosed("daily model allowance closed")

    for cls in (models.AsyncModels,):
        for name in ("generate_content", "generate_content_stream"):
            original = getattr(cls, name)

            async def guarded(self, *args, _original=original, **kwargs):
                allow()
                return await _original(self, *args, **kwargs)

            setattr(cls, name, guarded)
    for name in ("generate_content", "generate_content_stream"):
        original = getattr(models.Models, name)

        def guarded_sync(self, *args, _original=original, **kwargs):
            allow()
            return _original(self, *args, **kwargs)

        setattr(models.Models, name, guarded_sync)


def enable_gemini(key):
    """Place the key where the approved runtime expects it. That runtime still checks and falls back."""
    folder = Path.home() / ".config/agriintel"
    folder.mkdir(parents=True, exist_ok=True)
    with os.fdopen(
        os.open(folder / "gemini-api-key", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
        "w",
    ) as f:
        f.write(key)
    os.environ["AGRIINTEL_ENABLE_GEMINI"] = "1"


LABEL = "SYNTHETIC DEMONSTRATION TEST, not a real dealer alert. No action is needed. "


def labelled(post):
    """Mark every outgoing message as a demonstration so nobody mistakes synthetic data for a real alert."""

    def send(url, body):
        message = json.loads(body)
        message["text"] = LABEL + message["text"]
        return post(url, json.dumps(message).encode())

    return send


def authorize_slack(hook, allowed):
    """Send only owner-listed alerts. The durable claim is saved before each send, so none repeats."""
    from automation import alerts, schedule
    from contracts.models import Scope
    from services.ops_store import OpsStore, default_path
    from ui import data
    from ui.snapshot import load_active

    original = schedule.tick

    def tick(*args, **kwargs):
        result = original(*args, **kwargs)
        found = alerts.from_performance(
            data.dealers(Scope(as_of_date=load_active().as_of_date))
        )
        chosen = [a for a in found if a.key in allowed]
        counts = alerts.dispatch(
            chosen, OpsStore(default_path()), webhook=hook, transport=labelled(alerts._post)
        )
        print(
            f"Slack: {counts['sent']} sent, {counts['duplicate']} already handled, {counts['failed']} failed",
            flush=True,
        )
        return result

    schedule.tick = tick


def enable_briefing(hook, url, flag):
    """Post the morning briefing to Slack, from the scheduler only. Off unless the owner set AGRI_SLACK_BRIEFING=1.
    No request handler can reach this: public visitors never trigger Slack."""
    if flag != "1" or not hook:
        return False
    from automation import schedule

    schedule.BRIEFING = schedule.Briefing(hook, url)
    return True


class Guard:
    """Bounded in-memory limits. Time is injectable for tests. State is per replica and lost on restart."""

    def __init__(self, clock=time.monotonic, *, client_failures=5, client_window=300, global_failures=30,
                 global_window=60, api_rate=120, api_window=60, concurrent=6, max_clients=2048, health_ttl=3):
        self.clock, self.lock = clock, threading.Lock()
        self.client_failures, self.client_window = client_failures, client_window
        self.global_failures, self.global_window = global_failures, global_window
        self.api_rate, self.api_window, self.max_clients, self.health_ttl = api_rate, api_window, max_clients, health_ttl
        self.failures, self.requests = OrderedDict(), OrderedDict()
        self.everyone, self.slots, self.health = deque(maxlen=global_failures), threading.BoundedSemaphore(concurrent), None

    def _wait(self, events, limit, window):
        """Seconds until one more event would be allowed, or 0."""
        while events and events[0] <= self.clock() - window:
            events.popleft()
        return max(1, int(events[0] + window - self.clock()) + 1) if len(events) >= limit else 0

    def _bucket(self, table, client, size):
        if client not in table:
            if len(table) >= self.max_clients:
                table.popitem(last=False)
            table[client] = deque(maxlen=size)
        table.move_to_end(client)
        return table[client]

    def blocked(self, client):
        with self.lock:
            return self._wait(self.failures.get(client, deque()), self.client_failures, self.client_window)

    def failed(self, client):
        with self.lock:
            self._bucket(self.failures, client, self.client_failures).append(self.clock())
            self.everyone.append(self.clock())

    def too_many_failures(self):
        """Wrong credentials are answered quickly while this holds. A correct password is never refused here."""
        with self.lock:
            return self._wait(self.everyone, self.global_failures, self.global_window)

    def api_allowed(self, client):
        with self.lock:
            events = self._bucket(self.requests, client, self.api_rate)
            wait = self._wait(events, self.api_rate, self.api_window)
            if not wait:
                events.append(self.clock())
            return wait

    def cached_health(self, code=None):
        with self.lock:
            if code is not None:
                self.health = (self.clock(), code)
            elif self.health and self.clock() - self.health[0] < self.health_ttl:
                return self.health[1]


HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    "Content-Security-Policy": "frame-ancestors 'none'",
}


def harden(base, guard):
    """Subclass the product Handler. Only its public hooks are used, so newer versions with more fields work."""
    for hook in ("authorized", "do_GET", "do_POST"):
        if not callable(getattr(base, hook, None)):
            raise TypeError(f"Handler lacks {hook}; refusing to start unhardened")

    class Hardened(base):
        muted = False
        server_version, sys_version = "AgriIntel", ""  # no interpreter or version in the Server header

        def setup(self):
            super().setup()
            self.connection.settimeout(30)

        def client(self):
            forwarded = ",".join(self.headers.get_all("X-Forwarded-For") or []).split(",")[-1].strip()
            try:
                return str(ipaddress.ip_address(forwarded))
            except ValueError:
                return self.client_address[0]

        def send_response(self, code, message=None):
            self.status, self.seen = code, set()
            if not self.muted:
                super().send_response(code, message)

        def send_header(self, keyword, value):
            self.seen.add(keyword.lower())
            if not self.muted:
                super().send_header(keyword, value)

        def end_headers(self):
            if not self.muted:
                for name, value in HEADERS.items():
                    if name.lower() not in self.seen:
                        super().send_header(name, value)
                super().end_headers()

        def refuse(self, code, wait):
            self.send_response(code)
            self.send_header("Retry-After", str(wait))
            self.send_header("Content-Length", "0")
            self.end_headers()

        def authorized(self):
            client = self.client()
            wait = guard.blocked(client)
            if wait:
                self.refuse(429, wait)
                return False
            self.muted = True
            try:
                ok = super().authorized()
            finally:
                self.muted = False
            if ok:
                return True
            if not self.headers.get("Authorization"):
                super().authorized()  # a browser's first request has no credentials yet. Not a failed guess
                return False
            guard.failed(client)
            wait = guard.too_many_failures()
            if wait:
                self.refuse(429, wait)
            else:
                super().authorized()  # replay the product's own 401 challenge
            return False

        def guarded(self, call):
            path = self.path.split("?", 1)[0]
            if path == "/healthz" and call.__name__ == "do_GET":
                code = guard.cached_health()
                if code:
                    self.send_response(code)
                    self.end_headers()
                    return
                call()
                guard.cached_health(self.status)
                return
            wait = guard.api_allowed(self.client()) if path.startswith("/api/") else 0
            if wait:
                self.refuse(429, wait)
            elif not guard.slots.acquire(blocking=False):
                self.refuse(503, 2)
            else:
                try:
                    call()
                finally:
                    guard.slots.release()

        def do_GET(self):
            self.guarded(super().do_GET)

        def do_POST(self):
            self.guarded(super().do_POST)

        if callable(getattr(base, "do_HEAD", None)):

            def do_HEAD(self):
                self.guarded(super().do_HEAD)

    return Hardened


def materialize():
    """Express environments cannot mount secret files. Write keys from secret-backed variables into the
    in-memory volume, owner-only, then remove them from the environment. A mounted /run/keys also works."""
    for name in ("viewer", "manager", "finance", "gemini", "slack"):
        value = os.environ.pop(f"AGRI_KEY_{name.upper()}", None)
        if value:
            with os.fdopen(os.open(KEYS / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
                f.write(value)


def optional(name):
    path = KEYS / name
    return path.read_text().strip() if path.is_file() else ""


def main():
    sys.path[:0] = ["/opt/product/src", "/opt/product"]
    materialize()
    ledger = Ledger(ledger_url(), identity())
    # integrated_start clears the managed identity environment before the server starts.
    counts = Ledger(counts_url(), ledger.token)
    gemini, hook = optional("gemini"), optional("slack")
    allowed = set(filter(None, os.environ.get("AGRI_SLACK_ALERTS", "").split(",")))
    import integrated_start
    from frontend import server
    from services.ops_store import OpsStore

    start = server.main

    def hosted(**kwargs):
        server.Handler = harden(server.Handler, Guard())
        ledger.restore(integrated_start.ROOT / "ops")
        ledger.attach(OpsStore, integrated_start.ROOT / "ops" / "ops.sqlite")
        from frontend import public_access

        public_access.USAGE.durable = DailyCounts(counts)
        print("Daily limits: " + ("stored durably" if public_access.USAGE.durable.ok else
                                  "store unavailable, model calls closed until it recovers"), flush=True)
        if gemini and os.environ.get("AGRIINTEL_FREE_PROJECT_CONFIRMED") == "1":
            enable_gemini(gemini)
            guard_gemini(public_access.USAGE)
        if hook and allowed:
            authorize_slack(hook, allowed)
        public_url = os.environ.get("AGRI_PUBLIC_URL") or "https://" + os.environ["AGRI_HTTPS_HOST"]
        if enable_briefing(hook, public_url, os.environ.get("AGRI_SLACK_BRIEFING", "0")):
            print("Slack briefing: enabled", flush=True)
        start(**kwargs)

    server.main = hosted
    integrated_start.main()


if __name__ == "__main__":
    main()
