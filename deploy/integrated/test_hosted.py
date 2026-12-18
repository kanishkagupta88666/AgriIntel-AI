"""Exercise the hosted additions against an in-memory blob. No Azure, Gemini or Slack contact."""

import json
import sqlite3
from types import SimpleNamespace

import pytest

from deploy.integrated import hosted_start as hosted
from services.ops_store import OpsStore


class Blob:
    """Azure's conditional-write rules for one blob."""

    def __init__(self):
        self.body, self.version, self.down = None, 0, False

    def call(self, method, body=None, **headers):
        def reply(code, **h):
            return SimpleNamespace(status_code=code, headers=h, content=self.body)

        if self.down:
            return reply(503)
        if method == "GET":
            if self.body is None:
                return reply(404, **{"x-ms-error-code": "BlobNotFound"})
            return reply(200, ETag=str(self.version))
        if headers.get("If-None-Match") == "*" and self.body is not None:
            return reply(409)
        if "If-Match" in headers and headers["If-Match"] != str(self.version):
            return reply(412)
        self.body, self.version = body, self.version + 1
        return reply(201, ETag=str(self.version))


@pytest.fixture
def blob():
    return Blob()


def replica(blob, ops, monkeypatch):
    """A fresh container: empty disk, restore, then attach."""
    ops.mkdir()
    ledger = hosted.Ledger("unused", lambda: "unused")
    ledger._call = blob.call
    ledger.restore(ops)
    store = type("Store", (OpsStore,), {})
    ledger.attach(store, ops / "ops.sqlite")
    return ledger, store(ops / "ops.sqlite")


def note(store, key):
    return store.log_notification(key, "local", "D1", "warning", "detected", "x", "b")


def test_ledger_and_receipt_trace_survive_replacement(blob, tmp_path, monkeypatch):
    _, store = replica(blob, tmp_path / "a", monkeypatch)
    trace = "a" * 32
    (tmp_path / "a/traces").mkdir()
    (tmp_path / "a/traces" / (trace + ".json")).write_text(json.dumps({"ok": 1}))
    (tmp_path / "a/traces" / ("b" * 32 + ".json")).write_text("unreferenced")
    with store._tx() as con:
        con.execute("INSERT INTO investigation_receipts VALUES ('p', ?, '{}')", (trace,))
    assert store.claim_delivery("alert")
    _, later = replica(blob, tmp_path / "b", monkeypatch)
    assert not later.claim_delivery("alert")
    assert [p.name for p in (tmp_path / "b/traces").iterdir()] == [trace + ".json"]


def test_reads_and_rollbacks_do_not_upload(blob, tmp_path, monkeypatch):
    _, store = replica(blob, tmp_path / "a", monkeypatch)
    note(store, "one")
    version = blob.version
    store.notifications()
    with pytest.raises(sqlite3.IntegrityError):
        with store._tx() as con:
            con.execute("DELETE FROM notification_log")
    assert blob.version == version


def test_outage_is_never_acknowledged_and_recovers(blob, tmp_path, monkeypatch):
    ledger, store = replica(blob, tmp_path / "a", monkeypatch)
    blob.down = True
    with pytest.raises(RuntimeError, match="not saved"):
        note(store, "one")
    with pytest.raises(RuntimeError):
        store.notifications()  # unsaved state stays hidden
    blob.down = False
    assert note(store, "one")[1] is False  # the retry finds it and saves it
    assert not ledger.dirty
    assert len(replica(blob, tmp_path / "b", monkeypatch)[1].notifications()) == 1


def test_stale_replica_stops_instead_of_overwriting(blob, tmp_path, monkeypatch):
    _, old = replica(blob, tmp_path / "a", monkeypatch)
    note(old, "one")
    _, new = replica(blob, tmp_path / "b", monkeypatch)
    note(new, "two")
    monkeypatch.setattr(hosted.os, "_exit", lambda code: (_ for _ in ()).throw(SystemExit(code)))
    with pytest.raises(SystemExit):
        note(old, "three")
    keys = [n["idempotency_key"] for n in replica(blob, tmp_path / "c", monkeypatch)[1].notifications()]
    assert keys == ["one", "two"]


