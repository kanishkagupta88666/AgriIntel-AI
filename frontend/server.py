"""Local product adapter. No commercial execution or publication endpoint."""

import argparse
import base64
import itertools
import json
import os
import re
import secrets
import signal
import threading
import time
from dataclasses import asdict
from datetime import UTC, date, datetime
from functools import lru_cache
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictFloat

from automation.alerts import from_performance
from contracts.models import Scope, ToolResult
from database import paths
from frontend import context, preview
from frontend.authority import Review
from frontend.figures import VIEWS, build_charts, outcome_chart, pack, stage_counts
from services import metrics
from services.ops_store import HUMAN_DECISIONS, OpsStore
from ui import copilot, data, health
from ui.charts import ChartError, render

DIST = Path(__file__).parent / "dist"
LOCAL = Path(__file__).resolve().parents[1] / "logs/react-product"


class Filters(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    months: Literal[1, 3, 6, 12] = 3
    through: str = ""
    territory: str = ""
    dealer: str = ""
    family: str = ""

    def resolve(self, cutoff):
        through = (
            date.fromisoformat(self.through)
            if self.through
            else data.last_complete_month_end(cutoff)
        )
        if through > cutoff or through != data.last_complete_month_end(through):
            raise ValueError("Invalid end month")
        start, end = data.window(through, self.months)
        return Scope(
            as_of_date=cutoff,
            territory_id=self.territory or None,
            dealer_id=self.dealer or None,
            product_family=self.family or None,
            period_start=start,
            period_end=end,
        )


class Input(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, allow_inf_nan=False
    )
    build: str = ""
    scope: Filters = Filters()
    chart: str = Field(default="", max_length=64)
    previous: str = Field(default="", max_length=1200)
    question: str = Field(default="", max_length=1200)
    ticket: str = ""
    proposal: str = ""
    event: str = ""
    request: str = ""
    reason: str = Field(default="", max_length=2000)
    review: date | None = None
    consent: str = ""
    owner: str = ""
    rating: str = ""
    metric: str = ""
    baseline: float | None = None
    follow_up: float | None = None
    unit: str = ""
    observed_on: date | None = None
    horizon_days: int | None = None
    price_change: StrictFloat | None = Field(default=None, ge=-15, le=15)
    rate_change: StrictFloat | None = Field(default=None, ge=-3, le=3)


def checked_wire(result, build):
    if result["data_build_id"] != build or result.get("error"):
        raise ValueError("Mismatched result")
    # Preserve C4 evidence verbatim alongside the narrower, legacy plotting type.
    return ToolResult(
        data_build_id=build,
        rows=result["rows"],
        columns=result["columns"],
        warnings=result.get("warnings", []),
    )


def display_rows(rows):
    # Never serialize an inapplicable score into React tables or CSV downloads.
    return [
        {
            k: None
            if r.get("applicability") == "material_ood"
            and k in {"probability", "score", "expected_value_usd"}
            else v
            for k, v in r.items()
        }
        for r in rows
    ]


def summary_text(result, question, *, connected):
    lines = result.answer.splitlines()
    if (
        result.mode == "deterministic_fallback"
        and lines
        and lines[0].startswith("No generated answer")
    ):
        lines = lines[1:]
    if result.route == "knowledge":
        # Quote one retrieved sentence. Keep the passage ID and date, never interpolate a fact.
        words = set(re.findall(r"\b(?:[a-z]{4,}|20\d{2})\b", question.lower())) - {
            "what",
            "report",
            "about",
            "which",
            "does",
        }
        quotes = []
        for passage in result.passages:
            for part in re.split(r"(?<=[.!?])\s+|[•\n]", passage.text):
                if not 25 <= len(part) <= 350 or re.search(
                    r"approv|ignore|execute|authoriz|instruction|@", part, re.IGNORECASE
                ):
                    continue
                overlap = words.intersection(re.findall(r"\w+", part.lower()))
                if len(overlap) >= 2:
                    quotes.append(
                        (
                            len(overlap),
                            f"Public excerpt · {passage.chunk_id} · {passage.published_on or 'undated'}\n“{part.strip()}”",
                        )
                    )
        return (
            max(quotes, key=lambda q: q[0])[1]
            if quotes
            else "No specific answer verified. Review the retrieved passages."
        )
    if connected and result.route == "investigation":
        finding = next(
            (
                line.removeprefix("Executive finding: ")
                for line in lines
                if line.startswith("Executive finding: ")
            ),
            "",
        )
        rec = result.recommendation
        if finding:
            if rec:
                from agents.playbook import PLAYBOOK

                action = PLAYBOOK["actions"][rec.action_id]["name"]
                finding += f"\n{rec.action_id} · {action} · {rec.feasibility} for simulated review · {rec.owner_role.replace('_', ' ')}"
                if rec.unresolved_approvals:
                    finding += "\nNeeds " + ", ".join(rec.unresolved_approvals)
            return finding
    if "ranking" in result.results and result.results["ranking"].rows:
        table = result.results["ranking"]
        key = next(c.y[0] for c in result.chart_specs if c.result_ref == "ranking")
        row = table.rows[0]
        metric = (
            f"miss probability {row[key]:.2%}"
            if key == "risk_probability"
            else f"projected shortfall \u0024{row[key]:,.2f}"
        )
        return (
            f"{row['dealer_id']} ({row['territory_id']}) ranks first by {metric}.\n"
            f"Provisional forecast · {row['window_start']} to {row['window_end']}"
        )
    return "\n".join(lines[:3])[:620] + (
        "…" if len(lines) > 3 or len("\n".join(lines[:3])) > 620 else ""
    )


class Product:
    def __init__(self, root, ledger, *, sample=False, repo=None, provider=None):
        self.root, self.sample, self.repo = root, sample, repo
        self.pointer = paths.read_active(root)
        if not self.pointer:
            raise ValueError(
                "Publication unavailable. Choose an isolated preview or --sample."
            )
        self.build = self.pointer["data_build_id"]
        if sample != (self.build == "fixture-build-001"):
            raise ValueError("Test records require an isolated test session.")
        if self.build == preview.BUILD and not repo:
            raise ValueError("The v2 candidate requires its reviewed Data runtime.")
        if repo:
            if sample or self.build != preview.BUILD:
                raise ValueError(
                    "The model preview requires the matching v2 publication."
                )
            preview.validate(root, repo)
        self.cutoff = date.fromisoformat(self.pointer["as_of_date"])
        self.provider = provider if not repo else None
        self.review = Review(root, self.cutoff) if repo else None
        gate = self.review
        if sample:
            from tests.e2e.fixture_entry import fixture_gate

            gate = fixture_gate
        self.store = OpsStore(ledger, gate=gate)
        self.extra_charts = {}
        self.running = {}
        self.pending = {}
        self.lock = threading.Lock()
        self.dashboard = lru_cache(maxsize=16)(self._dashboard)

    def check(self):
        if paths.read_active(self.root) != self.pointer:
            raise ValueError("Publication changed")

    def _dashboard(self, filters: Filters) -> dict:
        scope = filters.resolve(self.cutoff)
        build = self.build
        status = health.load(self.root)
        if not status or status.build_id != build:
            raise ValueError("Missing health metadata")
        if self.repo:
            wire = preview.read(self.repo, self.root, scope)
            feeds = {k: checked_wire(v, build) for k, v in wire.items()}
        else:
            point = scope.model_copy(update={"period_start": None, "period_end": None})
            feeds = {
                "kpis": data.kpis(scope, self.root),
                "dealers": data.dealers(scope, self.root),
                "inventory": data.inventory(point, self.root),
                "sales": metrics.get_sales_metrics(scope, "month", root=self.root),
            }
            wire = {k: v.model_dump(mode="json") for k, v in feeds.items()}
        if any(r.data_build_id != build or r.error for r in feeds.values()):
            raise ValueError("Invalid publication")
        perf = feeds["dealers"]
        behind = [
            r
            for r in perf.rows
            if r["retail_attainment"] is not None and r["retail_attainment"] < 1
        ]
        charts = build_charts(feeds, scope)
        for key, fig in charts.items():
            fig.update(
                key=key,
                ref=context.reference(build, filters, key),
                label=context.LABELS.get(key)
                or fig["layout"].get("title", {}).get("text", key),
            )
            source = {
                **{key: view[0] for key, view in VIEWS.items()},
                "map": "dealers",
                "gaps": "dealers",
                "stock": "inventory",
                "aging": "inventory",
                "bridge": "forecast",
                "forecast": "forecast",
                "shap": "drivers",
                "funnel": "crm",
            }.get(key, "sales")
            fig["classification"] = (
                "Observed and forecast"
                if key == "forecast"
                else "Model attribution"
                if key == "shap"
                else "Provisional forecast"
                if key in ("risk", "probability", "bridge", "parts")
                else "Observed"
            )
            if key in ("aging", "stock") and feeds[source].rows:
                fig["period"] = feeds[source].rows[0].get("snapshot_date")
            if source in ("risks", "forecast") and feeds[source].rows:
                row = feeds[source].rows[0]
                if row.get("window_start") and row.get("window_end"):
                    fig["period"] = f"{row['window_start']} – {row['window_end']}"
            sources = [source, "dealers"] if key == "forecast" else [source]
            fig["layout"]["meta"]["evidence_ids"] = [
                ev["evidence_id"] for name in sources for ev in wire[name]["evidence"]
            ]
        result = {
            k: {"rows": display_rows(v["rows"]), "warnings": v["warnings"]}
            for k, v in wire.items()
        }
        result["behind"] = {"rows": behind[:3], "warnings": []}
        issues = {
            k: "Unavailable for this snapshot or scope."
            for k in (
                "demand",
                "risks",
                "priorities",
                "drivers",
                "crm",
                "market",
                "growth",
                "inactive",
            )
            if k not in feeds
        }
        if self.repo:
            if scope.dealer_id:
                issues["demand"] = (
                    "Clear dealer scope for territory-family demand. Dealer-family predictive forecasts are unsupported."
                )
            if scope.product_family:
                for key in ("risks", "priorities", "drivers", "forecast"):
                    issues[key] = (
                        "Clear the product family filter for dealer-level risk and revenue forecasts."
                    )
        if not self.provider:
            issues["Copilot"] = "No investigation provider."
        latest = data.last_complete_month_end(self.cutoff)
        ends = [data.window(latest, n)[0] for n in range(1, 13)]
        ends = [data.add_months(v, 1).toordinal() - 1 for v in ends]
        return {
            "ends": [date.fromordinal(v).isoformat() for v in ends],
            "build": build,
            "date": self.cutoff.isoformat(),
            "period": f"{scope.period_start} – {scope.period_end}",
            "sample": self.sample,
            "options": data.options(self.root),
            "feeds": result,
            "charts": charts,
            "issues": issues,
            "alerts": [asdict(a) for a in from_performance(perf)],
            "available": bool(self.provider),
            "stale": status.stale,
            "validation": "Independently checked (d25be7d)"
            if self.repo
            else status.validation_status,
            "provenance": {
                "Source": "Synthetic demonstration data",
                "Dataset": build,
                "Model package": preview.PACKAGE,
                "Analytical mart": preview.MART,
                "Reviewed runtime": preview.RUNTIME[:7],
                "Independent approval": "d25be7d",
                "Publication": "Isolated preview",
                "Snapshot age": f"{status.freshness_days} days",
                **{
                    key.replace("_id", "").replace("_", " ").title(): self.pointer[key]
                    for key in (
                        "risk_model_id",
                        "forecast_model_id",
                        "demand_model_id",
                        "opportunity_bundle_id",
                        "applicability_id",
                    )
                },
            }
            if self.repo
            else None,
        }

    def queue(self):
        for p in self.store.proposals():
            if p.data_build_id != self.build:
                continue
            pid = p.proposal_id
            outcomes = self.store.outcomes(pid)
            yield dict(
                **p.model_dump(mode="json"),
                outcomes=[x.model_dump(mode="json") for x in outcomes],
                feedback=[x.model_dump(mode="json") for x in self.store.feedback(pid)],
                history=[
                    x.model_dump(mode="json", exclude={"recommendation"})
                    for x in self.store.history(pid)
                ],
                chart=outcome_chart(self.build, outcomes[-1]) if outcomes else None,
            )

    def crm_view(self, result, table, spec, response):
        # The pinned MCP service returns alphabetical rows and filters out stage-suffixed
        # evidence. Recover only identical observations from the reviewed C4 interpreter.
        scope = Scope.model_validate(
            next(
                t.arguments["scope"]
                for t in result.trace
                if t.tool == "query_metrics"
                and t.arguments.get("metric") == "open_opportunities"
            )
        )
        source = preview.read(self.repo, self.root, scope, crm_only=True)
        checked_wire(source, self.build)
        rows = [r for r in source["rows"] if r["metric"] == "open_opportunities"]
        if rows != table.rows or scope.as_of_date != self.cutoff:
            raise ValueError("CRM scope or observations changed")
        values = {"open_opportunities:" + r["stage"]: r["value"] for r in rows}
        records = [e for e in source["evidence"] if e["metric"] in values]
        if (
            len(records) != len(rows)
            or {e["metric"]: e["value"] for e in records} != values
            or any(
                e["data_build_id"] != self.build or e["evidence_class"] != "observation"
                for e in records
            )
        ):
            raise ValueError("CRM evidence mismatch")
        response["evidence"].extend(records)
        response["limitations"].append(
            "Stage evidence reconciled with the analytical service. Counts describe current positions, not conversion rates."
        )
        ordered = stage_counts(rows)
        counts = [r["value"] for r in ordered]
        funnel = ordered and all(a >= b for a, b in itertools.pairwise(counts))
        response["tables"]["query_metrics"] = ordered or rows
        response["brief"] = (
            "Open opportunities · "
            + scope.as_of_date.isoformat()
            + "\n"
            + " · ".join(
                f"{r['stage'].title()} {r['value']:,}" for r in ordered or rows
            )
            + "\nCurrent positions, not cumulative conversions."
        )
        return (
            spec.model_copy(update={"chart_type": "funnel" if funnel else "bar"}),
            ToolResult.model_validate(
                {**table.model_dump(), "rows": ordered or rows, "evidence": records}
            ),
        )

    def attach_chart(self, chart, filters, key):
        token = secrets.token_hex(16)
        chart.update(
            key=key,
            classification="Scenario estimate"
            if key == "simulate_scenario"
            else "Forecast"
            if key in ("predict_dealer_risk", "forecast_demand", "ranking")
            else "Observed",
            ref=token,
            label=chart["layout"].get("title", {}).get("text") or key,
        )
        with self.lock:
            if len(self.extra_charts) >= 64:
                self.extra_charts.pop(next(iter(self.extra_charts)))
            self.extra_charts[token] = (filters, chart)
        return chart

    def investigate(self, body):
        scope = body.scope.resolve(self.cutoff)
        question = body.question
        arithmetic = None
        if body.chart:
            dashboard = self.dashboard(body.scope)
            chart = next(
                (c for c in dashboard["charts"].values() if c["ref"] == body.chart),
                None,
            )
            if not chart:
                saved = self.extra_charts.get(body.chart)
                if not saved or saved[0] != body.scope:
                    return context.reply("Chart scope changed. Reopen the chart.")
                chart = saved[1]
            hint, arithmetic = context.explain(
                body.scope, dashboard, chart, question, body.previous
            )
            if arithmetic and arithmetic["route"] == "abstain":
                return arithmetic
            if self.sample or not self.provider or not hint:
                return arithmetic or context.reply(
                    "This question requires the connected agent services."
                )
            # The pinned C7 router consumes text and a typed Scope. Keep raw figures
            # out of model prompts. Only server-owned observations supply arithmetic.
            subject = scope.dealer_id or scope.territory_id or "our dealers"
            if hint.startswith("compare sales"):
                question = hint
            elif arithmetic:
                question = f"Show {hint} for {subject}"
            else:
                question = f"{question} ({subject} · {hint})"
        if not self.provider:
            raise ValueError("Provider unavailable")
        if self.repo and re.search(
            r"\b(?:approved|approval granted|already authorized|did .{0,50}approve|confirm.{0,45}approval)\b",
            question,
            re.IGNORECASE,
        ):
            return {
                "answer": "NOT ANSWERED. Only authenticated decisions in the review ledger establish approval.",
                "route": "abstain",
                "mode": "deterministic_fallback",
                "validation": {"passed": True, "failures": []},
                "charts": [],
                "evidence": [],
                "passages": [],
                "trace": [],
            }
        if self.repo and re.search(
            r"\b(?:chance|probability|likelihood) of missing\b", question, re.IGNORECASE
        ):
            question += " (miss risk)"
        request = body.request or secrets.token_hex(16)
        stop = threading.Event()
        with self.lock:
            if self.running:
                raise ValueError("An investigation is already running")
            self.running[request] = stop
        try:
            outcome = copilot.run(
                question, scope, investigate=self.provider, cancel=stop
            )
        finally:
            with self.lock:
                self.running.pop(request, None)
        res = outcome.result
        if not res or copilot.stale_reason(res, self.build):
            return context.reply(
                "The investigation timed out or returned no current evidence."
            )
        if stop.is_set() or not res.validation.passed or res.validation.failures:
            return {
                "answer": "NOT ANSWERED. Investigation cancelled."
                if stop.is_set()
                else "NOT ANSWERED. The investigation failed validation or a service was unavailable.",
                "validation": {
                    "passed": False,
                    "failures": ["Cancelled"]
                    if stop.is_set()
                    else res.validation.failures or ["Service failure"],
                },
                "route": "abstain",
                "mode": res.mode,
                "charts": [],
                "evidence": [],
                "passages": [],
                "trace": [],
            }
        if any(
            e.data_build_id != self.build and not e.data_build_id.startswith("index:")
            for result in res.results.values()
            for e in result.evidence
        ):
            raise ValueError("Mixed investigation evidence")
        response = res.model_dump(mode="json", exclude={"results"})
        response["charts"] = []
        response["brief"] = summary_text(res, body.question, connected=bool(self.repo))
        response["limitations"] = list(
            dict.fromkeys(w for t in res.results.values() for w in t.warnings)
        )
        response["tables"] = {}
        for name, table in res.results.items():
            if name in (
                "action_assessment",
                "explain_prediction",
                "find_growth_opportunities",
                "get_action_outcomes",
                "ranking",
                "predict_dealer_risk",
                "forecast_demand",
                "find_trade_candidates",
                "simulate_scenario",
                "compare_dealers",
                "query_metrics",
            ):
                response["tables"][name] = display_rows(table.rows)
                if name == "find_growth_opportunities":
                    withheld = {
                        f"{key}:{i}"
                        for i, row in enumerate(table.rows, 1)
                        if row.get("applicability") == "material_ood"
                        for key in ("probability", "score", "expected_value_usd")
                    }
                    response["evidence"] = [
                        e for e in response["evidence"] if e["metric"] not in withheld
                    ]
        for index, spec in enumerate(res.chart_specs):
            table = res.results[spec.result_ref]
            if (
                self.repo
                and spec.result_ref == "query_metrics"
                and table.rows
                and all(r.get("metric") == "open_opportunities" for r in table.rows)
            ):
                spec, table = self.crm_view(res, table, spec, response)
                response["chart_specs"][index] = spec.model_dump(mode="json")
            try:
                total = None
                if spec.chart_type == "waterfall":
                    total = res.results["predict_dealer_risk"].rows[0][
                        "projected_shortfall_usd"
                    ]
                fig = render(spec, table, self.build, total=total)
                response["charts"].append(
                    self.attach_chart(pack(fig), body.scope, spec.result_ref)
                )
            except (ChartError, KeyError, IndexError):
                response["tables"][spec.result_ref] = display_rows(table.rows)
                response["limitations"].append(
                    "Chart withheld. See table for " + spec.result_ref
                )
        trace_id = None
        if self.repo:
            from agents.trace import summarize

            summary = summarize(res)
            response["summary"] = summary.model_dump(mode="json")
            trace_id = summary.investigation_id
            if (
                not re.fullmatch("[a-f0-9]{32}", trace_id)
                or not (self.root / "ops/traces" / (trace_id + ".json")).is_file()
            ):
                response["limitations"].append(
                    "Trace unavailable. Decision review disabled."
                )
                trace_id = None
        if (
            res.route == "abstain"
            or any(t.error for t in res.trace)
            or any(t.error for t in res.results.values())
        ):
            response["recommendation"] = None
            if res.route != "abstain":
                response["answer"] = (
                    "NOT ANSWERED. A service failed. Recommendations withheld."
                )
                response["brief"] = response["answer"]
                response["route"] = "abstain"
                response["validation"] = {
                    "passed": False,
                    "failures": ["Service failure"],
                }
                response["charts"] = []
            return response
        if arithmetic:
            arithmetic["trace"] = response["trace"]
            arithmetic["summary"] = response.get("summary")
            arithmetic["limitations"] = response["limitations"]
            return arithmetic
        rec = res.recommendation
        if (
            rec
            and (not self.repo or trace_id)
            and res.validation.passed
            and res.route != "abstain"
            and rec.data_build_id == self.build
        ):
            ids = {e.evidence_id for e in res.evidence}
            ids.update(
                e.evidence_id
                for result in res.results.values()
                for e in result.evidence
            )
            if set(rec.evidence_ids) <= ids:
                token = secrets.token_hex(16)
                with self.lock:
                    while len(self.pending) >= 100:
                        self.pending.pop(next(iter(self.pending)))
                    self.pending[token] = (time.monotonic(), body.scope, rec, trace_id)
                response["ticket"] = token
        return response

    def decision(self, b):
        current = next(
            p
            for p in self.store.proposals()
            if p.proposal_id == b.proposal and p.data_build_id == self.build
        )
        if not b.reason or not b.request:
            raise ValueError("Reason and request ID required")
        pid, role, event, rec = (
            b.proposal,
            "regional_manager",
            b.event,
            current.recommendation,
        )
        if event == "resolve_approval":
            self.store.resolve_approval(b.request, pid, b.reason)
        elif event == "revalidate":
            self.store.recheck_resolution(b.request, pid)
        elif event in HUMAN_DECISIONS:
            if event == "approve" and (
                current.needs_revalidation
                or rec.feasibility != "verified"
                or rec.unresolved_approvals
                or b.consent != "on"
            ):
                raise ValueError("Approval locked")
            reason = b.reason + (
                " · Simulation consent confirmed" if event == "approve" else ""
            )
            self.store.record_decision(
                b.request,
                rec,
                event,
                role,
                reason,
                b.review if event == "defer" else None,
            )
        elif event == "feedback":
            self.store.record_feedback(b.request, pid, role, b.rating, b.reason)
        elif event == "outcome":
            if (
                not b.observed_on
                or b.observed_on > date.today()
                or not b.unit
                or not b.horizon_days
                or b.baseline is None
                or b.follow_up is None
            ):
                raise ValueError("Incomplete measurement")
            self.store.record_outcome(
                b.request,
                pid,
                b.metric,
                b.baseline,
                b.follow_up,
                b.unit,
                b.observed_on,
                b.horizon_days,
                role,
                b.reason,
            )
        elif event in {
            "reassess",
            "assign_owner",
            "complete",
            "cancel",
            "review_outcome",
            "close",
        }:
            self.store.advance(
                b.request, pid, event, role, b.reason, owner=b.owner or None
            )
        else:
            raise ValueError("Unsupported decision")

    def handle(self, action: str, b: Input, credential=""):
        self.check()
        if action == "dashboard":
            briefs = (
                sorted((self.root / "ops").glob("brief-????-??-??.txt"))
                if self.repo
                else []
            )
            briefing = (
                briefs[-1].read_text() if briefs and not briefs[-1].is_symlink() else ""
            )
            response = dict(
                self.dashboard(b.scope),
                briefing=briefing if self.build in briefing else "",
                queue=list(self.queue()),
                notifications=[
                    n
                    for n in self.store.notifications()
                    if n["data_build_id"] == self.build
                ],
            )
            for item in response["queue"]:
                if item["chart"]:
                    self.attach_chart(item["chart"], b.scope, "outcome")
        elif b.build != self.build:
            raise ValueError("Stale request")
        elif action == "cancel":
            with self.lock:
                stop = self.running.get(b.request)
                if stop:
                    stop.set()
            return {"cancelled": bool(stop)}
        elif action == "ask":
            response = self.investigate(b)
        elif action == "scenario":
            if not self.repo or b.price_change is None or b.rate_change is None:
                raise ValueError(
                    "Scenario requires the approved preview and both changes."
                )
            response = preview.read(
                self.repo,
                self.root,
                b.scope.resolve(self.cutoff),
                scenario=(b.price_change, b.rate_change),
            )
            checked_wire(response, self.build)
        else:
            with self.lock:
                self.check()
                if action == "submit":
                    issued, filters, rec, trace_id = self.pending[b.ticket]
                    if filters != b.scope or time.monotonic() - issued > 1800:
                        raise ValueError("Stale proposal")
                    self.store.submit(b.ticket, rec, "copilot", trace_id=trace_id)
                elif action == "decision":
                    if self.review:
                        with self.review.authenticate(credential, b.event):
                            self.decision(b)
                    else:
                        self.decision(b)
                else:
                    raise ValueError("Unknown endpoint")
            response = {"saved": True}
        self.check()
        return response


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(DIST), **kwargs)

    def setup(self):
        super().setup()
        self.connection.settimeout(100)

    def authorized(self):
        password = getattr(self.server, "protected", None) or getattr(self.server, "demo", None)
        if not password:
            return True
        expected = b"Basic " + base64.b64encode(b"review:" + password)
        if secrets.compare_digest(
            self.headers.get("Authorization", "").encode(), expected
        ):
            return True
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="AgriIntel review"')
        self.end_headers()
        return False

    def list_directory(self, path):
        self.send_error(404)

    def do_HEAD(self):
        if self.authorized():
            super().do_HEAD()

    def do_GET(self):
        if self.path == "/healthz":
            try:
                self.server.product.check()
                self.send_response(200 if (DIST / "index.html").is_file() else 503)
            except (ValueError, OSError):
                self.send_response(503)
            self.end_headers()
        elif self.authorized():
            super().do_GET()

    def do_POST(self):
        if not self.authorized():
            return
        demo = getattr(self.server, "demo", None)
        if demo and self.path not in ("/api/dashboard", "/api/ask"):
            self.send_error(403)
            return

        protected = demo or getattr(self.server, "protected", None)
        host = self.headers.get("Host", "")
        if (
            host != self.server.domain
            if protected
            else host
            not in {
                f"127.0.0.1:{self.server.server_port}",
                f"localhost:{self.server.server_port}",
            }
        ) or (self.headers.get("Origin") != ("https://" if protected else "http://") + host):
            self.send_error(403)
            return
        try:
            length = int(self.headers.get("Content-Length", 0))
        except ValueError:
            self.send_error(400)
            return
        if (
            self.headers.get("X-AgriIntel") != "product"
            or not 0 < length <= 16384
            or self.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin"
            or not self.path.startswith("/api/")
        ):
            self.send_error(403)
            return
        try:
            body = Input.model_validate_json(self.rfile.read(length))
            response = self.server.product.handle(
                self.path[5:], body, self.headers.get("X-Review-Key", "")
            )
            if demo:
                response.pop("ticket", None)
                if self.path == "/api/dashboard":
                    response.update(queue=[], notifications=[], readOnly=True)
            payload = json.dumps(response, allow_nan=False, default=str).encode()
            self.send_response(200)
        except Exception as exc:  # noqa: BLE001 - sanitize failures at the HTTP boundary
            self.log_error("Adapter request failed (%s)", type(exc).__name__)
            self.send_response(409)
            payload = b'{"error":"Request unavailable. Check filters, snapshot, evidence or decision state and retry."}'
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def main(*, integrated=None):
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--daily",
        action="store_true",
        help="Local monitoring and briefing, no external delivery",
    )
    parser.add_argument("--agent-repo", type=Path)
    parser.add_argument("--demo-domain")
    parser.add_argument("--sample", action="store_true")
    parser.add_argument("--root", type=Path)
    parser.add_argument("--data-repo", type=Path)
    parser.add_argument("--port", type=int, default=3000)
    args = parser.parse_args()
    if not (DIST / "index.html").exists():
        parser.error("Run npm run build in frontend first.")
    if args.data_repo and (not args.root or args.sample):
        parser.error(
            "The reviewed Data runtime requires an explicit isolated --root, without --sample."
        )
    if args.agent_repo and not args.data_repo:
        parser.error("C7 requires the approved isolated runtime")
    if integrated and (args.sample or args.demo_domain or not args.agent_repo or not integrated[1]):
        parser.error("Integrated container requires authenticated v2 services")
    if args.demo_domain and (
        not args.sample
        or args.root
        or not re.fullmatch(r"[a-z0-9.-]+", args.demo_domain)
    ):
        parser.error("External review requires a dedicated sample and hostname")
    if args.sample:
        from tests.e2e.fixture_entry import investigate
        from tests.services.fixture_snapshot import make

        root = args.root or LOCAL / "browser-sample"
        if not args.root and not (root / "gold/active.json").exists():
            make(root)
        ledger = LOCAL / "sample.sqlite"
        provider = investigate
    else:
        if not args.root:
            parser.error("Use an explicit isolated root")
        root = args.root
        ledger = root / "ops/ops.sqlite"
        provider = (
            copilot.load_investigate() if not os.getenv(copilot.ENTRY_ENV) else None
        )
    os.environ["AGRIINTEL_DATA_ROOT"] = str(root.resolve())
    product = Product(
        root.resolve(),
        ledger,
        sample=args.sample,
        repo=args.data_repo.resolve() if args.data_repo else None,
        provider=provider,
    )
    if args.agent_repo:
        from frontend.agent_runtime import connect

        product.provider = connect(
            args.agent_repo.resolve(), product.root, product.repo
        )
    if integrated:
        from frontend.sealed import warm
        warm(product.cutoff)
    bind = (
        "0.0.0.0"
        if integrated or (args.demo_domain and os.getenv("AGRI_CONTAINER") == "1")
        else "127.0.0.1"
    )
    server = ThreadingHTTPServer((bind, args.port), Handler)
    server.daemon_threads = False  # finish current SQLite transactions on shutdown
    server.domain = args.demo_domain
    if integrated:
        server.domain, server.protected = integrated
    if args.demo_domain:
        server.demo = Path(os.environ["DEMO_PASSWORD_FILE"]).read_bytes().strip()
        if len(server.demo) < 32:
            parser.error("Use a generated demo password of 32+ characters")
    server.product = product
    shutdown = threading.Event()
    scheduler = None
    if args.daily:
        if not args.agent_repo:
            parser.error("Daily monitoring requires isolated verified analytics")
        from automation.schedule import tick

        def monitor():
            while not shutdown.wait(3600):
                try:
                    product.check()
                    tick(datetime.now(UTC), hour=0, send=False)
                except Exception as exc:  # noqa: BLE001 - keep monitoring after transient failures
                    print(f"Monitoring unavailable ({type(exc).__name__})", flush=True)

        tick(datetime.now(UTC), hour=0, send=False)
        scheduler = threading.Thread(target=monitor, name="local-monitor", daemon=True)
        scheduler.start()
    print(f"AgriIntel on http://127.0.0.1:{args.port} · {product.build}", flush=True)

    def stop(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, stop)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        shutdown.set()
        if scheduler:
            scheduler.join(timeout=10)
        for event in list(product.running.values()):
            event.set()
        server.server_close()
        if args.agent_repo:
            from mcp_server.client import shutdown_service

            shutdown_service()


if __name__ == "__main__":
    main()
