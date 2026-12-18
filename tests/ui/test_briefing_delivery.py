"""Slack briefing: once per Central date, durable, failures recorded, scheduler window covers 08:00. Fake transport only."""
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from automation import briefing, briefing_slack, schedule
from services.ops_store import OpsStore, default_path
from tests.services import fixture_snapshot

MON_0810_CST = datetime(2026, 12, 14, 14, 10, tzinfo=timezone.utc)   # Mon 08:10 CST
MON_0810_CDT = datetime(2026, 6, 15, 13, 10, tzinfo=timezone.utc)    # Mon 08:10 CDT


@pytest.fixture
def root(tmp_path, monkeypatch):
    root = fixture_snapshot.make(tmp_path)
    monkeypatch.setenv("AGRIINTEL_DATA_ROOT", str(root))
    monkeypatch.setattr(schedule, "BRIEFING", None)
    return root


def sender(sent, code=200):
    return lambda url, body: sent.append(json.loads(body)["text"]) or code


def blocks_sender(sent, code=200):
    return lambda url, body: sent.append(json.loads(body)) or code


def flat(message):
    """All visible text of a Block Kit message, for assertions."""
    out = []
    for b in message["blocks"]:
        out += [b.get("text", {}).get("text", "")] + [f["text"] for f in b.get("fields", [])]
        out += [e["text"] if isinstance(e["text"], str) else e["text"]["text"] for e in b.get("elements", [])]
    return "\n".join(out)


def test_due_only_on_weekday_mornings_in_central_time_including_dst():
    assert briefing.due(MON_0810_CST) and briefing.due(MON_0810_CDT)
    assert not briefing.due(datetime(2026, 12, 14, 13, 59, tzinfo=timezone.utc))   # 07:59 CST
    assert not briefing.due(datetime(2026, 12, 19, 14, 10, tzinfo=timezone.utc))   # Saturday
    assert not briefing.due(datetime(2026, 12, 14, 18, 0, tzinfo=timezone.utc))    # 12:00 CST, too late


def test_cron_window_in_bicep_covers_the_briefing_hour_in_chicago():
    bicep = (Path(__file__).parents[2] / "deploy/integrated/azure/app.bicep").read_text()
    start = re.search(r"param cronStart string = '(\d+) (\d+) \* \* ([\d-]+)'", bicep)
    end = re.search(r"param cronEnd string = '(\d+) (\d+) \* \* ([\d-]+)'", bicep)
    assert "param cronTimezone string = 'America/Chicago'" in bicep and "timezone: cronTimezone" in bicep
    assert start.group(3) == end.group(3) == "1-5"
    opens, closes = int(start.group(2)) * 60 + int(start.group(1)), int(end.group(2)) * 60 + int(end.group(1))
    assert opens < briefing.HOUR * 60 < closes and closes - opens <= 30
    assert "param slackBriefing bool = true" in bicep and "cooldownPeriod" in bicep


def test_sent_once_per_date_then_failure_is_recorded_not_retried(tmp_path):
    store = OpsStore(tmp_path / "o.sqlite")
    sent = []
    args = dict(webhook="https://hooks.invalid/x", transport=sender(sent), url="https://app.invalid")
    assert briefing.deliver(store, "BRIEF", MON_0810_CST, "b1", **args) == "sent"
    assert briefing.deliver(store, "BRIEF", MON_0810_CST, "b1", **args) == "duplicate"
    assert briefing.deliver(store, "BRIEF", MON_0810_CST.replace(minute=40), "b1", **args) == "duplicate"
    assert len(sent) == 1 and sent[0].startswith("AgriIntel Daily Briefing\nSYNTHETIC DEMONSTRATION DATA")
    assert "https://app.invalid" in sent[0] and "hooks.invalid" not in sent[0]
    nxt = MON_0810_CST.replace(day=15)

    def boom(url, body):
        raise OSError("down")
    assert briefing.deliver(store, "BRIEF", nxt, "b1", **{**args, "transport": boom}) == "failed"
    assert briefing.deliver(store, "BRIEF", nxt, "b1", **args) == "duplicate" and len(sent) == 1
    rows = store.notifications(briefing.SUBJECT)
    assert [(r["status"], r["detail"]) for r in rows] == [("sent", "HTTP 200"), ("failed", "OSError")]
    assert "hooks" not in json.dumps(rows)
    assert briefing.deliver(store, "B", MON_0810_CST.replace(day=19), "b1", **args) == "skipped_not_due"
    assert briefing.deliver(store, "B", nxt.replace(day=16), "b1", **{**args, "webhook": ""}) == "skipped_no_webhook"
    assert len(store.notifications(briefing.SUBJECT)) == 2


