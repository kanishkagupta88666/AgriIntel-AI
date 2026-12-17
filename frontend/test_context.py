"""Focused scope, evidence and provider checks. No external requests."""

from pathlib import Path

from frontend import context
from frontend.agent_runtime import enable_free_provider
from frontend.server import Filters


def test_chart_forecast_uses_service_window():
    forecast = {
        "window_start": "2026-11-01",
        "window_end": "2027-01-31",
        "forecast_revenue_usd": 3899109.48,
        "forecast_low_80_usd": 3200000,
        "forecast_high_80_usd": 4600000,
    }
    dash = {
        "feeds": {"forecast": {"rows": [forecast]}},
        "options": {"family": []},
        "build": "test",
        "date": "2026-10-31",
        "period": "2026-08-01 – 2026-10-31",
        "provenance": None,
    }
    chart = {"key": "Retail", "label": "Sales", "layout": {}}

    def ask(q):
        return context.explain(Filters(dealer="D0000"), dash, chart, q)[1]

    response = ask("What is the forecast for the next available period?")
    assert "2027-01-31" in response["answer"] and "80%" in response["answer"]
    assert response["evidence"][0]["records"][0]["forecast_revenue_usd"] == 3899109.48
    for q in (
        "Forecast for D0001",
        "Forecast tomorrow",
        "Next month forecast",
        "What is the profit?",
        "Execute an action",
    ):
        assert ask(q)["route"] == "abstain"


def test_provider_requires_confirmation_and_private_file(monkeypatch, tmp_path):
    for name in (
        "GOOGLE_API_KEY",
        "GEMINI_API_KEY",
        "GOOGLE_GENAI_USE_VERTEXAI",
        "GOOGLE_GEMINI_BASE_URL",
        "AGRIINTEL_FREE_PROJECT_CONFIRMED",
    ):
        monkeypatch.delenv(name, raising=False)
    model = {"gemini-3.1-flash-lite"}
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    assert "not confirmed" in enable_free_provider(model)
    monkeypatch.setenv("AGRIINTEL_FREE_PROJECT_CONFIRMED", "1")
    assert "not verified" in enable_free_provider({"unreviewed"})
    file = tmp_path / ".config/agriintel/gemini-api-key"
    file.parent.mkdir(parents=True)
    file.touch(mode=0o600)
    file.chmod(0o644)
    assert "owner-only" in enable_free_provider(model)
    file.chmod(0o600)
    assert "unavailable" in enable_free_provider(model)
