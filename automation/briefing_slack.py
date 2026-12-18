"""One-off Slack briefing test: `python -m automation.briefing_slack --test [--dry-run] [--webhook-file FILE]`.

Builds the same brief as the scheduler from the active published snapshot (AGRIINTEL_DATA_ROOT), labels it
"AgriIntel Daily Briefing — Test", and sends it once (dedup key `briefing-test` in the ops ledger under that root).
The webhook comes from SLACK_WEBHOOK_URL or --webhook-file and is never printed. Without --data-repo the brief has no
forecast or growth sections (stated as unavailable); with it, the product's dashboard feeds supply them.
"""
import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from automation import alerts, briefing
from contracts.models import Scope
from services.ops_store import OpsStore, default_path
from ui import data
from ui.snapshot import load_active

KEY = "briefing-test"
SUBJECT = "daily-briefing-test"


def build(active, data_repo=None):
    scope = Scope(as_of_date=active.as_of_date)
    point = scope.model_copy(update={"period_start": None, "period_end": None})
    feeds = {"inventory": {"rows": data.inventory(point).rows}}
    if data_repo:
        from frontend.server import Filters, Product

        root = Path(os.environ["AGRIINTEL_DATA_ROOT"])
        product = Product(root, default_path(), repo=Path(data_repo).resolve())
        feeds = product.dashboard(Filters())["feeds"]
    return briefing.summary(scope, expected_build=active.data_build_id, feeds=feeds)


def run(args, transport=None, out=print):
    active = load_active()
    if not active:
        out("No snapshot published")
        return 2
    store = OpsStore(default_path())
    message = briefing.slack_message(build(active, args.data_repo), os.environ.get("AGRI_PUBLIC_URL", ""), test=True)
    briefing.check_blocks(message)
    if args.dry_run:
        out(json.dumps(message, indent=1, default=str))
        return 0
    hook = os.environ.get("SLACK_WEBHOOK_URL", "")
    if args.webhook_file:
        hook = Path(args.webhook_file).read_text().strip()
    if not hook:
        out("No webhook: set SLACK_WEBHOOK_URL or pass --webhook-file. Nothing sent.")
        return 2
    prior = [n for n in store.notifications(SUBJECT) if n["idempotency_key"] == KEY]
    if prior or not store.claim_delivery(KEY):
        out(f"Refused: already sent at {prior[0]['recorded_at']} ({prior[0]['status']})" if prior
            else "Refused: an earlier test attempt was claimed and not recorded. Not retried.")
        return 0
    code, status = None, "failed"
    try:
        code = (transport or alerts._post)(hook, json.dumps(message, default=str).encode())
        status = "sent" if 200 <= code < 300 else "failed"
        detail = f"HTTP {code}"
    except Exception as exc:  # noqa: BLE001 - never print the URL
        detail = type(exc).__name__
    store.log_notification(KEY, "slack", SUBJECT, "info", status, detail, active.data_build_id)
    out(f"status={status} detail={detail} utc={datetime.now(timezone.utc).isoformat()} build={active.data_build_id}")
    out("destination: the channel configured on the webhook (Slack does not disclose it to the sender)")
    return 0 if status == "sent" else 1


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--test", action="store_true", required=True)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--webhook-file")
    p.add_argument("--data-repo")
    sys.exit(run(p.parse_args(argv)))


if __name__ == "__main__":
    main()
