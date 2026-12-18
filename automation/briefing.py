"""Morning brief: a plain-text summary built only from the metric service and the data-health report.

`deliver` posts it to Slack at most once per US-Central business date (durable claim, no retry after an attempt).
"""
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from contracts.models import Scope
from ui import data, health
from ui.components import fmt_value


ZONE = "America/Chicago"
HOUR = 8            # local business hour the briefing is due
UNTIL = 12          # a replica woken later than this local hour skips the day rather than send a stale brief
SCHEDULE = "Weekdays 08:00 Central"
SUBJECT = "daily-briefing"


def due(now: datetime, zone: str = ZONE, hour: int = HOUR, until: int = UNTIL) -> bool:
    local = now.astimezone(ZoneInfo(zone))
    return local.weekday() < 5 and hour <= local.hour < until


def attention(feeds: dict) -> list[str]:
    """Extra sections from the dashboard feeds. Anything a feed does not carry is stated, never invented."""
    rows = lambda k: (feeds.get(k) or {}).get("rows") or []  # noqa: E731
    out, notes = [], []
    risks = [r for r in rows("risks") if r.get("projected_shortfall_usd") is not None]
    risks.sort(key=lambda r: -float(r["projected_shortfall_usd"]))
    if risks:
        out.append("Highest-risk dealers and projected shortfalls (provisional forecast):")
        for r in risks[:3]:
            p = r.get("risk_probability")
            out.append(f"- {r.get('dealer_id')}: projected shortfall {fmt_value(r['projected_shortfall_usd'], 'USD')}"
                       + (f", {float(p):.0%} chance of missing target" if p is not None else ""))
        notes.append(f"Review {risks[0].get('dealer_id')} first: largest projected shortfall.")
    else:
        out.append("Projected shortfalls: not available for this snapshot.")
    stock = [r for r in rows("inventory") if (r.get("aged_units") or 0) or (r.get("floorplan_expiring_units") or 0)]
    if stock:
        aged, fp = sum(r.get("aged_units") or 0 for r in stock), sum(r.get("floorplan_expiring_units") or 0 for r in stock)
        out.append(f"Inventory concerns: {aged} aged units and {fp} units with expiring floorplan across {len(stock)} dealer-family lines.")
        notes.append("Check aged and floorplan-expiring stock.")
    else:
        out.append("Inventory concerns: none flagged in the latest stock snapshot.")
    growth = [r for r in rows("growth") if r.get("expected_value_usd") is not None]
    growth.sort(key=lambda r: -float(r["expected_value_usd"]))
    if growth:
        out.append("Qualified growth opportunities (parts and service, modeled):")
        out += [f"- {r.get('customer_id')}: expected {fmt_value(r['expected_value_usd'], 'USD')}" for r in growth[:3]]
        notes.append("Follow up the top growth opportunities.")
    else:
        out.append("Growth opportunities: not available for this snapshot.")
    out.append("Recommended management attention: " + (" ".join(notes) if notes else "no flagged items; review the dashboard."))
    return out


def morning_brief(scope: Scope, root: Path | None = None, *, expected_build=None, feeds: dict | None = None) -> str:
    k = data.kpis(scope, root)
    d = data.dealers(scope, root)
    h = health.load(root)
    if k.data_build_id != d.data_build_id or (expected_build and k.data_build_id != expected_build) or (h and h.build_id != k.data_build_id):
        raise ValueError("Published snapshot changed during briefing")
    start, end = data.window(scope.as_of_date)
    row = k.rows[0] if k.rows else {}
    lines = [f"AgriIntel AI morning brief · as of {scope.as_of_date} · build {k.data_build_id} · synthetic data",
             f"Window: {start} to {end} (last 3 complete months)",
             f"Retail revenue {fmt_value(row.get('retail_revenue_usd'), 'USD')} against a target of {fmt_value(row.get('target_retail_usd'), 'USD')} "
             f"({fmt_value(row.get('retail_attainment'), 'ratio')} attainment).",
             f"{row.get('dealers_below_target')} of {row.get('dealers_with_target')} dealers with a target are below it.",
             "Dealers furthest behind (observed):"]
    for r in [r for r in d.rows if r["retail_attainment"] is not None][:3]:
        lines.append(f"- {r['dealer_id']}: {fmt_value(r['retail_attainment'], 'ratio')} of target, gap {fmt_value(r['realized_gap_usd'], 'USD')}")
    if not h or not h.models.get("forecast model"):
        lines.append("Not available: projected shortfall and forecasts (no forecast model published).")
    else:
        lines.append("Observations only. See the dashboard for provisional forecast rankings.")
    if h and h.stale:
        lines.append(f"Data is {h.freshness_days} days old (stale).")
    lines += [f"Warning: {w}" for w in k.warnings[:3]]
    if feeds is not None:
        lines += attention(feeds)
    return "\n".join(lines)


def slack_text(brief: str, url: str = "", title: str = "AgriIntel Daily Briefing") -> str:
    link = f"\nOpen AgriIntel AI: {url}" if url else ""
    return f"{title}\nSYNTHETIC DEMONSTRATION DATA. Not real dealer, sales or customer records.\n" + brief + link


def deliver(store, brief: str, now: datetime, build: str, *, webhook: str, transport, url: str = "",
            zone: str = ZONE, hour: int = HOUR, until: int = UNTIL) -> str:
    """Post the brief once per local business date. Returns skipped_*, duplicate, sent or failed.

    The claim is saved before the send and a failure is recorded, never retried, so a date cannot double-send."""
    if not due(now, zone, hour, until):
        return "skipped_not_due"
    if not webhook:
        return "skipped_no_webhook"
    key = f"brief:{now.astimezone(ZoneInfo(zone)).date()}"
    if not store.claim_delivery(key):
        return "duplicate"
    try:
        code = transport(webhook, json.dumps({"text": slack_text(brief, url)}).encode())
        status, detail = ("sent", f"HTTP {code}") if 200 <= code < 300 else ("failed", f"HTTP {code}")
    except Exception as exc:  # noqa: BLE001 - recorded, not retried
        status, detail = "failed", type(exc).__name__
    store.log_notification(key, "slack", SUBJECT, "info", status, detail, build)
    return status


def next_scheduled(now: datetime, zone: str = ZONE, hour: int = HOUR) -> tuple[str, str]:
    """The next weekday 08:00 local after `now`: (ISO time with offset, plain text such as 'Mon 22 Dec, 08:00 CST')."""
    from datetime import timedelta

    local = now.astimezone(ZoneInfo(zone))
    day = local.date() if local.hour < hour else local.date() + timedelta(days=1)
    while day.weekday() >= 5:
        day += timedelta(days=1)
    at = datetime(day.year, day.month, day.day, hour, tzinfo=ZoneInfo(zone))
    return at.isoformat(), f"{at:%a} {at.day} {at:%b}, {at:%H:%M %Z}"


def delivered_for(store, now: datetime, zone: str = ZONE) -> bool:
    key = f"brief:{now.astimezone(ZoneInfo(zone)).date()}"
    return any(n["idempotency_key"] == key for n in store.notifications(SUBJECT))