@pytest.mark.parametrize("code,error", [(404, "ContainerNotFound"), (403, ""), (500, "")])
def test_unreadable_ledger_stops_startup(code, error, tmp_path):
    ledger = hosted.Ledger("unused", lambda: "unused")
    ledger._call = lambda *_: SimpleNamespace(
        status_code=code, headers={"x-ms-error-code": error}, content=b""
    )
    with pytest.raises(RuntimeError, match="unavailable"):
        ledger.restore(tmp_path)


@pytest.mark.parametrize(
    "url",
    [
        "https://example.blob.core.windows.net/ops/ledger.tar?sig=x",
        "http://example.blob.core.windows.net/ops/ledger.tar",
        "https://example.invalid/ops/ledger.tar",
    ],
)
def test_rejects_other_ledger_locations(url, monkeypatch):
    monkeypatch.setenv("AGRI_LEDGER_URL", url)
    with pytest.raises(ValueError):
        hosted.ledger_url()


def test_slack_sends_only_listed_alerts_once(blob, tmp_path, monkeypatch):
    from automation import alerts, schedule
    from services import ops_store
    from ui import data, snapshot

    _, store = replica(blob, tmp_path / "a", monkeypatch)
    found = [alerts.Alert(d, "critical", 0.4, 1.0, "b", "w") for d in ("D1", "D2")]
    sent = []
    monkeypatch.setattr(schedule, "tick", lambda *a, **k: {"ok": True})
    monkeypatch.setattr(alerts, "from_performance", lambda _: found)
    monkeypatch.setattr(alerts, "_post", lambda url, body: sent.append(body) or 200)
    monkeypatch.setattr(data, "dealers", lambda _: None)
    monkeypatch.setattr(snapshot, "load_active", lambda: SimpleNamespace(as_of_date="2026-09-30"))
    monkeypatch.setattr(ops_store, "OpsStore", lambda _: store)
    hosted.authorize_slack("hook", {"b:D1:critical"})
    assert schedule.tick() == {"ok": True}
    schedule.tick()
    assert len(sent) == 1 and b"D1" in sent[0]


# ---- Exposure hardening: throttling, bounded work and response headers ----------------------------

import http.client
import threading
from http.server import ThreadingHTTPServer

from frontend import public_access
from frontend import server as product_server

PASSWORD = b"p" * 64
HOST = "demo.example.invalid"


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class StubProduct:
    def __init__(self):
        self.entered, self.release = threading.Event(), threading.Event()
        self.hold, self.calls = False, []

    def check(self):
        pass

    def handle(self, path, body, key, session=None):
        self.calls.append((path, key, session))
        if self.hold:
            self.entered.set()
            self.release.wait(10)
        return {"ok": path}


@pytest.fixture
def live():
    """A real frontend Handler behind the wrapper, with a stub product. Returns (call, guard, product)."""
    started = []

    def start(base=product_server.Handler, public=False, usage=None, **limits):
        clock = Clock()
        guard = hosted.Guard(clock=clock, **limits)
        server = ThreadingHTTPServer(("127.0.0.1", 0), hosted.harden(base, guard))
        server.domain, server.protected, server.product = HOST, PASSWORD, StubProduct()
        server.public = public
        if public:
            public_access.attach(server, b"s" * 32, usage)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        started.append(server)

        def call(method, path, *, password=PASSWORD, forwarded=None, body=b'{}', origin="https://" + HOST, extra=None, full=False):
            conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=15)
            headers = {"Host": HOST, "Origin": origin, "X-AgriIntel": "product", **(extra or {})}
            if password is not None:
                token = base64.b64encode(b"review:" + password).decode()
                headers["Authorization"] = "Basic " + token
            if forwarded:
                headers["X-Forwarded-For"] = forwarded
            if method == "POST":
                headers["Content-Type"] = "application/json"
            conn.request(method, path, body if method == "POST" else None, headers)
            r = conn.getresponse()
            data = r.read()
            result = (r.status, {k.lower(): v for k, v in r.getheaders()}, data)
            if full:
                result += (r.getheader("Set-Cookie"),)
            conn.close()
            return result

        return call, guard, server, clock

    yield start
    for server in started:
        server.shutdown()
        server.server_close()


import base64  # noqa: E402


