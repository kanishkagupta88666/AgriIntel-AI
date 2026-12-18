"""Task 3: components take contract types. Fixtures are invented and live only under tests/."""
import ast
import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from ui.components import fmt_value
from ui.snapshot import load_active

ROOT = Path(__file__).resolve().parents[2]


def run(script: str, timeout=20) -> AppTest:
    at = AppTest.from_string(script, default_timeout=timeout).run()
    assert not at.exception, at.exception
    return at


def texts(at):
    parts = [m.value for m in at.text] + [m.value for m in at.markdown] + [m.value for m in at.caption] + [m.value for m in at.error] \
        + [m.value for m in at.warning] + [m.value for m in at.info] + [m.value for m in at.subheader]
    parts += [m.label for m in at.metric] + [str(m.value) for m in at.metric]
    return "\n".join(parts)


def test_value_formatting_never_turns_null_into_zero():
    assert fmt_value(None, "USD") == "n/a"
    assert fmt_value(24_800_000.0, "USD") == "$24.8M"
    assert fmt_value(0.874, "ratio") == "87.4%"
    assert fmt_value(18, None) == "18"


def test_kpi_row_shows_each_value_and_the_null_warning():
    at = run("from tests.ui.fixture_results import fixture_kpis\nfrom ui.components import kpi_row\nkpi_row(fixture_kpis())")
    shown = {m.label: m.value for m in at.metric}
    assert shown["Retail revenue"] == "$24.8M" and shown["Target attainment"] == "n/a" and shown["Dealers at risk"] == "18"
    assert "target is zero or missing" in texts(at)


def test_trend_panel_draws_and_falls_back_to_a_table_on_a_bad_spec():
    ok = run("from tests.ui.fixture_results import fixture_trend\nfrom contracts.models import ChartSpec\nfrom ui.components import trend_panel\n"
             "trend_panel(ChartSpec(chart_type='line', title='t', result_ref='r', x='month', y=['actual_usd']), fixture_trend())")
    assert len(ok.get("plotly_chart")) == 1 and not ok.error
    bad = run("from tests.ui.fixture_results import fixture_trend\nfrom contracts.models import ChartSpec\nfrom ui.components import trend_panel\n"
              "trend_panel(ChartSpec(chart_type='line', title='t', result_ref='r', x='nope', y=['actual_usd']), fixture_trend())")
    assert any("nope" in e.value for e in bad.error) and len(bad.dataframe) == 1 and len(bad.get("plotly_chart")) == 0


def test_priorities_are_ranked_and_selecting_one_carries_its_subject_in_session_state():
    at = run("from tests.ui.fixture_results import fixture_recommendation\nfrom ui.components import priorities\n"
             "priorities([fixture_recommendation(), fixture_recommendation()])")
    assert "01" in texts(at) and "ACT-03" in texts(at)
    at.button[0].click().run()
    assert at.session_state["selected_subject"] == "D0001"


def test_copilot_panel_without_a_result_says_not_available_and_shows_no_numbers():
    at = run("from ui.components import copilot_panel\ncopilot_panel(None)")
    assert "Copilot not available" in texts(at) and not at.metric


def test_copilot_panel_shows_mode_citations_chart_and_a_collapsed_trace():
    at = run("from tests.ui.fixture_results import fixture_investigation\nfrom ui.components import copilot_panel\n"
             "copilot_panel(fixture_investigation('deterministic_fallback'))")
    out = texts(at)
    assert "deterministic_fallback" in out and "Fixture answer" in out and "Fixture doc" in out
    trace = [e for e in at.expander if "trace" in e.label.lower()]
    assert trace and trace[0].proto.expanded is False
    assert "get_sales_metrics" in "".join(m.value for m in trace[0].markdown) + "".join(c.value for c in trace[0].code)


def test_copilot_panel_refuses_to_draw_a_chart_whose_result_is_missing():
    at = run("from tests.ui.fixture_results import fixture_investigation\nfrom ui.components import copilot_panel\n"
             "r = fixture_investigation().model_copy(update={'results': {}})\ncopilot_panel(r)")
    assert any("r1" in e.value for e in at.error)