def test_send_briefing_uses_the_active_snapshot_and_survives_a_new_replica(root):
    sent = []
    assert schedule.send_briefing(MON_0810_CST) == "disabled"
    schedule.BRIEFING = schedule.Briefing("https://hooks.invalid/x", "https://app.invalid", blocks_sender(sent))
    assert schedule.send_briefing(MON_0810_CST.replace(hour=13, minute=0)) == "skipped_not_due"
    assert schedule.send_briefing(MON_0810_CST, lambda: {}) == "sent"
    # A replacement replica restores the same ledger and must not send again.
    assert schedule.send_briefing(MON_0810_CST) == "duplicate" and len(sent) == 1
    briefing.check_blocks(sent[0])
    body = flat(sent[0])
    assert sent[0]["blocks"][0]["text"]["text"] == briefing.TITLE
    assert "Snapshot fixture-build-001" in sent[0]["blocks"][-1]["elements"][0]["text"]   # footer only
    assert "fixture-build-001" not in body.replace(sent[0]["blocks"][-1]["elements"][0]["text"], "")
    assert "Projected shortfalls are not available" in body and briefing.BUTTON in body
    status = schedule.briefing_status(root)
    assert status["delivered_to_slack"] is True and "sent (HTTP 200)" in status["delivery_detail"]
    assert status["timezone"] == "America/Chicago" and status["next_scheduled"].endswith(("-06:00", "-05:00"))
    assert status["next_scheduled_text"].endswith(("CST", "CDT"))


def test_status_never_invents_a_run(tmp_path):
    status = schedule.briefing_status(tmp_path)
    assert status["last_run"] is None and status["delivered_to_slack"] is None and status["latest_brief"] == ""


def test_next_scheduled_skips_weekends_and_follows_dst():
    iso, text = briefing.next_scheduled(datetime(2026, 12, 18, 20, 0, tzinfo=timezone.utc))   # Friday 14:00 CST
    assert iso.startswith("2026-12-21T08:00:00-06:00") and text == "Mon 21 Dec, 08:00 CST"
    assert briefing.next_scheduled(datetime(2026, 7, 1, 12, 0, tzinfo=timezone.utc))[0] == "2026-07-01T08:00:00-05:00"


def test_one_off_test_cli_dry_run_sends_once_and_refuses_repeat(root, monkeypatch, tmp_path):
    out, sent = [], []
    monkeypatch.setenv("AGRI_PUBLIC_URL", "https://app.invalid")
    hookfile = tmp_path / "hook"
    hookfile.write_text("https://hooks.invalid/secret-path")
    ns = lambda **k: SimpleNamespace(dry_run=False, webhook_file=str(hookfile), data_repo=None, **k)  # noqa: E731
    assert briefing_slack.run(SimpleNamespace(dry_run=True, webhook_file=None, data_repo=None), out=out.append) == 0
    preview = json.loads(out[0])
    assert preview["blocks"][0]["text"]["text"] == briefing.TITLE + " (Test)" and not sent
    assert "Synthetic demonstration data" in preview["blocks"][-1]["elements"][0]["text"]
    out.clear()
    assert briefing_slack.run(ns(), blocks_sender(sent), out.append) == 0 and len(sent) == 1
    assert sent[0]["blocks"] and "status=sent detail=HTTP 200 utc=" in out[0]
    out.clear()
    assert briefing_slack.run(ns(), blocks_sender(sent), out.append) == 0 and len(sent) == 1
    assert out[0].startswith("Refused: already sent at ") and "secret-path" not in " ".join(out)
    assert OpsStore(default_path()).notifications(briefing.SUBJECT) == []   # the test never takes a scheduled date