def test_security_headers_on_every_kind_of_response(live):
    call, *_ = live()
    for status, headers, _ in (
        call("GET", "/healthz", password=None),
        call("GET", "/", password=None),
        call("GET", "/"),
        call("POST", "/api/dashboard"),
    ):
        assert headers["x-content-type-options"] == "nosniff"
        assert headers["x-frame-options"] == "DENY"
        assert headers["referrer-policy"] == "no-referrer"
        assert headers["strict-transport-security"].startswith("max-age=")
        assert "python" not in headers["server"].lower()


def test_healthz_is_open_status_only_and_cached(live):
    call, guard, server, clock = live()
    checks = []
    server.product.check = lambda: checks.append(1)
    first = call("GET", "/healthz", password=None)
    assert first[0] == 200 and first[2] == b""
    for _ in range(5):
        call("GET", "/healthz", password=None)
    assert len(checks) == 1
    clock.now += 60
    call("GET", "/healthz", password=None)
    assert len(checks) == 2


def test_failed_signins_are_throttled_per_client(live):
    call, *_ = live(client_failures=3)
    bad = dict(password=b"wrong", forwarded="9.9.9.9")
    assert [call("GET", "/", **bad)[0] for _ in range(3)] == [401, 401, 401]
    status, headers, _ = call("GET", "/", **bad)
    assert status == 429 and int(headers["retry-after"]) > 0
    assert call("GET", "/api/x", **{**bad, "password": PASSWORD})[0] == 429  # blocked client
    assert call("GET", "/", password=b"wrong", forwarded="8.8.8.8")[0] == 401  # others unaffected


def test_client_is_the_last_forwarded_entry(live):
    call, *_ = live(client_failures=2)
    for spoof in ("1.1.1.1", "2.2.2.2"):
        call("GET", "/", password=b"w", forwarded=f"{spoof}, 7.7.7.7")
    assert call("GET", "/", password=b"w", forwarded="3.3.3.3, 7.7.7.7")[0] == 429
    assert call("GET", "/", password=b"w", forwarded="7.7.7.7, 6.6.6.6")[0] == 401


def test_block_expires(live):
    call, _, _, clock = live(client_failures=1, client_window=60)
    assert call("GET", "/", password=b"w", forwarded="9.9.9.9")[0] == 401
    assert call("GET", "/", password=b"w", forwarded="9.9.9.9")[0] == 429
    clock.now += 61
    assert call("GET", "/", password=b"w", forwarded="9.9.9.9")[0] == 401


def test_global_failure_limit_never_blocks_the_correct_password(live):
    call, *_ = live(global_failures=4, client_failures=100)
    for i in range(3):
        assert call("GET", "/", password=b"w", forwarded=f"10.0.0.{i}")[0] == 401
    status, headers, _ = call("GET", "/", password=b"w", forwarded="10.0.1.1")
    assert status == 429 and "retry-after" in headers
    assert call("GET", "/", forwarded="10.0.1.2")[0] == 200


def test_throttle_memory_is_bounded(live):
    _, guard, *_ = live(max_clients=5)
    for i in range(200):
        guard.failed(f"10.0.{i}.1")
        guard.api_allowed(f"10.1.{i}.1")
    assert len(guard.failures) <= 5 and len(guard.requests) <= 5


def test_api_requests_are_rate_limited_per_client(live):
    call, *_ = live(api_rate=3)
    assert [call("POST", "/api/dashboard", forwarded="5.5.5.5")[0] for _ in range(3)] == [200] * 3
    status, headers, _ = call("POST", "/api/dashboard", forwarded="5.5.5.5")
    assert status == 429 and "retry-after" in headers
    assert call("POST", "/api/dashboard", forwarded="4.4.4.4")[0] == 200
    assert call("GET", "/", forwarded="5.5.5.5")[0] == 200  # pages are not API calls


def test_concurrent_requests_are_bounded_and_health_stays_available(live):
    call, guard, server, _ = live(concurrent=1)
    server.product.hold = True
    first = []
    t = threading.Thread(target=lambda: first.append(call("POST", "/api/dashboard", forwarded="1.2.3.4")))
    t.start()
    assert server.product.entered.wait(10)
    status, headers, _ = call("POST", "/api/dashboard", forwarded="1.2.3.5")
    assert status == 503 and "retry-after" in headers
    assert call("GET", "/healthz", password=None)[0] == 200
    server.product.release.set()
    t.join(10)
    assert first[0][0] == 200
    assert call("POST", "/api/dashboard", forwarded="1.2.3.6")[0] == 200