def test_review_panel_saves_a_decision_and_a_double_click_is_idempotent(tmp_path):
    db = str(tmp_path / "ops.sqlite").replace("\\", "/")
    script = ("from tests.ui.fixture_results import fixture_recommendation\nfrom tests.ui.test_ops_store import OpsStore\n"
              f"from ui.components import review_panel\nreview_panel(fixture_recommendation(), OpsStore({db!r}), 'regional_manager')")
    at = run(script)
    at.text_input[0].set_value("numbers verified").run()
    [b for b in at.button if b.label == "Approve"][0].click().run()
    from services.ops_store import OpsStore, proposal_id_for
    from tests.ui.fixture_results import fixture_recommendation
    store = OpsStore(db)
    hist = store.history(proposal_id_for(fixture_recommendation()))
    assert [h.to_state for h in hist] == ["Approved"] and hist[0].reason == "numbers verified"
    at.run()
    assert len(store.history(proposal_id_for(fixture_recommendation()))) == 1


def test_review_panel_blocks_approval_of_an_infeasible_recommendation():
    at = run("from tests.ui.fixture_results import fixture_recommendation\nfrom ui.components import review_panel\n"
             "review_panel(fixture_recommendation('infeasible'), None, 'regional_manager')")
    assert all(b.disabled for b in at.button if b.label == "Approve")


def test_filters_build_a_scope_from_the_snapshot_options():
    at = run("import streamlit as st\nfrom datetime import date\nfrom ui.components import scope_filters\n"
             "s = scope_filters(date(2026, 10, 31), ['T01', 'T02'], ['D1'], ['Tractors'])\nst.session_state['scope'] = s.model_dump_json()")
    at.selectbox[0].select("T02").run()
    assert json.loads(at.session_state["scope"])["territory_id"] == "T02"
    assert json.loads(at.session_state["scope"])["as_of_date"] == "2026-10-31"


# ---- the running app never shows fixture data
def test_snapshot_pointer_with_null_ids_or_missing_file_is_not_available(tmp_path):
    assert load_active(tmp_path) is None
    (tmp_path / "gold").mkdir()
    (tmp_path / "gold" / "active.json").write_text(json.dumps({"data_build_id": None, "as_of_date": None}))
    assert load_active(tmp_path) is None
    (tmp_path / "gold" / "active.json").write_text(json.dumps({"data_build_id": "b1", "as_of_date": "2026-10-31"}))
    assert load_active(tmp_path).data_build_id == "b1"


def test_the_app_with_no_snapshot_says_so_in_every_workspace_and_shows_no_numbers(tmp_path, monkeypatch):
    monkeypatch.setenv("AGRIINTEL_DATA_ROOT", str(tmp_path))
    at = AppTest.from_file(str(ROOT / "src" / "app.py"), default_timeout=30).run()
    assert not at.exception
    assert "No snapshot published" in texts(at) and "Independent prototype" in texts(at)
    assert len([b for b in at.button if (b.key or "").startswith("nav_")]) == 10
    for name, expect in (("AI Copilot", "Copilot not available"), ("Decision & Impact", "Decision store not available")):
        at.button(key="nav_" + name).click().run()
        assert not at.exception and expect in texts(at)
    assert not at.metric


def test_application_code_never_imports_tests_or_fixtures():
    offenders = []
    for path in [ROOT / "src" / "app.py", *sorted((ROOT / "src" / "ui").glob("*.py")), *sorted((ROOT / "src" / "services").glob("*.py"))]:
        tree = ast.parse(path.read_text())
        for n in ast.walk(tree):
            names = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or ""] if isinstance(n, ast.ImportFrom) else []
            offenders += [f"{path.name}: {m}" for m in names if m.split(".")[0] == "tests" or "fixture" in m]
        if "fixture_" in path.read_text():
            offenders.append(f"{path.name}: mentions fixture_")
    assert offenders == []
