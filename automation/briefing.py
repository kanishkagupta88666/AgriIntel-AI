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


def deliver(store, brief: "str | dict", now: datetime, build: str, *, webhook: str, transport, url: str = "",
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
        body = brief if isinstance(brief, dict) else {"text": slack_text(brief, url)}
        code = transport(webhook, json.dumps(body).encode())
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


# --- Slack Block Kit briefing -------------------------------------------------------------------------------------
# The same metric service, health report and dashboard feeds as `morning_brief`; only the presentation differs.

TITLE = "AgriIntel AI — Daily Commercial Briefing"
BUTTON = "Open Commercial Command Center"


def summary(scope: Scope, root: Path | None = None, *, expected_build=None, feeds: dict | None = None) -> dict:
    """Structured briefing facts. Values a source does not provide stay None or empty, never invented."""
    k = data.kpis(scope, root)
    d = data.dealers(scope, root)
    h = health.load(root)
    if k.data_build_id != d.data_build_id or (expected_build and k.data_build_id != expected_build) or (h and h.build_id != k.data_build_id):
        raise ValueError("Published snapshot changed during briefing")
    start, end = data.window(scope.as_of_date)
    row = k.rows[0] if k.rows else {}
    rows = lambda key: ((feeds or {}).get(key) or {}).get("rows") or []  # noqa: E731
    risks = sorted((r for r in rows("risks") if r.get("projected_shortfall_usd") is not None),
                   key=lambda r: -float(r["projected_shortfall_usd"]))[:3]
    stock = [r for r in rows("inventory") if (r.get("aged_units") or 0) or (r.get("floorplan_expiring_units") or 0)]
    growth = sorted((r for r in rows("growth") if r.get("expected_value_usd") is not None),
                    key=lambda r: -float(r["expected_value_usd"]))
    return {
        "build": k.data_build_id, "as_of": scope.as_of_date, "window": (start, end),
        "freshness_days": h.freshness_days if h else None, "stale": bool(h and h.stale),
        "forecast_model": bool(h and h.models.get("forecast model")), "warnings": list(k.warnings[:3]),
        "revenue": row.get("retail_revenue_usd"), "target": row.get("target_retail_usd"),
        "attainment": row.get("retail_attainment"),
        "below": row.get("dealers_below_target"), "with_target": row.get("dealers_with_target"),
        "behind": [{"dealer_id": r["dealer_id"], "attainment": r["retail_attainment"], "gap": r["realized_gap_usd"]}
                   for r in d.rows if r["retail_attainment"] is not None][:3],
        "risks": [{"dealer_id": r.get("dealer_id"), "shortfall": r["projected_shortfall_usd"],
                   "probability": r.get("risk_probability")} for r in risks],
        "risk_window": (risks[0].get("window_start"), risks[0].get("window_end")) if risks else None,
        "inventory": {"aged": sum(r.get("aged_units") or 0 for r in stock),
                      "floorplan": sum(r.get("floorplan_expiring_units") or 0 for r in stock),
                      "lines": len(stock), "snapshot": (rows("inventory") or [{}])[0].get("snapshot_date")}
        if feeds is not None and rows("inventory") else None,
        "growth": {"count": len(growth), "expected": sum(float(r["expected_value_usd"]) for r in growth),
                   "top": [{"customer_id": r.get("customer_id"), "dealer_id": r.get("dealer_id"),
                            "expected": r["expected_value_usd"]} for r in growth[:3]]} if growth else None,
    }


def _day(value) -> str:
    from datetime import date as _date

    v = value if isinstance(value, _date) else _date.fromisoformat(str(value)[:10])
    return f"{v.day} {v:%b %Y}"


def _span(a, b) -> str:
    from datetime import date as _date

    a = a if isinstance(a, _date) else _date.fromisoformat(str(a)[:10])
    b = b if isinstance(b, _date) else _date.fromisoformat(str(b)[:10])
    return f"{a:%b} – {b:%b %Y}" if a.year == b.year else f"{a:%b %Y} – {b:%b %Y}"


def priorities(s: dict) -> list[str]:
    out = []
    if s["risks"]:
        r = s["risks"][0]
        out.append(f"Review *{r['dealer_id']}* — largest projected shortfall ({fmt_value(r['shortfall'], 'USD')}).")
    elif s["behind"]:
        out.append(f"Review *{s['behind'][0]['dealer_id']}* — furthest behind target last quarter.")
    inv = s["inventory"]
    if inv and (inv["aged"] or inv["floorplan"]):
        out.append(f"Reduce aged stock, starting with the *{inv['floorplan']}* units whose floorplan is expiring.")
    if s["growth"]:
        out.append(f"Follow up the top parts and service opportunities (*{fmt_value(s['growth']['expected'], 'USD')}* expected).")
    return out[:3]


def slack_message(s: dict, url: str = "", *, test: bool = False) -> dict:
    """Block Kit payload plus a short notification fallback. Works on desktop and mobile (no multi-column tables)."""
    title = TITLE + (" (Test)" if test else "")
    usd = lambda v: fmt_value(v, "USD")  # noqa: E731
    pct = lambda v: fmt_value(v, "ratio")  # noqa: E731
    start, end = s["window"]
    blocks = [
        {"type": "header", "text": {"type": "plain_text", "text": title, "emoji": False}},
        {"type": "context", "elements": [{"type": "mrkdwn",
                                          "text": f"Last 3 complete months · *{_span(start, end)}*"}]},
        {"type": "section", "fields": [
            {"type": "mrkdwn", "text": f"*Retail revenue*\n{usd(s['revenue'])}"},
            {"type": "mrkdwn", "text": f"*Target*\n{usd(s['target'])}"},
            {"type": "mrkdwn", "text": f"*Attainment*\n{pct(s['attainment'])}"},
        ]},
    ]
    if s["below"] is not None and s["with_target"]:
        behind = ", ".join(f"{b['dealer_id']} ({fmt_value(b['attainment'], 'ratio')})" for b in s["behind"])
        blocks.append({"type": "context", "elements": [{"type": "mrkdwn", "text":
            f"{s['below']} of {s['with_target']} dealers were below target (historical)"
            + (f". Furthest behind: {behind}." if behind else ".")}]})
    blocks.append({"type": "divider"})
    if s["risks"]:
        when = f" {_span(*s['risk_window'])}" if s["risk_window"] and all(s["risk_window"]) else ""
        lines = [f"*{r['dealer_id']}* · {usd(r['shortfall'])} short"
                 + (f" · {fmt_value(r['probability'], 'ratio')} likely to miss" if r["probability"] is not None else "")
                 for r in s["risks"]]
        blocks.append({"type": "section", "text": {"type": "mrkdwn",
                       "text": f"*Priority risks* · projected{when}\n" + "\n".join(lines)}})
    else:
        blocks.append({"type": "section", "text": {"type": "mrkdwn",
                       "text": "*Priority risks*\nProjected shortfalls are not available for this snapshot."}})
    inv = s["inventory"]
    if inv:
        blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": "*Inventory*"}, "fields": [
            {"type": "mrkdwn", "text": f"*Aged units*\n{inv['aged']:,}"},
            {"type": "mrkdwn", "text": f"*Expiring floorplan*\n{inv['floorplan']:,} units"},
        ]})
    else:
        blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": "*Inventory*\nNot available for this snapshot."}})
    g = s["growth"]
    blocks.append({"type": "section", "text": {"type": "mrkdwn", "text":
        f"*Growth opportunities*\nTop {g['count']} modeled parts and service opportunities: *{usd(g['expected'])}* expected value."
        if g else "*Growth opportunities*\nNot available for this snapshot."}})
    blocks.append({"type": "divider"})
    todo = priorities(s)
    if todo:
        blocks.append({"type": "section", "text": {"type": "mrkdwn", "text":
            "*Management priorities*\n" + "\n".join(f"{i}. {t}" for i, t in enumerate(todo, 1))}})
    if url:
        blocks.append({"type": "actions", "elements": [{"type": "button", "style": "primary", "url": url,
                       "action_id": "open_command_center", "text": {"type": "plain_text", "text": BUTTON}}]})
    age = f" ({s['freshness_days']} days old)" if s["freshness_days"] is not None else ""
    foot = [f"Synthetic demonstration data, not real dealer or customer records. Data as of {_day(s['as_of'])}{age}.",
            "Forecasts are provisional model estimates, not commitments." if s["risks"] else "",
            f"Snapshot {s['build']}"]
    blocks.append({"type": "context", "elements": [{"type": "mrkdwn", "text": " ".join(f for f in foot if f)}]})
    lead = f" Top risk: {s['risks'][0]['dealer_id']}." if s["risks"] else ""
    text = f"{title}: retail revenue {usd(s['revenue'])}, {pct(s['attainment'])} of target.{lead}"
    return {"text": text, "blocks": blocks}


def check_blocks(message: dict) -> None:
    """Slack Block Kit limits that a webhook would otherwise reject."""
    blocks = message["blocks"]
    assert 0 < len(blocks) <= 50 and len(message["text"]) <= 3000
    for b in blocks:
        if b["type"] == "header":
            assert b["text"]["type"] == "plain_text" and len(b["text"]["text"]) <= 150
        if b["type"] == "section":
            assert "text" in b or "fields" in b
            assert len(b.get("text", {}).get("text", "")) <= 3000 and len(b.get("fields", [])) <= 10
            assert all(len(f["text"]) <= 2000 for f in b.get("fields", []))
        if b["type"] == "context":
            assert 0 < len(b["elements"]) <= 10
        if b["type"] == "actions":
            for e in b["elements"]:
                assert len(e["text"]["text"]) <= 75 and len(e.get("url", "")) <= 3000