def test_wrapper_accepts_a_newer_handler_and_rejects_an_incompatible_one(live):
    class Newer(product_server.Handler):
        extra = "new field"

        def do_GET(self):
            super().do_GET()

    call, *_ = live(base=Newer)
    assert call("GET", "/healthz", password=None)[0] == 200
    assert call("GET", "/", password=None)[0] == 401
    with pytest.raises(TypeError, match="authorized"):
        hosted.harden(type("Old", (), {"do_GET": 1, "do_POST": 1}), hosted.Guard())


def test_slack_message_is_labelled_as_a_synthetic_test(blob, tmp_path, monkeypatch):
    from automation import alerts, schedule
    from services import ops_store
    from ui import data, snapshot

    _, store = replica(blob, tmp_path / "a", monkeypatch)
    sent = []
    monkeypatch.setattr(schedule, "tick", lambda *a, **k: None)
    monkeypatch.setattr(alerts, "from_performance", lambda _: [alerts.Alert("D1", "critical", 0.4, 1.0, "b", "w")])
    monkeypatch.setattr(alerts, "_post", lambda url, body: sent.append(json.loads(body)["text"]) or 200)
    monkeypatch.setattr(data, "dealers", lambda _: None)
    monkeypatch.setattr(snapshot, "load_active", lambda: SimpleNamespace(as_of_date="2026-09-30"))
    monkeypatch.setattr(ops_store, "OpsStore", lambda _: store)
    hosted.authorize_slack("hook", {"b:D1:critical"})
    schedule.tick()
    schedule.tick()
    assert len(sent) == 1
    assert sent[0].startswith("SYNTHETIC DEMONSTRATION TEST") and "CRITICAL: dealer D1" in sent[0]


def test_requests_without_credentials_are_not_failed_guesses(live):
    call, *_ = live(client_failures=2, global_failures=2)
    assert [call("GET", "/", password=None, forwarded="9.9.9.9")[0] for _ in range(6)] == [401] * 6
    assert call("GET", "/", forwarded="9.9.9.9")[0] == 200


def test_keys_from_secret_variables_become_private_files_and_leave_the_environment(tmp_path, monkeypatch):
    monkeypatch.setattr(hosted, "KEYS", tmp_path)
    for name, value in (("VIEWER", "v" * 64), ("SLACK", "hook")):
        monkeypatch.setenv(f"AGRI_KEY_{name}", value)
    hosted.materialize()
    assert (tmp_path / "viewer").read_text() == "v" * 64 and (tmp_path / "slack").read_text() == "hook"
    assert not (tmp_path / "gemini").exists()
    assert oct((tmp_path / "viewer").stat().st_mode & 0o777) == "0o600"
    assert not [k for k in hosted.os.environ if k.startswith("AGRI_KEY_")]


# ---- Public mode: no sign-in, anonymous sessions, bounded usage ---------------------------------------

def test_public_pages_and_api_need_no_credentials_and_issue_a_session_cookie(live):
    call, _, server, _ = live(public=True)
    status, _, body, cookie = call("GET", "/", password=None, full=True)
    assert status == 200 and b'id="root"' in body
    assert "HttpOnly" in cookie and "Secure" in cookie and "SameSite=Strict" in cookie and "Max-Age=7200" in cookie
    token = cookie.split(";")[0].split("=", 1)[1]
    assert call("POST", "/api/dashboard", password=None, extra={"Cookie": "agri_session=" + token})[0] == 200
    assert server.product.calls[-1][2] == token.split(".")[0]  # the verified session id, not the signature
    status, _, _, fresh = call("POST", "/api/dashboard", password=None, full=True)
    assert status == 200 and fresh and server.product.calls[-1][2]  # no cookie: one is issued and used
    forged = "agri_session=" + token.split(".")[0] + ".0" * 16
    call("POST", "/api/dashboard", password=None, extra={"Cookie": forged})
    assert server.product.calls[-1][2] != token.split(".")[0]


