import time
from datetime import date

from contracts.models import InvestigationResult, Scope, ValidationResult
from tests.ui.fixture_results import fixture_investigation
from ui import copilot

SCOPE = Scope(as_of_date=date(2026, 10, 31))


def test_missing_workflow_is_reported_not_raised():
    assert copilot.run("q", SCOPE, investigate=None).status in ("unavailable", "ok")  # real package may be present
    assert copilot.Outcome("unavailable").result is None


def test_ok_error_and_timeout_paths_never_raise():
    ok = copilot.run("why", SCOPE, investigate=lambda q, s, i: fixture_investigation())
    assert ok.status == "ok" and ok.result.route == "investigation"

    def boom(q, s, i):
        raise RuntimeError("Gemini failed key=" + "AIza" + "Sy" + "X" * 20)
    err = copilot.run("why", SCOPE, investigate=boom)
    assert err.status == "error" and "AIza" not in err.message and "RuntimeError" in err.message

    slow = copilot.run("why", SCOPE, timeout_s=0.1, investigate=lambda q, s, i: time.sleep(1))
    assert slow.status == "timeout" and "retry" in slow.message.lower()


def test_blank_question_is_rejected_before_calling_the_backend():
    called = []
    out = copilot.run("  ", SCOPE, investigate=lambda *a: called.append(1))
    assert out.status == "error" and not called


def test_stale_result_is_detected_by_data_build_and_index_ids_are_ignored():
    res = fixture_investigation()
    assert "fixture_build_1" in copilot.stale_reason(res, "newer_build")
    assert copilot.stale_reason(res, "fixture_build_1") is None
    assert copilot.stale_reason(res, None) is None


def test_entry_point_comes_from_the_environment_and_a_missing_one_is_none(monkeypatch):
    monkeypatch.setenv("AGRIINTEL_INVESTIGATE_ENTRY", "no_such_module_xyz:investigate")
    assert copilot.load_investigate() is None
    monkeypatch.setenv("AGRIINTEL_INVESTIGATE_ENTRY", "os.path:join")
    assert copilot.load_investigate().__name__ == "join"
    monkeypatch.setenv("AGRIINTEL_INVESTIGATE_ENTRY", "os.path:nothing_here")
    assert copilot.load_investigate() is None


def test_progress_uses_only_emitted_messages_and_retains_final_contract():
    received = []

    def backend(q, scope, incident, *, on_progress):
        on_progress("Fetching evidence")
        return fixture_investigation()

    out = copilot.run("why", SCOPE, investigate=backend, on_progress=received.append)
    assert received == ["Fetching evidence"] and out.result == fixture_investigation()
    copilot.run("why", SCOPE, investigate=lambda *args: fixture_investigation(), on_progress=received.append)
    assert received == ["Fetching evidence"]
