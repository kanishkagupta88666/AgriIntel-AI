"""Replay frozen inputs and prepare commercial review messages. No scoring or writes to Gold."""

import fcntl
import asyncio
import logging
import os
import re
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
from apscheduler.schedulers.background import BackgroundScheduler

TIMES = {
    "snapshot": "07:00",
    "models": "07:15",
    "priorities": "07:30",
    "briefing": "08:00",
    "reviews": "09:00",
}


def ranked(rows, field):
    return sorted(
        (r for r in rows if r.get(field) is not None),
        key=lambda r: (-r[field], r["dealer_id"]),
    )[:3]


def brief(d):
    feeds = d["feeds"]

    def rows(name):
        return feeds.get(name, {}).get("rows", [])

    if not rows("risks") or not rows("priorities"):
        raise ValueError("Missing approved predictions")
    return dict(
        snapshot=d["date"],
        provenance=d["provenance"],
        risks=ranked(rows("priorities"), "risk_probability"),
        shortfalls=ranked(rows("risks"), "projected_shortfall_usd"),
        opportunities=ranked(rows("growth"), "expected_value_usd"),
        priorities=rows("priorities")[:3],
        trades=rows("trades")[:3],
        demand=sorted(rows("demand"), key=lambda r: -r["forecast_units"])[:3],
        market=rows("market"),
        warnings=list(
            dict.fromkeys(
                w
                for name in (
                    "growth",
                    "risks",
                    "priorities",
                    "trades",
                    "demand",
                    "market",
                )
                for w in feeds.get(name, {}).get("warnings", [])
            )
        ),
        guidance="Synthetic snapshot replay. Provisional forecasts. Review with the territory manager. Confirm outreach eligibility, both dealers’ trade consent and finance approval for target changes. Exposures overlap. Never sum these lists.",
    )


async def context(connection, product, risks):
    from mcp_server.client import ToolSession
    from contracts.models import Scope

    async with asyncio.timeout(55), ToolSession(connection) as session:
        session.data_build_id = product.build
        options = []
        for row in risks:
            for action in ["ACT-03", "ACT-10"]:
                check = await session.evaluate_action(
                    action, Scope(as_of_date=product.cutoff, dealer_id=row["dealer_id"])
                )
                if check["data_build_id"] != product.build:
                    raise ValueError("Mismatched briefing")
                options.append(
                    dict(
                        dealer_id=row["dealer_id"],
                        action=action,
                        feasibility=check["feasibility"],
                        prerequisites=", ".join(check["unresolved_approvals"]),
                        evidence=" ".join(check["evidence_ids"][:3]),
                    )
                )
        index, passages = await session.search_knowledge(
            "USDA 2026 farm income forecast agricultural equipment demand",
            product.cutoff,
            k=3,
        )
        if index != product.index:
            raise ValueError("Mismatched briefing index")
        sources = [
            dict(
                title=p.title, published=p.published_on, reference=p.chunk_id, url=p.url
            )
            for p in passages
        ]
        return options, sources


