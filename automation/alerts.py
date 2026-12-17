"""Monitoring: detect dealers far below target, deduplicate, escalate, and deliver to Slack (or record why not).

Thresholds are ASSUMED policy, not findings. Detection reads only the metric service. Nothing is sent without a webhook
(SLACK_WEBHOOK_URL); with none, the alert is logged as `not_sent_no_webhook`. No real external write happens in tests.
"""
import json
import os
import re
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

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
    return from_performance(data.dealers(scope, root))


def from_performance(perf) -> list[Alert]:
    if perf.error:
        raise ValueError("Dealer metrics unavailable")
    window = f"{perf.rows[0]['period_start']} to {perf.rows[0]['period_end']}" if perf.rows else ""
    out = []
    for r in perf.rows:
        a = r["retail_attainment"]
        if a is None or a >= WARNING_BELOW:
            continue
        out.append(Alert(r["dealer_id"], "critical" if a < CRITICAL_BELOW else "warning", a, r["realized_gap_usd"],
                         perf.data_build_id, window))
    return sorted(out, key=lambda x: (-RANK[x.severity], x.attainment))


def record_monitoring(store: OpsStore, perf, alerts: list[Alert]) -> None:
    """Resolve only on a measured recovery. Missing dealers or unknown attainment are inconclusive."""
    previous = {n["subject"]: n for n in store.notifications() if n["channel"] == "local"}
    for alert in alerts:
        prior = previous.get(alert.dealer_id)
        escalated = bool(prior and prior["status"] != "resolved" and RANK[alert.severity] > RANK[prior["severity"]])
        store.log_notification("local:" + alert.key, "local", alert.dealer_id, alert.severity,
                               "escalated" if escalated else "detected", alert.text(escalated), alert.data_build_id)
    for row in perf.rows:
        dealer, value = row["dealer_id"], row["retail_attainment"]
        prior = previous.get(dealer)
        if prior and prior["status"] != "resolved" and value is not None and value >= WARNING_BELOW:
            store.log_notification(f"resolved:{perf.data_build_id}:{dealer}", "local", dealer,
                                   prior["severity"], "resolved", f"Attainment recovered to {value:.1%}", perf.data_build_id)


Transport = Callable[[str, bytes], int]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _post(url: str, body: bytes) -> int:
    if not re.fullmatch(r"https://hooks[.]slack[.]com/services/[A-Za-z0-9_-]+/[A-Za-z0-9_-]+/[A-Za-z0-9_-]+", url):
        raise ValueError("Invalid Slack destination")
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.build_opener(_NoRedirect).open(req, timeout=10) as r:
        return r.status


def dispatch(alerts: list[Alert], store: OpsStore, *, webhook: str | None = None, transport: Transport = _post) -> dict[str, int]:
    """Log and deliver. Same dealer, severity and build is sent once; a higher severity than before is an escalation."""
    webhook = webhook if webhook is not None else os.environ.get("SLACK_WEBHOOK_URL")
    counts = {"sent": 0, "duplicate": 0, "escalated": 0, "failed": 0, "not_sent_no_webhook": 0}
    for a in alerts:
        if not store.claim_delivery(a.key):
            counts["duplicate"] += 1
            continue
        prior = max((RANK[n["severity"]] for n in store.notifications(a.dealer_id) if n["channel"] == "slack"), default=0)
        escalated = 0 < prior < RANK[a.severity]
        if not webhook:
            status, detail = "not_sent_no_webhook", "SLACK_WEBHOOK_URL is not configured"
        else:
            try:
                code = transport(webhook, json.dumps({"text": a.text(escalated)}).encode())
                status, detail = ("sent", f"HTTP {code}") if 200 <= code < 300 else ("failed", f"HTTP {code}")
            except Exception as e:  # noqa: BLE001
                status, detail = "failed", type(e).__name__
        _, created = store.log_notification(a.key, "slack", a.dealer_id, a.severity, status, detail, a.data_build_id)
        if not created:
            counts["duplicate"] += 1
            continue
        counts[status] += 1
        counts["escalated"] += int(escalated)
    return counts