def test_public_mode_keeps_origin_header_and_endpoint_checks(live):
    call, _, server, _ = live(public=True)
    assert call("POST", "/api/dashboard", password=None, origin="https://evil.invalid")[0] == 403
    assert call("POST", "/api/admin", password=None)[0] == 403
    assert call("POST", "/api/dashboard", password=None, body=b"x" * 20000)[0] == 413
    assert not server.product.calls


def test_review_key_passes_through_and_public_calls_never_reach_slack(live, monkeypatch):
    from automation import alerts

    sent = []
    monkeypatch.setattr(alerts, "_post", lambda *a: sent.append(a) or 200)
    call, _, server, _ = live(public=True)
    for path in ("/api/decision", "/api/submit", "/api/ask", "/api/scenario", "/api/cancel"):
        assert call("POST", path, password=None)[0] == 200
    call("POST", "/api/decision", password=None, extra={"X-Review-Key": "k" * 64})
    assert [c[1] for c in server.product.calls[:5]] == [""] * 5 and server.product.calls[-1][1] == "k" * 64
    assert not sent


def test_ask_caps_return_429_with_plain_message(live):
    usage = public_access.Usage(per_min=2, per_hour=100, daily_asks=3)
    call, _, server, _ = live(public=True, usage=usage)
    cookie = {"Cookie": "agri_session=" + call("GET", "/", password=None, full=True)[3].split(";")[0].split("=", 1)[1]}
    assert [call("POST", "/api/ask", password=None, extra=cookie)[0] for _ in range(2)] == [200, 200]
    status, headers, body = call("POST", "/api/ask", password=None, extra=cookie)[:3]
    assert status == 429 and int(headers["retry-after"]) > 0 and b"Too many questions" in body
    assert call("POST", "/api/ask", password=None, forwarded="3.3.3.3")[0] == 200  # another session and client
    status, _, body = call("POST", "/api/ask", password=None, forwarded="4.4.4.4")[:3]
    assert status == 429 and b"daily question limit" in body  # global daily cap
    assert call("POST", "/api/dashboard", password=None)[0] == 200  # browsing is not an ask


def test_llm_budget_flag_and_daily_rollover():
    clock = Clock()
    usage = public_access.Usage(clock=clock, daily_llm=2, daily_asks=1)
    assert usage.llm_budget_ok()
    usage.note_llm_call(2)
    assert not usage.llm_budget_ok()
    assert usage.check("ask", "s", "c")[0] and not usage.check("ask", "s2", "c2")[0]
    clock.now += 86400
    assert usage.llm_budget_ok() and usage.check("ask", "s", "c")[0]


def test_llm_answers_are_counted_from_the_response_mode(live):
    usage = public_access.Usage(daily_llm=1)
    call, _, server, _ = live(public=True, usage=usage)
    server.product.handle = lambda *a, **k: {"mode": "llm"}
    call("POST", "/api/ask", password=None)
    assert not usage.llm_budget_ok()


def test_session_table_is_capped_and_expires():
    clock = Clock()
    s = public_access.Sessions(b"k" * 32, clock=clock, limit=3, ttl=100)
    ids = [s.issue() for _ in range(5)]
    for sid, token in ids:
        assert s.verify(token) == sid
    assert len(s.seen) == 3
    clock.now += 101
    assert s.verify(ids[-1][1]) is None  # lifetime ends with the cookie
    assert len(ids[0][0]) >= 32  # at least 128 bits of randomness


def test_dashboard_carries_briefing_status_without_a_run(live, tmp_path):
    call, _, server, _ = live(public=True)
    server.product.root = tmp_path
    server.product.handle = lambda *a, **k: {"build": "b"}
    status = json.loads(call("POST", "/api/dashboard", password=None)[2])["briefing_status"]
    assert status["timezone"] == "America/Chicago" and status["last_run"] is None
    assert status["delivered_to_slack"] is None and status["next_scheduled_text"].endswith(("CST", "CDT"))


def test_hosted_briefing_is_off_unless_flagged_and_needs_a_webhook():
    from automation import schedule

    assert hosted.enable_briefing("hook", "https://x", "0") is False and schedule.BRIEFING is None
    assert hosted.enable_briefing("", "https://x", "1") is False and schedule.BRIEFING is None
    try:
        assert hosted.enable_briefing("hook", "https://x", "1") and schedule.BRIEFING.url == "https://x"
    finally:
        schedule.BRIEFING = None