class Replay:
    def __init__(self, product, zone, base):
        self.product = product
        self.store = product.store
        self.zone = ZoneInfo(zone)
        self.base = base
        self.scheduler = BackgroundScheduler(timezone=self.zone)
        for job, hhmm in TIMES.items():
            h, m = map(int, hhmm.split(":"))
            self.scheduler.add_job(
                self.run,
                "cron",
                id=job,
                args=[job],
                hour=h,
                minute=m,
                max_instances=1,
                coalesce=True,
                misfire_grace_time=900,
            )

    def state(self):
        def history(kind):
            return [
                dict(r["body"], at=r["at"])
                for r in self.store.records(kind, self.product.build, limit=10)
            ]

        return dict(
            zone=str(self.zone),
            next=[
                dict(job=j.id, scheduled=str(j.next_run_time))
                for j in self.scheduler.get_jobs()
                if hasattr(j, "next_run_time")
            ],
            runs=history("run"),
            briefs=history("brief")[:1],
        )

    def notify(self, kind, subject, detail, day):
        build = self.product.build
        url = os.getenv("SLACK_WEBHOOK_URL", "")
        live = os.getenv("AGRIINTEL_SLACK_AUTHORIZED") == "yes" and bool(url)
        key = f"{build}/{day}/{kind}/{subject}/{live}"
        if not self.store.claim_delivery(key):
            return
        stamp = datetime.now(self.zone).isoformat(timespec="minutes")
        link = self.base + (
            "/#Decisions" if kind in ("Approval", "Outcome review") else "/#Overview"
        )
        text = f"SYNTHETIC DEMO · {kind} · {subject} · {stamp}\n{detail}\n{link}"
        payload = {
            "text": text,
            "blocks": [
                {"type": "section", "text": {"type": "plain_text", "text": text}},
                {
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": f"<{link}|Open commercial review>",
                    },
                },
            ],
        }
        status = "preview"
        if live:
            status = "failed"
            logging.getLogger("httpx").setLevel(logging.WARNING)
            if re.fullmatch(
                r"https://hooks\.slack\.com/services/[\w-]+/[\w-]+/[\w-]+", url
            ):
                for attempt in range(2):
                    try:
                        res = httpx.post(
                            url,
                            json=payload,
                            timeout=5,
                            follow_redirects=False,
                            trust_env=False,
                        )
                        if res.status_code == 200 and res.text.strip() == "ok":
                            status = "delivered"
                        if (
                            res.status_code != 429
                            or attempt
                            or int(res.headers.get("Retry-After", "1")) > 5
                        ):
                            break
                        time.sleep(max(1, int(res.headers.get("Retry-After", "1"))))
                    except (ValueError, httpx.HTTPError):
                        break  # uncertain writes must not be repeated
        self.store.log_notification(
            key, "slack", subject, "warning", status, text, build
        )

    def run(self, job, request=""):
        if job not in TIMES:
            raise ValueError("Unknown schedule")
        now = datetime.now(self.zone)
        day = now.date().isoformat()
        build = self.product.build
        key = f"{day}/{job}/{request or 'scheduled'}"
        start = time.monotonic()
        with (self.store.path.parent / "replay.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if self.store.records("run", build, key):
                return
            self.store.log("started", key, build, dict(job=job))
            status = "failed"
            for attempt in range(2):
                try:
                    self.product.check()
                    if job == "snapshot":
                        self.product.dashboard.cache_clear()
                        self.product.network()
                    elif job == "models":
                        self.product.verify()
                    elif job == "reviews":
                        for p in self.product.queue():
                            name = p["proposal_id"]
                            if p["to_state"] in {"Proposed", "Deferred"}:
                                self.notify(
                                    "Approval",
                                    name,
                                    "Check consent and open prerequisites. No execution.",
                                    day,
                                )
                            completed = next(
                                (
                                    r["decided_at"]
                                    for r in p["history"]
                                    if r["event"] == "complete"
                                ),
                                None,
                            )
                            if completed and p["to_state"] in {
                                "Completed",
                                "OutcomeReview",
                            }:
                                for days in (
                                    [p["plan"]["days"]] if p["plan"] else [30, 60]
                                ):
                                    if now >= datetime.fromisoformat(
                                        completed
                                    ) + timedelta(days=days) and not any(
                                        o["horizon_days"] == days for o in p["outcomes"]
                                    ):
                                        self.notify(
                                            "Outcome review",
                                            name + f" · {days} days",
                                            "Record simulated observations and review context.",
                                            day,
                                        )
                    else:
                        from mcp_server.client import get_service

                        b = brief(self.product.network())
                        b["actions"], b["sources"] = get_service().run(
                            context, self.product, b["risks"], timeout=60
                        )
                        self.store.log(
                            "brief" if job == "briefing" else "ranking", key, build, b
                        )
                        if job == "briefing":
                            top = b["shortfalls"][0]
                            self.notify(
                                "Morning briefing",
                                top["dealer_id"],
                                f"Largest projected gap USD {top['projected_shortfall_usd']:,.0f}. "
                                + b["guidance"],
                                day,
                            )
                            for r in b["risks"]:
                                if r["risk_probability"] >= 0.5:
                                    self.notify(
                                        "Risk",
                                        r["dealer_id"],
                                        f"Provisional miss probability {r['risk_probability']:.1%}. Projected gap USD {r['projected_shortfall_usd']:,.0f}. Review target with manager.",
                                        day,
                                    )
                            for r in b["opportunities"]:
                                self.notify(
                                    "Parts opportunity",
                                    r["dealer_id"],
                                    f"Top-three candidate USD {r['expected_value_usd']:,.0f} estimated value. Check eligibility before contact.",
                                    day,
                                )
                    status = "completed"
                    break
                except Exception:
                    if not attempt:
                        time.sleep(0.3)
            self.store.log(
                "run",
                key,
                build,
                dict(
                    job=job,
                    status=status,
                    retries=attempt,
                    source="manual" if request else "scheduled",
                    ms=round((time.monotonic() - start) * 1000),
                ),
            )
            if status == "failed":
                self.notify(
                    "Scheduler failure",
                    job,
                    "Inspect private snapshot and run history.",
                    day,
                )
                raise RuntimeError("Replay failed")
