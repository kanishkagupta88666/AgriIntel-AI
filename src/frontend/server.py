"""Local product adapter. No commercial execution or publication endpoint."""

import argparse
import base64
import gzip
import ipaddress
import io
import itertools
import json
import os
import re
import secrets
import signal
import threading
import time
from contextvars import ContextVar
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
from frontend import activity, context, preview, public_access
from frontend.authority import FINANCE, Review
from frontend.sandbox import Sandboxes
from frontend.figures import VIEWS, build_charts, outcome_chart, pack, stage_counts
from services import metrics
from services.ops_store import HUMAN_DECISIONS, TRANSITIONS, OpsStore, proposal_id_for
from ui import copilot, data, health
from ui.charts import ChartError, render

DIST = Path(__file__).parent / "dist"
LOCAL = Path(__file__).resolve().parents[2] / "logs/react-product"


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
    previous: str = Field(default="", max_length=1200)  # older clients send it; it is not used
    conversation: str = Field(default="", max_length=64)
    page: str = Field(default="", max_length=32)
    focus: str = Field(default="", max_length=32)
    question: str = Field(default="", max_length=1200)
    ticket: str = ""
    proposal: str = ""
    event: str = ""
    request: str = Field(default="", max_length=128)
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


class Busy(ValueError):
    """One investigation runs at a time. The caller may retry shortly."""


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


PUBLISHERS = {
    "agco": "agco",
    "fendt": "agco",
    "massey": "agco",
    "deere": "deere",
    "cnh": "cnh",
    "usda": "usda|agriculture",
    "wasde": "usda|agriculture",
    "purdue": "purdue",
}


REPORTS = {  # a question that names one kind of report is answered from that kind only
    r"annual report|10-k": "10-k|annual report",
    r"quarterly report|10-q": "10-q|quarterly report",
    r"earnings release": "earnings release",
}


def cited(quote, passage):
    when = context.day(passage.published_on) if passage.published_on else "undated"
    return f"“{quote}”\n{passage.title}, {when} [{passage.chunk_id}]"


def summary_text(result, question):
    """Fallback wording when context.agent_brief has none for this kind of result."""
    lines = result.answer.splitlines()
    if (
        result.mode == "deterministic_fallback"
        and lines
        and lines[0].startswith("No generated answer")
    ):
        lines = lines[1:]
    if result.route == "abstain":
        return lines[0].removeprefix("NOT ANSWERED. ") if lines else "No answer."
    if result.route == "knowledge" and result.mode == "llm":
        # The validator matched these quotes to their passages; only the citation is reworded.
        found = {p.chunk_id: p for p in result.passages}
        quotes = [
            cited(m[2], found[m[1]])
            if (m := re.fullmatch(r'Public document \[([^\]]+)\], [^:]+: "(.+)"', line))
            and m[1] in found
            else line
            for line in lines[:2]
        ]
        return "\n".join(quotes)
    if result.route == "knowledge":
        # Quote one retrieved sentence. Keep the passage ID and date, never interpolate a fact.
        words = set(re.findall(r"\b(?:[a-z]{4,}|20\d{2})\b", question.lower())) - {
            "what",
            "report",
            "about",
            "which",
            "does",
        }
        named = [v for k, v in PUBLISHERS.items() if k in question.lower()]
        reports = [v for k, v in REPORTS.items() if re.search(k, question.lower())]
        quotes = []
        for passage in result.passages:
            source = f"{passage.title} {passage.publisher}".lower()
            if named and not any(re.search(v, source) for v in named):
                continue  # another company's statement never answers for the one asked about
            if reports and not any(re.search(v, source) for v in reports):
                continue
            for part in re.split(r"(?<=[.!?])\s+|[•\n]", passage.text):
                if not 25 <= len(part) <= 350 or re.search(
                    r"approv|ignore|execute|authoriz|instruction|@", part, re.IGNORECASE
                ):
                    continue
                overlap = words.intersection(re.findall(r"\w+", part.lower()))
                if len(overlap) >= 2:
                    quotes.append((len(overlap), cited(part.strip(), passage)))
        return (
            max(quotes, key=lambda q: q[0])[1]
            if quotes
            else "The public documents held here do not state this directly. The closest passages are listed as evidence."
        )
    return "\n".join(lines[:3])[:620] + (
        "…" if len(lines) > 3 or len("\n".join(lines[:3])) > 620 else ""
    )


STATUS = {"Proposed": "pending_review", "Approved": "approved", "Rejected": "rejected", "Deferred": "deferred",
          "InProgress": "in_progress", "Completed": "in_progress", "OutcomeReview": "in_progress", "Cancelled": "closed",
          "Closed": "closed"}
OUTCOME_LABEL = "Simulated outcome (entered by reviewer)"
SIMULATED = " (simulated reviewer)"


