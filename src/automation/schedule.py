"""Invoke hourly from the host scheduler. Briefing dates use local civil time, snapshot dates stay fixed."""
import argparse
import fcntl
import json
import os
import uuid
from pathlib import Path
from datetime import datetime, timezone
from tempfile import NamedTemporaryFile
from zoneinfo import ZoneInfo

from automation.alerts import dispatch, from_performance, record_monitoring
from ui import data
from automation import alerts as _alerts, briefing
from automation.briefing import morning_brief
from contracts.models import Scope
from services.ops_store import OpsStore, default_path
from ui.snapshot import load_active


class Briefing:
    """Slack briefing settings. Set `schedule.BRIEFING` only when the owner enabled it (AGRI_SLACK_BRIEFING=1)."""

    def __init__(self, webhook, url="", transport=None):
        self.webhook, self.url, self.transport = webhook, url, transport


BRIEFING = None


def _log(folder, record):
    with (folder / "runs.jsonl").open("a", encoding="utf8") as log:
        log.write(json.dumps(dict(record, logged_at=datetime.now(timezone.utc).isoformat())) + "\n")


def send_briefing(now, feeds=None):
    """Called every minute while the replica is up. Cheap checks first; at most one Slack post per Central date."""
    cfg = BRIEFING
    if not cfg:
        return "disabled"
    if not briefing.due(now):
        return "skipped_not_due"
    store = OpsStore(default_path())
    if briefing.delivered_for(store, now):
        return "duplicate"
    active = load_active()
    if not active:
        raise RuntimeError("No snapshot published")
    try:
        extra = feeds() if feeds else {}
    except Exception:  # noqa: BLE001 - the brief then states what is unavailable
        extra = {}
    facts = briefing.summary(Scope(as_of_date=active.as_of_date), expected_build=active.data_build_id, feeds=extra)
    message = briefing.slack_message(facts, cfg.url)
    briefing.check_blocks(message)
    status = briefing.deliver(store, message, now, active.data_build_id, webhook=cfg.webhook,
                              transport=cfg.transport or _alerts._post, url=cfg.url)
    _log(store.path.parent, {"kind": "briefing", "started": now.isoformat(), "status": status, "build": active.data_build_id})
    return status


def briefing_status(root, store=None):
    """What the app shows about the morning briefing. Built from the ledger, runs.jsonl and brief files only."""
    ops = Path(root) / "ops"
    out = {"timezone": briefing.ZONE, "schedule": briefing.SCHEDULE, "last_run": None, "last_status": None,
           "delivered_to_slack": None, "delivery_detail": "", "latest_brief": ""}
    try:
        runs = [json.loads(x) for x in (ops / "runs.jsonl").read_text(encoding="utf8").splitlines() if x.strip()]
        done = [r for r in runs if r.get("kind") != "briefing" and r.get("status") in ("complete", "failed")]
        if done:
            out.update(last_run=done[-1].get("started"), last_status=done[-1]["status"])
    except (OSError, ValueError):
        pass
    try:
        files = sorted(ops.glob("brief-????-??-??.txt"))
        if files and not files[-1].is_symlink():
            out["latest_brief"] = files[-1].read_text(encoding="utf8")[:1500]
    except OSError:
        pass
    try:
        store = store or OpsStore(ops / "ops.sqlite")
        sent = store.notifications(briefing.SUBJECT)
    except Exception:  # noqa: BLE001 - status must never break the dashboard
        sent = []
    if sent:
        n = sent[-1]
        out.update(delivered_to_slack=n["status"] == "sent", delivery_recorded=n["recorded_at"],
                   delivery_detail=f"{n['idempotency_key'].removeprefix('brief:')}: {n['status']} ({n['detail']})")
    elif BRIEFING is None:
        out["delivery_detail"] = "Slack delivery is not enabled. The briefing is prepared in the app only."
    else:
        out["delivery_detail"] = "Slack delivery is enabled. No briefing has been sent yet."
    out["next_scheduled"], out["next_scheduled_text"] = briefing.next_scheduled(datetime.now(timezone.utc))
    return out


def tick(now, zone="America/Chicago", hour=8, send=False, feeds=None):
    if now.utcoffset() is None or not 0 <= hour < 24:
        raise ValueError("Supply an aware time and a valid local hour")
    folder = default_path().parent
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "scheduler.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        entry = {"run_id": uuid.uuid4().hex, "started": now.isoformat(), "retries": 0}

        def record(status):
            with (folder / "runs.jsonl").open("a", encoding="utf8") as log:
                log.write(json.dumps(dict(entry, status=status, logged_at=datetime.now(timezone.utc).isoformat())) + "\n")

        record("started")
        try:
            active = load_active()
            if active:
                entry["build"] = active.data_build_id
            result = _run(now.astimezone(ZoneInfo(zone)), active, hour, send, feeds)
        except Exception as exc:
            entry["error"] = type(exc).__name__
            record("failed")
            raise
        entry.update(result)
        record("failed" if result.get("failed") else "complete")
        return entry


def _run(local, active, hour, send, feeds=None):
    if not active:
        raise RuntimeError("No snapshot published")
    scope = Scope(as_of_date=active.as_of_date)
    store = OpsStore(default_path())
    target = store.path.parent / f"brief-{local.date()}.txt"
    brief = None
    if local.hour >= hour and not target.exists():
        try:
            extra = feeds() if feeds else None
        except Exception:  # noqa: BLE001 - the brief is then the observed summary only
            extra = {} if feeds else None
        brief = morning_brief(scope, expected_build=active.data_build_id, feeds=extra)
    performance = data.dealers(scope)
    alerts = from_performance(performance)
    if load_active() != active or performance.data_build_id != active.data_build_id:
        raise RuntimeError("Snapshot changed during scheduled run")
    if brief:
        with NamedTemporaryFile(mode="w", encoding="utf8", dir=target.parent, delete=False) as f:
            f.write(f"Prepared {local.isoformat()}\n{brief}\n")
        try:
            os.link(f.name, target)
        except FileExistsError:
            pass
        finally:
            os.unlink(f.name)
    record_monitoring(store, performance, alerts)
    if send and not os.getenv("SLACK_WEBHOOK_URL"):
        raise RuntimeError("Slack delivery requested without a webhook")
    counts = dispatch(alerts, store) if send else {"local": len(alerts)}
    return {"run": local.isoformat(), "as_of": str(scope.as_of_date), "build": active.data_build_id, **counts}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zone", default="America/Chicago")
    parser.add_argument("--hour", type=int, default=8)
    parser.add_argument("--send-slack", action="store_true")
    args = parser.parse_args()
    result = tick(datetime.now(timezone.utc), args.zone, args.hour, args.send_slack)
    print(result)
    if result.get("failed"):
        raise SystemExit(1)
