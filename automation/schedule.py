"""Invoke hourly from the host scheduler. Briefing dates use local civil time, snapshot dates stay fixed."""
import argparse
import fcntl
import json
import os
import uuid
from datetime import datetime, timezone
from tempfile import NamedTemporaryFile
from zoneinfo import ZoneInfo

from automation.alerts import dispatch, from_performance, record_monitoring
from ui import data
from automation.briefing import morning_brief
from contracts.models import Scope
from services.ops_store import OpsStore, default_path
from ui.snapshot import load_active


def tick(now, zone="America/Chicago", hour=8, send=False):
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
            result = _run(now.astimezone(ZoneInfo(zone)), active, hour, send)
        except Exception as exc:
            entry["error"] = type(exc).__name__
            record("failed")
            raise
        entry.update(result)
        record("failed" if result.get("failed") else "complete")
        return entry


def _run(local, active, hour, send):
    if not active:
        raise RuntimeError("No snapshot published")
    scope = Scope(as_of_date=active.as_of_date)
    store = OpsStore(default_path())
    target = store.path.parent / f"brief-{local.date()}.txt"
    brief = None
    if local.hour >= hour and not target.exists():
        brief = morning_brief(scope, expected_build=active.data_build_id)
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