def test_visitor_sandbox_is_never_uploaded_even_while_the_owner_save_is_pending(blob, tmp_path, monkeypatch):
    """Regression: the durable wrapper once covered every store, so a visitor's practice ledger was uploaded in place of
    the owner ledger, or failed on its missing trace files and blocked that visitor's dashboard and submissions."""
    ledger, owner = replica(blob, tmp_path / "a", monkeypatch)
    note(owner, "owner-only")
    version, body = blob.version, blob.body
    sandbox = type(owner)(tmp_path / "visitor" / "ops.sqlite")
    with sandbox._tx() as con:  # a receipt whose trace file does not exist, as in a visitor's sandbox
        con.execute("INSERT INTO investigation_receipts VALUES ('p', ?, '{}')", ("c" * 32,))
    ledger.dirty = True  # an owner save is pending
    note(sandbox, "visitor")
    assert len(sandbox.notifications()) == 1
    assert (blob.version, blob.body) == (version, body)
    note(owner, "owner-two")  # the owner ledger still saves, and only the owner ledger
    assert not ledger.dirty
    assert {n["idempotency_key"] for n in replica(blob, tmp_path / "b", monkeypatch)[1].notifications()} == {"owner-only", "owner-two"}




def counts(blob, day="2026-12-18"):
    store = hosted.DailyCounts(SimpleNamespace(_call=blob.call),
                               clock=lambda: hosted.datetime.fromisoformat(day + "T12:00:00+00:00"))
    return store


def test_daily_counts_survive_a_restart_and_reset_each_day(blob):
    first = counts(blob)
    assert first.ok and first.add("asks") and first.add("llm") and first.add("llm")
    restarted = counts(blob)
    assert restarted.count("asks") == 1 and restarted.count("llm") == 2
    assert counts(blob, "2026-12-19").count("llm") == 0


def test_model_calls_fail_closed_at_the_cap_and_when_counts_cannot_be_stored(blob):
    from frontend.public_access import Usage

    usage = Usage(daily_llm=2, daily_asks=5)
    usage.durable = counts(blob)
    assert usage.reserve_llm_call() and usage.reserve_llm_call()
    assert not usage.reserve_llm_call() and not usage.llm_budget_ok()
    usage.durable = counts(blob)  # a restart keeps the cap closed
    assert not usage.reserve_llm_call()
    blob.down = True
    fresh = Usage(daily_llm=50)
    fresh.durable = counts(blob)
    assert not fresh.durable.ok and not fresh.reserve_llm_call() and not fresh.llm_budget_ok()


def test_daily_question_cap_holds_across_a_restart(blob):
    from frontend.public_access import Usage

    usage = Usage(daily_asks=2, per_min=50, per_hour=50)
    usage.durable = counts(blob)
    assert usage.check("ask", "s1", "c1")[0] and usage.check("ask", "s2", "c2")[0]
    restarted = Usage(daily_asks=2, per_min=50, per_hour=50)
    restarted.durable = counts(blob)
    allowed, _, message = restarted.check("ask", "s3", "c3")
    assert not allowed and "daily question limit" in message


def test_every_gemini_generation_is_counted_first_and_refused_when_closed(blob, monkeypatch):
    import asyncio

    from google.genai import models

    calls = []

    async def fake_async(self, *args, **kwargs):
        calls.append("async")
        return "reply"

    def fake_sync(self, *args, **kwargs):
        calls.append("sync")
        return "reply"

    for name in ("generate_content", "generate_content_stream"):
        monkeypatch.setattr(models.AsyncModels, name, fake_async)
        monkeypatch.setattr(models.Models, name, fake_sync)
    from frontend.public_access import Usage

    usage = Usage(daily_llm=2)
    usage.durable = counts(blob)
    hosted.guard_gemini(usage)
    assert asyncio.run(models.AsyncModels.generate_content(None, model="m")) == "reply"
    assert models.Models.generate_content(None, model="m") == "reply"
    with pytest.raises(hosted.ModelAllowanceClosed):
        asyncio.run(models.AsyncModels.generate_content_stream(None, model="m"))
    assert calls == ["async", "sync"] and counts(blob).count("llm") == 2