FEEDS = {
    "risks": {"rows": [
        {"dealer_id": "D2", "projected_shortfall_usd": 2.0e6, "risk_probability": 0.9, "window_start": "2026-11-01", "window_end": "2027-01-31"},
        {"dealer_id": "D1", "projected_shortfall_usd": 3.9e6, "risk_probability": 0.992, "window_start": "2026-11-01", "window_end": "2027-01-31"},
        {"dealer_id": "D3", "projected_shortfall_usd": 1.0e6, "risk_probability": None},
        {"dealer_id": "D4", "projected_shortfall_usd": 0.5e6, "risk_probability": 0.5}]},
    "inventory": {"rows": [{"snapshot_date": "2026-10-25", "aged_units": 3, "floorplan_expiring_units": 1},
                           {"aged_units": 0, "floorplan_expiring_units": 0}, {"aged_units": 2, "floorplan_expiring_units": 0}]},
    "growth": {"rows": [{"customer_id": "C1", "expected_value_usd": 1000.0}, {"customer_id": "C2", "expected_value_usd": 500.0}]},
}


def test_block_kit_briefing_uses_the_same_figures_as_the_text_brief(root):
    from contracts.models import Scope
    from ui.snapshot import load_active

    active = load_active()
    scope = Scope(as_of_date=active.as_of_date)
    facts = briefing.summary(scope, expected_build=active.data_build_id, feeds=FEEDS)
    text = briefing.morning_brief(scope, expected_build=active.data_build_id, feeds=FEEDS)
    msg = briefing.slack_message(facts, "https://app.invalid")
    briefing.check_blocks(msg)
    body = flat(msg)
    # Same calculations: every figure the text brief states appears unchanged in the blocks.
    # Left out of the Slack summary for brevity: each lagging dealer's historical dollar gap and the
    # per-customer growth amounts (the owner made individual customer details optional).
    stated = "\n".join(line.split(", gap")[0] for line in text.splitlines() if not line.startswith("- C"))
    for figure in re.findall(r"\$[\d.]+[KMB]?|\d+\.\d%", stated):
        assert figure in body or figure in msg["text"], figure
    assert [r["dealer_id"] for r in facts["risks"]] == ["D1", "D2", "D3"]          # top three by projected shortfall
    assert "D1* · $3.9M short · 99.2% likely to miss" in body and "D3* · $1.0M short\n" in body + "\n"
    assert facts["inventory"]["aged"] == 5 and facts["inventory"]["floorplan"] == 1 and facts["inventory"]["lines"] == 2
    assert "Top 2 modeled parts and service opportunities: *$1.5K*" in body
    assert body.count("1. ") == 1 and "3. Follow up" in body                          # three priorities
    assert "(historical)" in body and "projected Nov – Jan 2027" not in body and "projected Nov 2026 – Jan 2027" in body
    buttons = [b for b in msg["blocks"] if b["type"] == "actions"]
    assert len(buttons) == 1 and buttons[0]["elements"][0]["url"] == "https://app.invalid"
    assert active.data_build_id not in body.replace(msg["blocks"][-1]["elements"][0]["text"], "")
    assert "provisional" in msg["blocks"][-1]["elements"][0]["text"]


def test_block_kit_briefing_states_missing_sections_and_omits_button_without_url(root):
    from contracts.models import Scope
    from ui.snapshot import load_active

    active = load_active()
    msg = briefing.slack_message(briefing.summary(Scope(as_of_date=active.as_of_date), feeds={}), "")
    briefing.check_blocks(msg)
    body = flat(msg)
    assert "Projected shortfalls are not available" in body and "Inventory*\nNot available" in body
    assert "Growth opportunities*\nNot available" in body and not any(b["type"] == "actions" for b in msg["blocks"])
