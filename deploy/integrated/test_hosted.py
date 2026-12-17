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
    ledger.attach(store)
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
