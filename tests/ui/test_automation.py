from datetime import date, datetime, timezone

import pytest

from automation.alerts import Alert, detect, dispatch
from automation.briefing import morning_brief
from contracts.models import Scope
from services.ops_store import OpsStore
from tests.services import fixture_snapshot
from tests.ui.test_data import independent

NOW = datetime(2026, 11, 2, tzinfo=timezone.utc)
SCOPE = Scope(as_of_date=date(2026, 10, 31))


@pytest.fixture
def root(tmp_path):
    return fixture_snapshot.make(tmp_path)


def test_detect_finds_only_dealers_below_the_thresholds_with_a_target(root):
    alerts = detect(SCOPE, root)
    assert all(a.attainment < 0.8 for a in alerts)
    assert all(a.dealer_id not in ("D0003", "D0004") for a in alerts)     # no usable target: never alerted
    assert [a.severity for a in alerts] == sorted([a.severity for a in alerts], key=lambda s: s != "critical")


def test_dispatch_without_a_webhook_logs_and_never_sends(tmp_path):
    store = OpsStore(tmp_path / "o.sqlite", clock=lambda: NOW)
    calls = []
    a = Alert("D1", "warning", 0.7, 10.0, "b1", "w")
    c = dispatch([a], store, webhook="", transport=lambda u, b: calls.append(u) or 200)
    assert c["not_sent_no_webhook"] == 1 and not calls
    assert dispatch([a], store, webhook="", transport=lambda u, b: 200)["duplicate"] == 1


def test_sent_duplicate_escalation_and_failure(tmp_path):
    store = OpsStore(tmp_path / "o.sqlite", clock=lambda: NOW)
    sent = []
    ok = lambda u, b: sent.append(b) or 200  # noqa: E731
    w, crit = Alert("D1", "warning", 0.7, 10.0, "b1", "w"), Alert("D1", "critical", 0.4, 30.0, "b1", "w")
    assert dispatch([w], store, webhook="https://hooks.invalid/x", transport=ok)["sent"] == 1
    assert dispatch([w], store, webhook="https://hooks.invalid/x", transport=ok)["duplicate"] == 1
    c = dispatch([crit], store, webhook="https://hooks.invalid/x", transport=ok)
    assert c["sent"] == 1 and c["escalated"] == 1 and b"ESCALATED" in sent[-1]
    assert len(sent) == 2
    def boom(u, b):
        raise OSError("down")
    assert dispatch([Alert("D2", "warning", 0.7, 1.0, "b1", "w")], store, webhook="https://hooks.invalid/x", transport=boom)["failed"] == 1
    assert [n["status"] for n in store.notifications("D1")] == ["sent", "sent"]


def test_brief_uses_service_numbers_and_says_what_is_unavailable(root):
    want = independent(root, SCOPE)
    text = morning_brief(SCOPE, root)
    assert "fixture-build-001" in text and "no forecast model published" in text
    assert f"{want['below']} of {want['with_target']} dealers" in text


def test_hourly_tick_once_per_day_without_delivery(root, monkeypatch):
    from automation.schedule import tick
    from services.ops_store import default_path

    monkeypatch.setenv("AGRIINTEL_DATA_ROOT", str(root))
    tick(NOW.replace(hour=12))
    assert not list((root / "ops").glob("brief-*"))
    tick(NOW.replace(hour=15))
    store = OpsStore(default_path())
    history = store.notifications()
    tick(NOW.replace(hour=16))
    assert history == store.notifications()
    assert all(n["channel"] == "local" for n in history)
    brief, = (root / "ops").glob("brief-*")
    assert "fixture-build-001" in brief.read_text() and "09:00:00" in brief.read_text()


def test_job_lock_and_redacted_failure_log(tmp_path, monkeypatch):
    import fcntl
    import json
    from automation.schedule import tick

    monkeypatch.setenv("AGRIINTEL_DATA_ROOT", str(tmp_path))
    with pytest.raises(RuntimeError, match="No snapshot"):
        tick(NOW)
    ops = tmp_path / "ops"
    records = [json.loads(line) for line in (ops / "runs.jsonl").read_text().splitlines()]
    assert [r["status"] for r in records] == ["started", "failed"]
    assert records[0]["run_id"] == records[1]["run_id"] and records[1]["error"] == "RuntimeError"
    with (ops / "scheduler.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with pytest.raises(BlockingIOError):
            tick(NOW)


def test_measured_recovery_and_escalation(root):
    from automation.alerts import from_performance, record_monitoring
    from ui import data

    store = OpsStore(root / "alerts.sqlite")
    perf = data.dealers(SCOPE, root)
    for i, value in enumerate([0.7, 0.4, None, 0.85, 0.9]):
        row = dict(perf.rows[0], retail_attainment=value)
        update = perf.model_copy(update={"data_build_id": str(i), "rows": [row]})
        record_monitoring(store, update, from_performance(update))
    assert [n["status"] for n in store.notifications()] == ["detected", "escalated", "resolved"]
