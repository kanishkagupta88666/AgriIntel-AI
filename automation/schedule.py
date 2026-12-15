"""Invoke hourly from the host scheduler. Briefing dates use local civil time, snapshot dates stay fixed."""
import argparse
import os
from datetime import datetime, timezone
from tempfile import NamedTemporaryFile
from zoneinfo import ZoneInfo

from automation.alerts import detect, dispatch
from automation.briefing import morning_brief
from contracts.models import Scope
from services.ops_store import OpsStore, default_path
from ui.snapshot import load_active


def tick(now, zone="America/Chicago", hour=8, send=False):
    if now.utcoffset() is None or not 0 <= hour < 24:
        raise ValueError("Supply an aware time and a valid local hour")
    local = now.astimezone(ZoneInfo(zone))
    active = load_active()
    if not active:
        raise RuntimeError("No snapshot published")
    scope = Scope(as_of_date=active.as_of_date)
    store = OpsStore(default_path())
    target = store.path.parent / f"brief-{local.date()}.txt"
    brief = None
    if local.hour >= hour and not target.exists():
        brief = morning_brief(scope, expected_build=active.data_build_id)
    alerts = detect(scope)
    if load_active() != active or any(a.data_build_id != active.data_build_id for a in alerts):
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
    if send and not os.getenv("SLACK_WEBHOOK_URL"):
        raise RuntimeError("Slack delivery requested without a webhook")
    if not send:
        for alert in alerts:
            store.log_notification("local:" + alert.key, "local", alert.dealer_id, alert.severity,
                                   "detected", alert.text(), alert.data_build_id)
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