def save_review_evidence(path, result):
    """Include tool evidence used by the playbook even when omitted from the narrative citations."""
    rec = result.recommendation
    missing = set(rec.evidence_ids) - {e.evidence_id for e in result.evidence}
    if not missing:
        return True
    tools = {
        e.evidence_id: name
        for name, tool in result.results.items()
        if not tool.error and tool.data_build_id == rec.data_build_id
        for e in tool.evidence
        if e.evidence_id in missing and e.data_build_id == rec.data_build_id
    }
    if missing != tools.keys():
        return False
    trace = json.loads(path.read_text())
    if trace["request_id"] != path.stem or trace["recommendation"] != rec.model_dump(mode="json"):
        return False
    trace["review_evidence_tools"] = tools
    trace["evidence_ids"].extend(sorted(missing - set(trace["evidence_ids"])))
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(trace))
    temporary.replace(path)
    return True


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
        # Public portfolio visitors get their own disposable ledger, never this one (see frontend/sandbox.py).
        self.sandboxes = Sandboxes(self.review.simulated() if self.review else gate)
        self.space = ContextVar("decision_space", default=(None, False, None))  # (session, sandbox, store or None)
        self.extra_charts = {}
        self.names = {}
        self.running = {}
        self.activities = {}
        self.pending = {}
        self.lock = threading.Lock()
        self.conversations = context.Conversations()
        self.options = data.options(self.root)
        self.dashboard = lru_cache(maxsize=48)(self._dashboard)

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
            activity.mark("Loading filtered commercial data")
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
            start, end = data.window(data.last_complete_month_end(self.cutoff), 12)
            year = scope.model_copy(update={"period_start": start, "period_end": end})
            feeds["history"] = metrics.get_sales_metrics(year, "month", root=self.root)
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
                "regions": "dealers",
                "outlook": "history",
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
                if key in ("forecast", "outlook")
                else "Model attribution"
                if key == "shap"
                else "Provisional forecast"
                if key in ("risk", "probability", "bridge", "parts")
                else "Observed"
            )
            if key in ("aging", "stock") and feeds[source].rows:
                fig["period"] = feeds[source].rows[0].get("snapshot_date")
            past, ahead = (feeds[k].rows if k in feeds else [] for k in ("history", "risks"))
            if key == "outlook" and past and ahead and ahead[0].get("window_end"):
                fig["period"] = f"{past[0]['period_start']} – {ahead[0]['window_end']}"
            if source in ("risks", "forecast") and feeds[source].rows:
                row = feeds[source].rows[0]
                if row.get("window_start") and row.get("window_end"):
                    fig["period"] = f"{row['window_start']} – {row['window_end']}"
            sources = {
                "forecast": [source, "dealers"],
                "outlook": [source, "risks"],
            }.get(key, [source])
            fig["layout"].setdefault("meta", {})["evidence_ids"] = [
                ev["evidence_id"]
                for name in sources
                for ev in wire.get(name, {}).get("evidence", [])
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
            "_evidence": {k: v["evidence"] for k, v in wire.items()},
            "_names": self.territory_names(feeds, scope),
            "_model": self.model_record(wire),
            "ends": [date.fromordinal(v).isoformat() for v in ends],
            "build": build,
            "date": self.cutoff.isoformat(),
            "period": f"{scope.period_start} – {scope.period_end}",
            "sample": self.sample,
            "options": self.options,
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

    def queue(self, store=None, sandbox=False):
        store = store or self.store
        for p in store.proposals():
            if p.data_build_id != self.build:
                continue
            pid = p.proposal_id
            outcomes = store.outcomes(pid)
            history = store.history(pid)
            yield dict(
                **p.model_dump(mode="json"),
                outcomes=[x.model_dump(mode="json") for x in outcomes],
                feedback=[x.model_dump(mode="json") for x in store.feedback(pid)],
                history=[
                    x.model_dump(mode="json", exclude={"recommendation"})
                    for x in history
                ],
                chart=outcome_chart(self.build, outcomes[-1]) if outcomes else None,
                **self.review_item(p, history, outcomes, store.notes(pid), sandbox),
            )

    def review_item(self, p, history, outcomes, notes, sandbox):
        """The Decision Center view of one proposal. Projected figures come from the investigation that proposed it;
        an outcome is only ever the measurement a reviewer typed in."""
        rec, state = p.recommendation, p.to_state
        dealer = rec.subject_ids[0]
        name = self.action_names().get(rec.action_id, rec.action_id)
        notes = notes or {
            "dealer_name": dealer,
            "issue": f"{name} proposed for {dealer}.",
            "explanation": {
                "why": context.POLICY_LABEL.sub("", rec.rationale).strip(),
                "evidence": [{"label": "Cited evidence record", "value": i, "source": "investigation"}
                             for i in rec.evidence_ids[:6]],
                "benefit": None,
                "approvals": [],
                "limitations": ["This proposal was saved before explanations were stored. Only the stored recommendation "
                                "is shown."],
            },
            "impact": {"amount_usd": None, "label": "Projected", "basis": "Not available"},
            "priority": None,
        }
        resolved = any(h.event == "resolve_approval" for h in history)
        manager = "pending"
        for h in history:
            manager = {"approve": "approved", "reject": "rejected", "defer": "deferred", "reassess": "pending"}.get(h.event, manager)
        label = SIMULATED if sandbox else ""
        approvals = [{"name": context.cap(context.APPROVALS.get(n, context.words(n))) + label,
                      "status": "resolved" if resolved else "pending"}
                     for n in history[0].recommendation.unresolved_approvals]
        approvals.append({"name": "Regional manager decision" + label, "status": manager})
        explanation = dict(notes["explanation"], feasibility=context.feasibility(rec),  # the current check, after any resolution
                           approvals=[a["name"] for a in approvals])
        last = outcomes[-1] if outcomes else None
        return {
            "dealer_id": dealer,
            "dealer_name": notes.get("dealer_name") or dealer,
            "issue": notes.get("issue"),
            "action_id": rec.action_id,
            "action_name": name,
            "explanation": explanation,
            "priority": notes.get("priority"),
            "estimated_impact": notes.get("impact") or {"amount_usd": None, "label": "Projected"},
            "status": "outcome_recorded" if last and state == "OutcomeReview" else STATUS.get(state, state),
            "approvals": approvals,
            "outcome": {
                "metric": last.metric,
                "baseline": last.baseline_value,
                "follow_up": last.follow_up_value,
                "unit": last.unit,
                "observed_on": last.observed_on.isoformat(),
                "label": OUTCOME_LABEL,
            } if last else None,
            "sandbox": sandbox,
            "allowed_events": self.allowed_events(p, history, outcomes),
        }

    def allowed_events(self, p, history, outcomes):
        """The /api/decision events the safeguards allow now. The store and the gate still check every one."""
        rec, state = p.recommendation, p.to_state
        events = []
        if state == "Proposed":
            if (
                (self.repo or self.sample)
                and rec.feasibility == "verified"
                and not rec.unresolved_approvals
                and not p.needs_revalidation
                and (not self.repo or rec.action_id in context.REVIEWED_ACTIONS)
            ):
                events.append("approve")
            if (
                self.repo
                and rec.action_id == "ACT-10"
                and rec.unresolved_approvals == FINANCE
                and not any(h.event == "resolve_approval" for h in history)
            ):
                events.append("resolve_approval")
            if history[-1].event == "resolve_approval":
                events.append("revalidate")
        events += [
            e for e, (before, _) in TRANSITIONS.items()
            if state in before and e not in ("propose", "approve", "modify", "revalidate", "resolve_approval")
        ]
        if state == "OutcomeReview" and not outcomes:
            events = [e for e in events if e != "close"] + ["outcome"]
        return events + ["feedback"]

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
            f"{sum(r['value'] for r in rows):,} opportunities are open at {context.day(scope.as_of_date)}, {response['place']}: "
            + context.listed(f"{r['value']:,} at {r['stage']}" for r in ordered or rows)
            + ". These are current positions, not conversion rates."
        )
        return (
            spec.model_copy(update={"chart_type": "funnel" if funnel else "bar"}),
            ToolResult.model_validate(
                {**table.model_dump(), "rows": ordered or rows, "evidence": records}
            ),
        )

    def territory_names(self, feeds, scope):
        """The market rows follow the filters. Names do not change, so they are read once without any."""
        if not self.repo:
            return {}
        if not self.names:
            whole = feeds["market"].rows if "market" in feeds else []
            if scope.territory_id or scope.dealer_id or scope.product_family:
                whole = self.dashboard(Filters())["feeds"].get("market", {}).get("rows", [])
            self.names = {r["territory_id"]: r["name"] for r in whole if r.get("name")}
        return self.names

    def model_record(self, wire):
        """The served revenue model's own test record, read from its published card."""
        ids = {e.get("model_id") for e in wire.get("risks", {}).get("evidence", [])}
        for name in sorted(i for i in ids if i and re.fullmatch(r"forecast-[\w-]+", i)):
            try:
                card = json.loads((self.root / "models" / name / "card.json").read_text())
                report = card["report"]
                test = report["split_metrics"]["test"]
                served = test[card["system"]]
                return {
                    "id": card["model_id"],
                    "file": f"models/{name}/card.json",
                    "period": re.search(r"test (\d{4})", card["training"]["splits"])[1],
                    "coverage": report["interval_80"]["test_coverage"],
                    "rows": served["n"],
                    "error": served["wape"],
                    "naive": test["seasonal_naive"]["wape"],
                }
            except (OSError, KeyError, TypeError, ValueError):
                return {}
        return {}

    def action_names(self):
        if not (self.repo and self.provider):
            return {}
        try:
            from agents.playbook import PLAYBOOK
        except ImportError:  # a stand-in provider without the agent checkout
            return {}
        return {k: v["name"] for k, v in PLAYBOOK["actions"].items()}

    def attach_chart(self, chart, filters, key):
        token = secrets.token_hex(16)
        context.plain_chart(chart, key)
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

    def version(self):
        """Figures from another build or model must never meet this one, so a change starts a new conversation."""
        return tuple(sorted((k, str(v)) for k, v in self.pointer.items()))

    def chart_key(self, body, dashboard, last):
        """The key behind an opaque chart reference. None when it belongs to other filters and no turn explains it."""
        if not body.chart:
            return ""
        for chart in dashboard["charts"].values():
            if chart["ref"] == body.chart:
                return chart["key"]
        saved = self.extra_charts.get(body.chart)
        if saved and saved[0] == body.scope:
            return saved[1]["key"]
        # The filters changed under an open chart: keep the subject, take every value from the new scope.
        if last and last.chart:
            if body.chart == context.reference(self.build, last.scope, last.chart):
                return last.chart
        return None

    def investigate(self, body):
        started = time.perf_counter()
        token, turns = self.conversations.open(body.conversation, self.version())
        last = turns[-1] if turns else None
        changed = bool(last and last.scope != body.scope)
        plan = context.Plan("", body.scope, question=body.question)
        dashboard, fact, plan_trace = None, None, []
        activity.mark("Reading dashboard data")
        response = context.check_scope(
            body.scope, self.options, self.dashboard
        )
        if not response:
            dashboard = self.dashboard(body.scope)
            key = self.chart_key(body, dashboard, last)
            if key is None:
                response = context.reply("Chart scope changed. Reopen the chart.")
            else:
                plan = context.resolve(
                    body.question,
                    body.scope,
                    dashboard,
                    key,
                    self.dashboard,
                    focus=body.focus,
                    page=body.page,
                    turns=turns,
                    scope_changed=changed,
                    label=lambda q, meanings: self.label(plan_trace, q, meanings),
                )
                plan.trace = plan_trace
                if not plan.reply:
                    activity.mark("Question scoped to " + (plan.filters.dealer or plan.filters.territory or "dashboard filters"))
                response = self.previous_explanation(last, plan, body)
                if response is None:
                    response, fact, dashboard = self.answer(body, plan, dashboard)
        return self.finish(
            body, plan, dashboard, response, fact, token, changed, started
        )

    def previous_explanation(self, last, plan, body):
        """Explain the same validated receipt without running a second investigation."""
        if (not last or plan.reply or plan.intent != "action_why" or not last.ticket
                or last.scope != body.scope or last.used != plan.filters or last.action != plan.action):
            return None
        session, _, store = self.space.get()
        with self.lock:
            saved = self.pending.get(last.ticket)
        if not saved:
            return None
        issued, filters, rec, trace_id, notes, owner = saved
        if (session != owner or filters != body.scope or time.monotonic() - issued > 1800
                or rec.data_build_id != self.build or rec.action_id != plan.action
                or not trace_id or not (self.root / "ops/traces" / (trace_id + ".json")).is_file()
                or (store and store.state_of(proposal_id_for(rec)))):
            return None
        activity.mark("Reading the saved recommendation and evidence")
        explanation = notes["explanation"]
        text = context.explain_brief(explanation)
        return dict(answer=text, brief=text, route="investigation", mode="deterministic_fallback",
                    recommendation={**rec.model_dump(mode="json"), "explanation": explanation, "reviewable": True},
                    validation={"passed": True, "failures": []}, ticket=last.ticket, charts=[], passages=[],
                    evidence=[{"evidence_id": eid} for eid in rec.evidence_ids], limitations=explanation["limitations"],
                    trace=[{"tool": "review.saved_evidence", "arguments": {"action": plan.action}, "error": None}],
                    _about={"metric": "Recommendation explanation", "entity": last.entity})

    def label(self, trace, question, meanings):
        """With Gemini on, a model names the intent of a question the rules cannot place. Otherwise "" and the rules ask."""
        if not (self.repo and self.provider) or not os.getenv("GEMINI_API_KEY"):
            return ""
        try:
            from agents.models import choose_label
        except ImportError:
            return ""
        name, event = choose_label(question, meanings, timeout_s=2.5)
        trace.append(event)
        return name

    def answer(self, body, plan, dashboard):
        """(response, fact, the dashboard the answer used). Fresh service rows first, then the agents."""
        if self.sample and not body.chart:
            # The fixture provider stands in for the agents and answers in its own words.
            return self.ask_agents(body, plan, body.question), None, dashboard
        if plan.reply:
            return plan.reply, None, dashboard
        if plan.intent != "documents":
            blocked = context.unsupported(plan, dashboard)
            if blocked:
                return blocked, None, dashboard
        if plan.filters != body.scope:
            dashboard = self.dashboard(plan.filters)
        # Read simple questions from the same scoped feeds as their charts.
        agents = self.provider and not self.sample
        if plan.intent in context.LOCAL:
            found = context.local(plan, dashboard, self.dashboard)
            if isinstance(found, context.Fact):
                return self.fact_response(plan, dashboard, found), found, dashboard
            if found:
                return found, None, dashboard
        if not agents:
            return (
                context.reply("This question requires the connected agent services."),
                None,
                dashboard,
            )
        # Documents and whole investigations are read by the agents as asked. The rest is worded with its scope named.
        own = plan.intent in (
            "documents",
            "investigate",
            "compare_dealers",
        )
        question = body.question if own else context.question_for(plan)
        response = self.ask_agents(body, plan, question, dashboard)
        if (
            plan.intent == "action_why"
            and response["route"] != "abstain"
            and not response.get("recommendation")
            and plan.filters.dealer
        ):  # the full comparison now ranks another action first: check the one under discussion directly
            response = self.ask_agents(
                body, plan, f"Is {plan.action} feasible for {plan.filters.dealer}?", dashboard
            )
        if plan.intent == "inventory" and response["route"] == "data":
            found = context.local(plan, dashboard, self.dashboard)
            if isinstance(found, context.Fact):  # same service rows, shorter text
                response["brief"] = found.brief
                response["_about"] = {
                    "entity": found.entity,
                    "candidates": found.candidates,
                    "metric": found.metric,
                }
        if response["route"] == "abstain" and not response["validation"]["passed"]:
            found = context.local(plan, dashboard, self.dashboard)
            if isinstance(found, context.Fact):
                fallback = self.fact_response(plan, dashboard, found)
                fallback["trace"] = [*response["trace"], *fallback["trace"]]
                fallback["limitations"].insert(
                    0,
                    "The agent services did not complete. This answer uses the dashboard's own rows.",
                )
                return fallback, found, dashboard
        return response, None, dashboard

    def fact_response(self, plan, dashboard, fact):
        began = time.perf_counter()
        wanted = {r.get("dealer_id") or r.get("territory_id") for r in fact.records}
        records = [
            e for name in fact.feeds for e in dashboard["_evidence"].get(name, [])
        ]
        named = [e for e in records if e["scope"].get("dealer_id") in wanted - {None}]
        ids = [e["evidence_id"] for e in named or records][:12]
        result = context.reply("")
        result.update(
            answer=fact.answer,
            brief=fact.brief,
            route="data",
            limitations=fact.limitations,
            tables={fact.feeds[0]: fact.records} if fact.records else {},
            evidence=[
                {
                    "build": self.build,
                    "scope": plan.filters.model_dump(),
                    "period": dashboard["period"],
                    "snapshot": dashboard["date"],
                    "chart": context.LABELS.get(plan.key),
                    "source": " and ".join(fact.feeds),
                    "records": fact.records,
                    "provenance": dashboard["provenance"],
                    "classification": "Provisional forecast"
                    if fact.forecast
                    else "Observed",
                    "chart_evidence": ids,
                }
            ],
            trace=[
                {
                    "tool": "dashboard." + name,
                    "arguments": {"scope": plan.filters.model_dump()},
                    "duration_ms": round((time.perf_counter() - began) * 1000, 1),
                    "error": None,
                }
                for name in fact.feeds
            ],
        )
        return result

    def finish(self, body, plan, dashboard, response, fact, token, changed, started):
        """Adds what every answer carries, and remembers identifiers for the next question."""
        used = plan.filters
        about = response.pop("_about", None) or {}
        recommended = (response.get("recommendation") or {}).get("action_id", "")
        plan.action = recommended or plan.action
        entity = fact.entity if fact else about.get("entity", "")
        metric = (fact.metric if fact else about.get("metric", "")) or None
        answered = response["route"] != "abstain"
        forecast = (
            fact.forecast
            if fact
            else plan.intent in context.USES_RISKS | {"demand", "allocation", "scenario"}
        )
        ahead = context.window(dashboard) if dashboard and answered and forecast else None
        home = used.territory
        if dashboard and used.dealer and not home:
            home = context.place(used, dashboard).partition("(")[2].partition(")")[0]
        summary = response.get("summary") or {}
        read = [t["arguments"] for t in plan.trace if t["arguments"].get("tokens_in")]
        asked = summary.get("estimated_cost_usd", 0.0) is None or bool(read)
        response["trace"] = [*plan.trace, *response["trace"]]
        tokens = {
            k: (summary.get(k) or 0) + sum(t.get(k) or 0 for t in read)
            for k in ("tokens_in", "tokens_out")
        }
        response.update(
            conversation=token,
            scope_changed=changed,
            context={
                "page": body.page or None,
                "chart": context.LABELS.get(plan.key, plan.key) or None,
                "metric": metric if answered else None,
                "period": dashboard["period"] if dashboard else None,
                "territory": home or None,
                "dealer": used.dealer or None,
                "family": used.family or None,
                "forecast_window": f"{ahead[0]} – {ahead[1]}" if ahead else None,
                "data_date": self.cutoff.isoformat(),
            },
            suggestions=list(
                dict.fromkeys(
                    [
                        *(fact.options if fact and self.provider else ()),
                        *context.suggestions(
                            plan.intent,
                            plan,
                            dashboard,
                            entity,
                            bool(self.provider) and not self.sample,
                        ),
                    ]
                )
            )[:3]
            if dashboard and not response.get("clarification")
            else [],
            usage={
                "tokens_in": tokens["tokens_in"] if asked else None,
                "tokens_out": tokens["tokens_out"] if asked else None,
                "latency_ms": round((time.perf_counter() - started) * 1000),
                "estimated_cost_usd": None if asked else 0.0,
            },
        )
        response.setdefault("clarification", None)
        response.setdefault("brief", response["answer"].removeprefix("NOT ANSWERED. "))
        if dashboard:
            response["brief"] = context.with_names(response["brief"], dashboard)
        response.setdefault("limitations", [])
        named = [t["arguments"]["label"] for t in plan.trace if not t["error"] and t["arguments"].get("label") != "unsupported"]
        if named and answered:
            response["limitations"].insert(
                0,
                f"The rules could not place this question, so a language model matched it to: {context.MEANINGS.get(named[0], named[0])}.",
            )
        response.setdefault("tables", {})
        response.setdefault("recommendation", None)
        if dashboard and (answered or response["clarification"]):
            self.conversations.add(
                token,
                context.Turn(
                    scope=body.scope,
                    used=used,
                    intent=plan.intent,
                    chart=plan.key,
                    metric=metric or "",
                    entity=entity,
                    area=fact.area if fact else "",
                    candidates=tuple(
                        fact.candidates if fact else about.get("candidates", ())
                    ),
                    period=dashboard["period"],
                    forecast_window=" – ".join(map(str, ahead or ())),
                    evidence_ids=tuple(
                        e.get("evidence_id") or i
                        for e in response["evidence"][:12]
                        for i in (e.get("chart_evidence") or [""])[:12]
                    )[:12],
                    question=self.kept(body.question),
                    action=recommended,
                    ticket=response.get("ticket", ""),
                ),
            )
        return response

    def kept(self, question):
        """Question text worth remembering. Private data is not stored, and neither is text that cannot be checked."""
        try:
            from agents.outbound import private
        except ImportError:
            return ""
        return "" if private(question) else question[: context.MAX_QUESTION]

    def ask_agents(self, body, plan, question, dashboard=None):
        if not self.provider:
            raise ValueError("Provider unavailable")
        scope = plan.filters.resolve(self.cutoff)
        where = context.place(plan.filters, dashboard)
        request = body.request or secrets.token_hex(16)
        job = activity.current.get() or activity.Activity()
        stop = job.stop
        if stop.is_set() or job.elapsed() >= 23:
            return context.reply("Investigation cancelled." if stop.is_set() else "Data retrieval exceeded the time limit. Try narrower filters.")
        with self.lock:
            if self.running:
                raise Busy("An investigation is already running")
            self.running[request] = stop
        try:
            outcome = copilot.run(
                question, scope, investigate=self.provider, cancel=stop,
                on_progress=job.event, timeout_s=max(0.1, 24 - job.elapsed())
            )
        finally:
            with self.lock:
                self.running.pop(request, None)
        res = outcome.result
        if not res or copilot.stale_reason(res, self.build):
            failed = context.reply(
                "The investigation timed out or returned no current evidence. Please ask again."
            )
            failed["validation"] = {"passed": False, "failures": ["No current result"]}
            return failed
        if stop.is_set() or not res.validation.passed or res.validation.failures:
            reason = "The investigation failed validation or a service was unavailable."
            if any("deadline" in f for f in res.validation.failures):
                reason = "The investigation reached its time limit. Try asking for one dealer or one metric."
            return {
                "answer": "NOT ANSWERED. Investigation cancelled."
                if stop.is_set()
                else "NOT ANSWERED. " + reason,
                "validation": {
                    "passed": False,
                    "failures": ["Cancelled"]
                    if stop.is_set()
                    else [reason],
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
        response["place"] = where
        response["brief"] = summary_text(res, body.question)
        found = None
        if self.repo and res.route != "abstain":
            found = context.agent_brief(res, plan, where, self.action_names())
        if found:
            response["brief"] = found[0]
            response["_about"] = {
                "entity": found[1],
                "candidates": found[2],
                "metric": found[3],
            }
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
                if any(t.error and t.tool in {"gemini.generate", "agent.screen_relevance", "router.model_classify"} for t in res.trace):
                    response["brief"] = ("Gemini could not complete the investigation. Ask for a dashboard metric "
                                         "or retry the recommendation shortly.")
                else:
                    response["brief"] = "A data service did not respond. Please retry the investigation."
                response["route"] = "abstain"
                response["validation"] = {
                    "passed": False,
                    "failures": ["Service failure"],
                }
                response["charts"] = []
            return response
        rec = res.recommendation
        if rec:
            shown = context.with_names(where, dashboard) if dashboard else where
            told = context.explain(res, self.action_names(), shown)
            activity.mark("Checking review eligibility")
            blockers = self.review_blockers(rec, res, trace_id)
            if self.repo and not blockers and not save_review_evidence(
                self.root / "ops/traces" / (trace_id + ".json"), res
            ):
                blockers.append("The recommendation could not be matched to its saved evidence.")
            response["recommendation"].update(
                explanation=told["explanation"], reviewable=not blockers, review_blockers=blockers
            )
            if not blockers:
                token = secrets.token_hex(16)
                notes = {
                    "dealer_name": shown,
                    "issue": told["issue"],
                    "explanation": told["explanation"],
                    "impact": told["impact"],
                    "priority": self.priority(rec.subject_ids[0]),
                }
                with self.lock:
                    while len(self.pending) >= 100:
                        self.pending.pop(next(iter(self.pending)))
                    self.pending[token] = (time.monotonic(), body.scope, rec, trace_id, notes, self.space.get()[0])
                response["ticket"] = token
                response["brief"] = response["brief"].replace(
                    "Nothing is done until a person decides.",
                    "It can be sent to the Decision Center for review; nothing is done until a reviewer decides.",
                )
            else:
                response["brief"] = response["brief"].replace(
                    "Nothing is done until a person decides.",
                    f"Nothing is done until a person decides. It cannot be sent for review: {blockers[0]}",
                )
            if plan.intent == "action_why":
                if rec.action_id == plan.action:
                    response["brief"] = context.explain_brief(told["explanation"])
                    response["_about"] = {**response.get("_about", {}), "metric": "Recommendation explanation"}
        if plan.intent == "action_why" and (not rec or rec.action_id != plan.action):
            response["brief"] = (
                f"A fresh check no longer recommends {plan.action} for {where}, so that recommendation is not current. "
                "Ask what management should consider to see the current one."
            )
            response["recommendation"] = None
            response.pop("ticket", None)
        return response

    def review_blockers(self, rec, res, trace_id):
        """Why this recommendation cannot go to the Decision Center. Empty when it can."""
        out = []
        name = self.action_names().get(rec.action_id, rec.action_id)
        ids = {e.evidence_id for e in res.evidence}
        ids.update(e.evidence_id for result in res.results.values() for e in result.evidence)
        if self.repo and not trace_id:
            out.append("The investigation trace was not saved, so it cannot be checked again at review.")
        if not res.validation.passed or res.route == "abstain":
            out.append("The answer did not pass validation.")
        if rec.data_build_id != self.build:
            out.append("The recommendation comes from another data build.")
        if not set(rec.evidence_ids) <= ids:
            out.append("Some of the evidence it cites is missing from the investigation.")
        need = context.approvals(rec.unresolved_approvals)
        if rec.feasibility == "infeasible":
            out.append(f"{name} is infeasible under the sample policy, so there is nothing to approve.")
        elif self.repo and rec.action_id not in context.REVIEWED_ACTIONS:
            out.append(
                f"Decision review covers the dealer performance discussion (ACT-03) and the target review (ACT-10). "
                f"{name} needs {need or 'prerequisites'} confirmed outside this app first."
            )
        elif rec.feasibility == "conditional" and not (
            self.repo and rec.action_id == "ACT-10" and rec.unresolved_approvals == FINANCE
        ):
            out.append(f"It still needs {need or 'a missing prerequisite'}, which this app cannot record.")
        _, sandbox, store = self.space.get()
        if store is None and not sandbox:
            store = self.store
        state = store.state_of(proposal_id_for(rec)) if store else None
        if state:
            out.append(
                f"It is already in the Decision Center ({STATUS.get(state, state).replace('_', ' ')})."
            )
        return out

    def priority(self, dealer):
        """The dealer's place on the provisional review list, or None where the list is not available."""
        try:
            ranked = self.dashboard(Filters())["feeds"].get("priorities", {}).get("rows", [])
        except ValueError:
            return None
        row = next((r for r in ranked if r.get("dealer_id") == dealer), None)
        if not row or row.get("rank") is None:
            return None
        return f"{row['rank']} of {len(ranked)} on the review list (provisional risk order)"

    def decision(self, b, store=None, sandbox=False):
        store = store or self.store
        current = next(
            p
            for p in store.proposals()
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
        if sandbox:  # the ledger says who acted: a labelled simulated reviewer in a disposable sandbox
            b = b.model_copy(update={"reason": b.reason + " · Simulated reviewer (portfolio sandbox)"})
        if event == "resolve_approval":
            store.resolve_approval(b.request, pid, b.reason)
        elif event == "revalidate":
            store.recheck_resolution(b.request, pid)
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
            store.record_decision(
                b.request,
                rec,
                event,
                role,
                reason,
                b.review if event == "defer" else None,
            )
        elif event == "feedback":
            store.record_feedback(b.request, pid, role, b.rating, b.reason)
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
            store.record_outcome(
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
            store.advance(
                b.request, pid, event, role, b.reason, owner=b.owner or None
            )
        else:
            raise ValueError("Unsupported decision")

    def handle(self, action: str, b: Input, credential="", session=None):
        """`session` is the signed anonymous session id of a public visitor. Without a role key, that visitor's
        submissions, decisions, outcomes, queue and notifications use a disposable sandbox ledger. A role key, or no
        session at all, keeps the durable owner ledger and its credential checks."""
        self.check()
        owner = session is None or bool(self.review and self.review.holds(credential))
        if owner:
            space = (session, False, self.store)
        elif action in ("submit", "decision"):
            space = (session, True, self.sandboxes.get(session))
        else:  # reading creates nothing
            space = (session, True, self.sandboxes.peek(session))
        token = self.space.set(space)
        try:
            return self._handle(action, b, credential, *space)
        finally:
            self.space.reset(token)

    def _handle(self, action, b, credential, session, sandbox, store):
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
                {
                    k: v
                    for k, v in self.dashboard(b.scope).items()
                    if not k.startswith("_")
                },
                briefing=briefing if self.build in briefing else "",
                queue=list(self.queue(store, sandbox)) if store else [],
                actions=self.action_names(),
                notifications=[
                    n
                    for n in store.notifications()
                    if n["data_build_id"] == self.build
                ] if store else [],
                decision_mode="sandbox" if sandbox else "owner",
            )
            for item in response["queue"]:
                if item["chart"]:
                    self.attach_chart(item["chart"], b.scope, "outcome")
        elif b.build != self.build:
            raise ValueError("Stale request")
        elif action in ("progress", "cancel"):
            with self.lock:
                job = self.activities.get((session, b.request))
                if action == "cancel":
                    if job:
                        job.stop.set()
                    return {"cancelled": job is not None}
                return job.snapshot() if job else {"status": "pending", "stages": []}
        elif action == "ask":
            job = activity.Activity()
            key = (session, b.request or secrets.token_hex(16))
            with self.lock:
                if key in self.activities:
                    raise Busy("Duplicate request")
                self.activities[key] = job
            marker = activity.current.set(job)
            try:
                response = self.investigate(b)
                response.pop("place", None)
                status = "completed" if response["validation"]["passed"] else "failed"
                if job.stop.is_set() and job.elapsed() < 23:
                    status = "cancelled"
                job.add(status.capitalize())
                response["progress"] = job.snapshot(status)
            finally:
                activity.current.reset(marker)
                with self.lock:
                    self.activities.pop(key, None)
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
                    issued, filters, rec, trace_id, notes, asked_in = self.pending[b.ticket]
                    if filters != b.scope or time.monotonic() - issued > 1800 or asked_in != session:
                        raise ValueError("Stale proposal")
                    pid = proposal_id_for(rec)
                    if store.state_of(pid) and not any(h.request_id == b.ticket for h in store.history(pid)):
                        # Asked twice: the proposal is already under review. Say so; never queue it again.
                        return {"saved": False, "existing": True, "proposal": pid,
                                "status": STATUS.get(store.state_of(pid))}
                    if sandbox:
                        self.sandboxes.room(store)
                    store.submit(b.ticket, rec, "copilot", trace_id=trace_id, notes=notes)
                    response = {"saved": True, "proposal": pid}
                elif action == "decision":
                    if sandbox:
                        self.decision(b, store, sandbox=True)
                    elif self.review:
                        with self.review.authenticate(credential, b.event):
                            self.decision(b)
                    else:
                        self.decision(b)
                    response = {"saved": True}
                else:
                    raise ValueError("Unknown endpoint")
        self.check()
        return response


KNOWN_FAILURES = {
    "Stale proposal": (409, "This recommendation is out of date: the filters changed or it is more than 30 minutes old. "
                            "Ask the question again to get a fresh recommendation, then send that one."),
    "Stale request": (409, "The data snapshot changed since this page loaded. Reload the page."),
    "Approval locked": (409, "Approval stays locked until feasibility is verified, every required approval is resolved "
                             "and the simulation consent box is ticked."),
    "Reason and request ID required": (400, "Add a reason before confirming."),
    "Incomplete measurement": (400, "Complete every outcome field. The observed date cannot be in the future."),
}
GENERIC_FAILURES = {
    "dashboard": "The dashboard could not be loaded for these filters. Try again, or press Reset.",
    "ask": "The question could not be answered right now. Try again or rephrase it.",
    "submit": "The recommendation could not be sent for review. Try again.",
    "decision": "The decision could not be recorded. Nothing was changed. Try again.",
}


def failure_message(exc, action):
    """(HTTP status, plain message) for a failed request. Specific where the cause is known; never internal detail."""
    from pydantic import ValidationError

    from frontend.sandbox import SandboxFull
    from services.ops_store import IllegalTransition

    if isinstance(exc, SandboxFull):
        return 409, "Your practice workspace is full. Close the browser session to start a new one."
    if isinstance(exc, IllegalTransition):
        return 409, "That step is not allowed for this recommendation at its current stage."
    if isinstance(exc, ValidationError):
        return 400, "The request was not understood. Reload the page and try again."
    if isinstance(exc, KeyError) and action == "submit":
        return 409, ("This recommendation is no longer held by the server, which restarted. Ask the question again, "
                     "then send the new recommendation for review.")
    if isinstance(exc, StopIteration) and action == "decision":
        return 409, "That recommendation is not in your Decision Center any more. Refresh the page."
    if type(exc) is ValueError and str(exc) in KNOWN_FAILURES:
        return KNOWN_FAILURES[str(exc)]
    if isinstance(exc, (OSError, RuntimeError)) and action in ("submit", "decision"):
        return 503, "The decision store is temporarily unavailable. Nothing was changed. Try again in a minute."
    return 409, GENERIC_FAILURES.get(action, "The request could not be completed. Try again.")


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(DIST), **kwargs)

    def setup(self):
        super().setup()
        self.connection.settimeout(100)

    PUBLIC_API = {"progress": "progress", "dashboard": "dashboard", "ask": "ask", "cancel": "action", "submit": "action",
                  "decision": "action", "scenario": "action"}

    def authorized(self):
        if getattr(self.server, "public", False):
            return True  # public mode: no sign-in. Private actions are refused by the role key in the Product.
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

    def client_id(self):
        forwarded = ",".join(self.headers.get_all("X-Forwarded-For") or []).split(",")[-1].strip()
        try:
            return str(ipaddress.ip_address(forwarded))
        except ValueError:
            return self.client_address[0]

    def session_id(self):
        """The verified anonymous session id, or a newly issued one (cookie sent with this response)."""
        sessions = self.server.sessions
        sid = sessions.verify(public_access.cookie_value(self.headers.get("Cookie")))
        if sid is None:
            sid, token = sessions.issue()
            sessions.verify(token)
            self.new_cookie = sessions.header(token, bool(getattr(self.server, "protected", None)))
        return sid

    def end_headers(self):
        cookie = getattr(self, "new_cookie", None)
        if cookie:
            self.send_header("Set-Cookie", cookie)
            self.new_cookie = None
        super().end_headers()

    def send_head(self):
        # Plotly accounts for several MB on a fresh visit. Reuse compressed static assets.
        path = Path(self.translate_path(self.path)).resolve()
        if (path.suffix in {".js", ".css"} and path.is_relative_to(DIST.resolve())
                and path.is_file() and "gzip" in self.headers.get("Accept-Encoding", "")):
            payload = self.compressed(path, path.stat().st_mtime_ns)
            self.send_response(200)
            self.send_header("Content-Type", self.guess_type(str(path)))
            self.send_header("Vary", "Accept-Encoding")
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            return io.BytesIO(payload)
        return super().send_head()

    @staticmethod
    @lru_cache(maxsize=12)
    def compressed(path, modified):
        return gzip.compress(path.read_bytes(), compresslevel=4)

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
            if getattr(self.server, "public", False) and self.path.split("?", 1)[0] in ("/", "/index.html"):
                sessions = self.server.sessions
                if sessions.verify(public_access.cookie_value(self.headers.get("Cookie"))) is None:
                    token = sessions.issue()[1]  # registered on first API use, so page views hold no state
                    self.new_cookie = sessions.header(token, bool(getattr(self.server, "protected", None)))
            super().do_GET()

    def do_POST(self):
        if not self.authorized():
            return
        demo = getattr(self.server, "demo", None)
        public = getattr(self.server, "public", False)
        if demo and self.path not in ("/api/dashboard", "/api/ask"):
            self.send_error(403)
            return
        if public and self.path[5:] not in self.PUBLIC_API:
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
        if length > 16384:
            self.close_connection = True  # the body is not read
            self.respond(413, {"error": "The question is too long. Shorten it and try again."})
            return
        if (
            self.headers.get("X-AgriIntel") != "product"
            or length <= 0
            or self.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin"
            or not self.path.startswith("/api/")
        ):
            self.send_error(403)
            return
        action, sid = self.path[5:], None
        if public:
            sid = self.session_id()
            allowed, wait, message = self.server.usage.check(self.PUBLIC_API[action], sid, self.client_id())
            if not allowed:
                self.close_connection = True  # the body is not read
                self.respond(429, {"error": message}, {"Retry-After": str(wait)})
                return
        try:
            body = Input.model_validate_json(self.rfile.read(length))
            response = self.server.product.handle(
                action, body, self.headers.get("X-Review-Key", ""), session=sid
            )
            if public:
                if action == "ask" and isinstance(response, dict) and response.get("mode") == "llm":
                    self.server.usage.note_llm_call(int(response.get("llm_calls") or 1))
                if action == "dashboard" and isinstance(response, dict):
                    response["briefing_status"] = self.briefing_status()
            if demo:
                response.pop("ticket", None)
                if self.path == "/api/dashboard":
                    response.update(queue=[], notifications=[], readOnly=True)
            payload = json.dumps(response, allow_nan=False, default=str).encode()
        except Busy:
            self.respond(
                429,
                {"error": "Another question is still being answered. Try again in a few seconds."},
                {"Retry-After": "5"},
            )
            return
        except Exception as exc:  # noqa: BLE001 - sanitize failures at the HTTP boundary
            self.log_error("Adapter request failed (%s)", type(exc).__name__)
            status, message = failure_message(exc, self.path[5:])
            self.respond(status, {"error": message})
            return
        self.respond(200, payload)

    def briefing_status(self):
        from automation.schedule import briefing_status

        product = self.server.product
        try:
            return briefing_status(product.root, getattr(product, "store", None))
        except Exception:  # noqa: BLE001 - the dashboard must load without it
            return {"timezone": "America/Chicago", "schedule": "Weekdays 08:00 Central", "last_run": None,
                    "last_status": None, "delivered_to_slack": None,
                    "delivery_detail": "Briefing status unavailable.", "latest_brief": ""}

    def respond(self, status, payload, headers=None):
        if not isinstance(payload, bytes):
            payload = json.dumps(payload).encode()
        if len(payload) > 2048 and "gzip" in self.headers.get("Accept-Encoding", ""):
            payload = gzip.compress(payload, compresslevel=3)
            headers = {**(headers or {}), "Content-Encoding": "gzip", "Vary": "Accept-Encoding"}
        self.send_response(status)
        for name, value in {
            "Content-Type": "application/json",
            "Cache-Control": "no-store",
            "Content-Length": str(len(payload)),
            **(headers or {}),
        }.items():
            self.send_header(name, value)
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
        from concurrent.futures import ThreadPoolExecutor
        from frontend.sealed import warm

        def warm_dashboard():
            started = time.monotonic()
            product.dashboard(Filters())
            print(f"Dashboard ready in {time.monotonic()-started:.2f}s", flush=True)

        with ThreadPoolExecutor(max_workers=1) as pool:
            dashboard_ready = pool.submit(warm_dashboard)
            warm(product.cutoff)
            dashboard_ready.result()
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
        # Public by default when hosted. AGRI_PUBLIC_ACCESS=0 restores the Basic-auth review mode.
        server.public = os.getenv("AGRI_PUBLIC_ACCESS", "1") != "0"
        if server.public:
            public_access.attach(server)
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
        from automation.schedule import send_briefing, tick

        def feeds():
            return product.dashboard(Filters())["feeds"]

        def monitor():
            # Poll every minute so a replica that is only up for a short daily window still reaches the
            # briefing time. The full monitoring tick stays hourly.
            last = time.monotonic()
            while not shutdown.wait(60):
                try:
                    product.check()
                    if time.monotonic() - last >= 3600:
                        last = time.monotonic()
                        tick(datetime.now(UTC), hour=0, send=False, feeds=feeds)
                    send_briefing(datetime.now(UTC), feeds)
                except Exception as exc:  # noqa: BLE001 - keep monitoring after transient failures
                    print(f"Monitoring unavailable ({type(exc).__name__})", flush=True)

        tick(datetime.now(UTC), hour=0, send=False, feeds=feeds)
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
        product.sandboxes.close()  # remove visitors' disposable practice ledgers
        if args.agent_repo:
            from mcp_server.client import shutdown_service

            shutdown_service()


if __name__ == "__main__":
    main()
