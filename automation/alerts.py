"""Monitoring: detect dealers far below target, deduplicate, escalate, and deliver to Slack (or record why not).

Thresholds are ASSUMED policy, not findings. Detection reads only the metric service. Nothing is sent without a webhook
(SLACK_WEBHOOK_URL); with none, the alert is logged as `not_sent_no_webhook`. No real external write happens in tests.
"""
import json
import os
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from contracts.models import Scope
from services.ops_store import OpsStore
from ui import data

WARNING_BELOW = 0.80    # assumption
CRITICAL_BELOW = 0.50   # assumption
RANK = {"warning": 1, "critical": 2}


@dataclass(frozen=True)
class Alert:
    dealer_id: str
    severity: str
    attainment: float
    gap_usd: float
    data_build_id: str
    window: str

    @property
    def key(self) -> str:
        return f"{self.data_build_id}:{self.dealer_id}:{self.severity}"

    def text(self, escalated: bool = False) -> str:
        return (f"{'ESCALATED ' if escalated else ''}{self.severity.upper()}: dealer {self.dealer_id} at {self.attainment:.1%} of its "
                f"target ({self.window}), gap ${self.gap_usd:,.0f}. Observation on synthetic data, build {self.data_build_id}.")


def detect(scope: Scope, root: Path | None = None) -> list[Alert]:
    perf = data.dealers(scope, root)
    window = f"{perf.rows[0]['period_start']} to {perf.rows[0]['period_end']}" if perf.rows else ""
    out = []
    for r in perf.rows:
        a = r["retail_attainment"]
        if a is None or a >= WARNING_BELOW:
            continue
        out.append(Alert(r["dealer_id"], "critical" if a < CRITICAL_BELOW else "warning", a, r["realized_gap_usd"],
                         perf.data_build_id, window))
    return sorted(out, key=lambda x: (-RANK[x.severity], x.attainment))


Transport = Callable[[str, bytes], int]


def _post(url: str, body: bytes) -> int:
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=10) as r:  # noqa: S310 - the URL is the operator's configured webhook
        return r.status


def dispatch(alerts: list[Alert], store: OpsStore, *, webhook: str | None = None, transport: Transport = _post) -> dict[str, int]:
    """Log and deliver. Same dealer, severity and build is sent once; a higher severity than before is an escalation."""
    webhook = webhook if webhook is not None else os.environ.get("SLACK_WEBHOOK_URL")
    counts = {"sent": 0, "duplicate": 0, "escalated": 0, "failed": 0, "not_sent_no_webhook": 0}
    for a in alerts:
        if not store.claim_delivery(a.key):
            counts["duplicate"] += 1
            continue
        prior = max((RANK[n["severity"]] for n in store.notifications(a.dealer_id)), default=0)
        escalated = 0 < prior < RANK[a.severity]
        if not webhook:
            status, detail = "not_sent_no_webhook", "SLACK_WEBHOOK_URL is not configured"
        else:
            try:
                code = transport(webhook, json.dumps({"text": a.text(escalated)}).encode())
                status, detail = ("sent", f"HTTP {code}") if 200 <= code < 300 else ("failed", f"HTTP {code}")
            except Exception as e:  # noqa: BLE001
                status, detail = "failed", type(e).__name__
        row, created = store.log_notification(a.key, "slack", a.dealer_id, a.severity, status, detail, a.data_build_id)
        if not created:
            counts["duplicate"] += 1
            continue
        counts[status] += 1
        counts["escalated"] += int(escalated)
    return counts
