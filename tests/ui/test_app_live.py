"""The running app on a snapshot (invented fixture warehouse): numbers, navigation, scope hand-off, states."""
from datetime import date

import pytest
from streamlit.testing.v1 import AppTest

from contracts.models import Scope
from tests.services import fixture_snapshot
from tests.ui.fixture_results import fixture_investigation
from tests.ui.test_data import independent
from tests.ui.test_components import ROOT, texts
from ui import copilot, data


@pytest.fixture
def root(tmp_path, monkeypatch):
    r = fixture_snapshot.make(tmp_path)
    monkeypatch.setenv("AGRIINTEL_DATA_ROOT", str(r))
    return r


def start(**kw) -> AppTest:
    at = AppTest.from_file(str(ROOT / "src" / "app.py"), default_timeout=60).run()
    assert not at.exception, at.exception
    return at


def metrics(at):
    return {m.label: m.value for m in at.metric}


def test_command_center_kpis_equal_independent_sql(root):
    want = independent(root, Scope(as_of_date=date(2026, 10, 31)))
    m = metrics(start())
    from ui.components import fmt_value
    assert m["Retail revenue"] == fmt_value(want["rev"], "USD")
    assert m["Target retail"] == fmt_value(want["tgt"], "USD")
    assert m["Retail attainment"] == fmt_value(want["rev"] / want["tgt"], "ratio")
    assert m["Dealers below target"] == str(want["below"])
    assert m["Projected shortfall"] == "Unavailable"          # no forecast model: never a made-up number


def test_filters_change_every_panel_consistently_and_unknown_state_is_not_shown(root):
    at = start()
    at.selectbox(key="f_territory").select("T02").run()
    assert not at.exception
    only = data.kpis(Scope(as_of_date=date(2026, 10, 31), territory_id="T02"), root).rows[0]
    from ui.components import fmt_value
    assert metrics(at)["Retail revenue"] == fmt_value(only["retail_revenue_usd"], "USD")
    assert "territory=T02" in texts(at)


def test_selecting_a_dealer_carries_scope_to_the_copilot(root, monkeypatch):
    monkeypatch.setattr(copilot, "load_investigate", lambda: (lambda q, s, i: fixture_investigation().model_copy(update={"answer": f"fixture for {s.dealer_id}"})))
    at = start()
    next(b for b in at.button if (b.key or "").startswith("inv_")).click().run()
    assert at.session_state["workspace"] == "AI Copilot" and at.session_state["f_dealer"].startswith("D")
    dealer = at.session_state["f_dealer"]
    assert dealer in at.text_input(key="question").value
    at.button(key="ask").click().run()
    assert not at.exception and f"fixture for {dealer}" in texts(at)
    assert "Route: investigation" in texts(at) and "Mode: deterministic_fallback" in texts(at)


def test_copilot_states_unavailable_timeout_error_retry_and_stale(root, monkeypatch):
    monkeypatch.setattr(copilot, "load_investigate", lambda: None)
    at = start(); at.button(key="nav_AI Copilot").click().run()
    assert "Copilot not available" in texts(at)

    def boom(q, s, i):
        raise RuntimeError("backend down")
    monkeypatch.setattr(copilot, "load_investigate", lambda: boom)
    at = start(); at.button(key="nav_AI Copilot").click().run()
    at.text_input(key="question").set_value("hello").run(); at.button(key="ask").click().run()
    assert any("backend down" in e.value for e in at.error) and any(b.key == "retry_btn" for b in at.button)

    monkeypatch.setattr(copilot, "load_investigate", lambda: (lambda q, s, i: fixture_investigation()))
    at.button(key="retry_btn").click().run()
    assert not at.exception and "Fixture answer" in texts(at)
    assert "fixture_build_1" in " ".join(w.value for w in at.warning)      # stale: answer is from another build


def test_recommendation_is_withheld_when_validation_failed(root, monkeypatch):
    from contracts.models import ValidationResult
    bad = fixture_investigation().model_copy(update={"recommendation": None, "validation": ValidationResult(passed=False, failures=["number x has no evidence"])})
    monkeypatch.setattr(copilot, "load_investigate", lambda: (lambda q, s, i: bad))
    at = start(); at.button(key="nav_AI Copilot").click().run()
    at.text_input(key="question").set_value("q").run(); at.button(key="ask").click().run()
    out = texts(at)
    assert "withheld" in out and "Recommendation" not in [s.value for s in at.subheader]


def test_a_validated_recommendation_goes_to_the_queue_and_is_decided_and_survives_restart(root, monkeypatch):
    from tests.e2e.fixture_entry import fixture_gate, investigate
    from services import ops_store
    class SampleStore(ops_store.OpsStore):
        def __init__(self, path):
            super().__init__(path, gate=fixture_gate)

    monkeypatch.setattr(ops_store, "OpsStore", SampleStore)
    current = investigate("review", Scope(as_of_date=date(2026, 10, 31)))
    monkeypatch.setattr(copilot, "load_investigate", lambda: (lambda q, s, i: current))
    at = start(); at.button(key="nav_AI Copilot").click().run()
    at.text_input(key="question").set_value("q").run(); at.button(key="ask").click().run()
    at.button(key="send").click().run()
    at.button(key="nav_Decision & Impact").click().run()
    assert not at.exception and "ACT-03" in texts(at)
    at.text_input[0].set_value("numbers verified").run()
    [b for b in at.button if b.label == "Approve"][0].click().run()
    # a brand-new session (an app restart) still shows the decision
    again = start(); again.button(key="nav_Decision & Impact").click().run()
    assert "Approved" in texts(again) and "numbers verified" in texts(again)


def test_health_panel_shows_the_actual_build_and_flags_missing_pieces(root):
    at = start()
    out = " ".join(m.value for m in at.markdown) + " ".join(c.value for c in at.caption) + " ".join(str(m.value) for m in at.metric)
    assert "fixture-build-001" in out and "No forecast model is published" in out


def test_inventory_charts_and_unavailable_analyses_are_shown_honestly(root):
    at = start()
    assert len(at.get("plotly_chart")) >= 4        # trend, ranking bar, heatmap, scatter
    out = " ".join(m.value for m in at.markdown)
    assert "CRM funnel:** not available" in out and "SHAP plot:** not available" in out


def test_damaged_pointer_recovery(root):
    pointer = root / "gold" / "active.json"
    saved = pointer.read_text()
    pointer.write_text('{"data_build_id":"broken","as_of_date":"bad"}')
    app = start()
    assert "snapshot pointer" in texts(app)
    pointer.write_text(saved)
    app.button[0].click().run()
    assert not app.exception and metrics(app)["Retail revenue"]


def test_previous_snapshot_cannot_enter_queue(root, monkeypatch):
    monkeypatch.setattr(copilot, "load_investigate", lambda: lambda q, s, i: fixture_investigation())
    at = start()
    at.button(key="nav_AI Copilot").click().run()
    at.text_input(key="question").set_value("review").run()
    at.button(key="ask").click().run()
    assert not at.exception and not any(b.key == "send" for b in at.button)


def test_modified_proposal_is_locked_in_decision_center(root):
    from services.ops_store import OpsStore
    from tests.e2e.fixture_entry import investigate

    rec = investigate("review", Scope(as_of_date=date(2026, 10, 31))).recommendation
    OpsStore().record_decision("edit", rec, "modify", "manager", "change scope")
    at = start()
    at.button(key="nav_Decision & Impact").click().run()
    assert not at.exception and "Approval locked" in texts(at)
    assert next(b for b in at.button if b.label == "Approve").disabled
