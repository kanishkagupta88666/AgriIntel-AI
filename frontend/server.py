"""Local product adapter. No commercial execution or publication endpoint."""

import argparse
import json
import os
import secrets
import threading
from contextvars import copy_context
from concurrent.futures import ThreadPoolExecutor
from frontend.access import Access
from services.ops_store import principal
from automation.interview import Replay

from dataclasses import asdict
from datetime import date
from functools import lru_cache
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictFloat

from automation.alerts import from_performance
from contracts.models import Scope, ToolResult, Recommendation
from database import paths
from frontend import preview
from frontend.figures import build_charts, outcome_chart, pack
from services import metrics
from services.ops_store import HUMAN_DECISIONS, OpsStore
from ui import copilot, data, health
from ui.charts import render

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
    job: str = ""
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
    expected: float | None = None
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
        self.store = OpsStore(ledger)
        self.cutoff = date.fromisoformat(self.pointer["as_of_date"])
        self.provider = provider
        self.replay = None
        self.tool_count = 0
        self.tasks = {}
        self.pool = ThreadPoolExecutor(max_workers=3)
        self.read_slots = threading.BoundedSemaphore(2)
        self.index = "idx_43f1ae99b483" if repo else None

        self.lock = threading.Lock()
        self.dashboard = lru_cache(maxsize=16)(self._dashboard)

    def warm(self):
        from mcp_server.client import get_service

        try:
            self.network()
            self.tool_count = len(
                get_service().run(lambda conn: conn.list_tools(), timeout=50)
            )
        except Exception:
            self.tool_count = 0

    def network(self):
        return self.dashboard(Filters())

    def verify(self):
        self.check()
        preview.validate(self.root, self.repo)
        for name, expected in {
            "chunks.parquet": "5bcf22901d6fa097eeb974cfd85a6f7c3f1dcacdb932c10798793a5784ecacd0",
            "embeddings.npy": "d2742f1b55ca51df78da23d6d9c163a5e6467fb6a93f950abd4087ae4a0f9663",
            "meta.json": "c6ae30759bb8c528c4fb35b683df10da3916808032da15ae334a0b347ed3b066",
        }.items():
            if preview.digest(self.root / "index" / self.index / name) != expected:
                raise ValueError("Unrecognized knowledge index")

    def check(self):
        if (
            self.index
            and json.loads((self.root / "index/current.json").read_text())["index_id"]
            != self.index
        ):
            raise ValueError("Index changed")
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
            source = {
                "map": "dealers",
                "gaps": "dealers",
                "stock": "inventory",
                "aging": "inventory",
                "bridge": "forecast",
                "forecast": "forecast",
                "shap": "drivers",
                "funnel": "crm",
            }.get(key, "sales")
            sources = [source, "dealers"] if key == "forecast" else [source]
            fig["layout"]["meta"]["evidence_ids"] = [
                ev["evidence_id"] for name in sources for ev in wire[name]["evidence"]
            ]
        result = {
            k: {"rows": v["rows"], "warnings": v["warnings"]} for k, v in wire.items()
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
                "Knowledge index": self.index,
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
            history = self.store.history(pid)
            ticket = self.store.records("ticket", self.build, history[0].request_id)
            investigation = ticket[0]["body"]["investigation"] if ticket else ""
            answer = (
                self.store.records("answer", self.build, investigation)
                if investigation
                else []
            )
            payload = answer[0]["body"]["result"] if answer else {}
            region = next(
                (
                    r.get("territory_id")
                    for r in payload.get("tables", {})
                    .get("get_dealer_performance", {})
                    .get("rows", [])
                ),
                None,
            )
            plan = self.store.records("plan", self.build, pid)
            target = plan[0]["body"] if plan else None
            from datetime import timedelta

            completed = next(
                (d.decided_at for d in history if d.event == "complete"), None
            )
            if target and completed:
                target["due"] = (
                    (completed + timedelta(days=target["days"])).date().isoformat()
                )
            yield dict(
                plan=target,
                investigation=investigation,
                territory=region,
                evidence=[
                    e
                    for e in payload.get("evidence", [])
                    if e["evidence_id"] in p.recommendation.evidence_ids
                ],
                **p.model_dump(mode="json"),
                outcomes=[x.model_dump(mode="json") for x in outcomes],
                feedback=[x.model_dump(mode="json") for x in self.store.feedback(pid)],
                history=[
                    x.model_dump(mode="json", exclude={"recommendation"})
                    for x in self.store.history(pid)
                ],
                chart=outcome_chart(self.build, outcomes[-1]) if outcomes else None,
            )

    def start(self, b):
        if not b.request or not b.question or not self.provider:
            raise ValueError
        actor = principal.get()[0]
        with self.lock:
            if b.request in self.tasks:
                if self.tasks[b.request]["actor"] != actor:
                    raise ValueError
                return {"id": b.request}
            if len(self.tasks) >= 6:
                raise ValueError
            if not self.store.log(
                "question",
                b.request,
                self.build,
                dict(
                    question=b.question,
                    scope=b.scope.model_dump(),
                    as_of=b.scope.through or self.cutoff.isoformat(),
                    index=self.index,
                    models=self.pointer,
                    metric="reviewed runtime 5972952",
                    source="fixture" if self.sample else "demo",
                ),
            ):
                raise ValueError("Duplicate request")
            self.tasks[b.request] = {"actor": actor, "stages": []}
            self.pool.submit(copy_context().run, self._worker, b)
        return {"id": b.request}

    def _worker(self, b):
        def update(stage, detail):
            with self.lock:
                stages = self.tasks[b.request]["stages"]
                if stage != "done" and stage not in stages:
                    stages.append(stage)

        try:
            result = self.investigate(b, update)
            self.check()
            self.store.log(
                "answer",
                b.request,
                self.build,
                dict(
                    result=result,
                    question=b.question,
                    scope=b.scope.model_dump(),
                    stages=self.tasks[b.request]["stages"] + ["done"],
                ),
            )
        except Exception:
            self.store.log("error", b.request, self.build, {"status": "unavailable"})
        finally:
            with self.lock:
                self.tasks.pop(b.request, None)

    def saved(self, key=None):
        for row in self.store.records("answer", self.build, key, limit=12):
            if row["actor"] == principal.get()[0]:
                yield dict(row["body"], id=row["key"], at=row["at"])

    def investigate(self, body, progress=None):
        if not self.provider:
            raise ValueError("Provider unavailable")
        scope = body.scope.resolve(self.cutoff)
        if self.repo:
            # Pin knowledge to the selected cutoff and pass the full observation window.
            scope = scope.model_copy(update={"as_of_date": scope.period_end})
            res = self.provider(
                body.question, scope, body.request, on_progress=progress
            )
        else:
            outcome = copilot.run(body.question, scope, investigate=self.provider)
            res = outcome.result
        if not res or copilot.stale_reason(res, self.build):
            raise ValueError("Missing or stale response")
        response = res.model_dump(mode="json", exclude={"results"})
        if progress and res.validation.passed and res.route != "abstain":
            progress("validate", "Checking response and version")
        response["trace"] = [
            dict(tool=e.tool, ms=e.duration_ms, status="failed" if e.error else "ok")
            for e in res.trace
        ]
        response["tables"] = {
            k: dict(rows=r.rows, warnings=r.warnings) for k, r in res.results.items()
        }
        response["charts"] = [
            pack(render(spec, res.results[spec.result_ref], self.build))
            for spec in res.chart_specs
        ]
        rec = res.recommendation
        if (
            rec
            and scope.as_of_date == self.cutoff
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
            response["review_options"] = []
            for candidate in [rec, *res.review_options]:
                if (
                    candidate.data_build_id != self.build
                    or not candidate.evidence_ids
                    or not set(candidate.evidence_ids) <= ids
                    or candidate.feasibility == "infeasible"
                ):
                    continue
                token = secrets.token_hex(16)
                self.store.log(
                    "ticket",
                    token,
                    self.build,
                    dict(
                        scope=body.scope.model_dump(),
                        recommendation=candidate.model_dump(mode="json"),
                        investigation=body.request,
                    ),
                )
                if candidate == rec:
                    response["ticket"] = token
                else:
                    response["review_options"].append(
                        dict(rec=candidate.model_dump(mode="json"), ticket=token)
                    )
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
            (principal.get() or ("demo", "regional_manager"))[1],
            b.event,
            current.recommendation,
        )
        if event in HUMAN_DECISIONS:
            if event == "approve" and self.repo and b.expected is None:
                raise ValueError("Simulated estimate required")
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
                plan=dict(
                    metric=b.metric,
                    unit=b.unit,
                    expected=b.expected,
                    days=b.horizon_days,
                )
                if event == "approve" and b.expected is not None
                else None,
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
            "request_review",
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

    def handle(self, action: str, b: Input):
        self.check()
        if b.request and len(b.request) > 128:
            raise ValueError
        if action == "dashboard":
            user = principal.get() or ("demo", "regional_manager")
            if user[1] == "viewer":
                with self.read_slots:
                    public = dict(
                        self.dashboard(b.scope),
                        queue=[],
                        notifications=[],
                        available=False,
                        identity="Read-only demonstration",
                    )
                public["feeds"] = {
                    k: v
                    for k, v in public["feeds"].items()
                    if k
                    in {
                        "kpis",
                        "dealers",
                        "sales",
                        "inventory",
                        "risks",
                        "forecast",
                        "drivers",
                        "market",
                        "demand",
                        "priorities",
                        "behind",
                    }
                }
                return public
            response = dict(
                self.dashboard(b.scope),
                identity="Demo · " + user[0] + " · " + user[1],
                automation=self.replay.state() if self.replay else None,
                queue=list(self.queue()),
                notifications=[
                    n
                    for n in self.store.notifications()
                    if n["data_build_id"] == self.build
                ],
            )
        elif b.build != self.build:
            raise ValueError("Stale request")
        elif action == "start":
            return self.start(b)
        elif action == "history":
            return list(self.saved())
        elif action == "progress":
            with self.lock:
                task = self.tasks.get(b.request)
                if task and task["actor"] == principal.get()[0]:
                    return {"stages": list(task["stages"])}
            return next(self.saved(b.request))
        elif action == "run":
            if not b.request or not self.replay:
                raise ValueError
            self.replay.run(b.job, b.request)
            return {"saved": True}
        elif action == "health":
            return dict(
                build=self.build,
                index=self.index,
                available=bool(self.provider),
                cache=self.dashboard.cache_info()._asdict(),
                tools=self.tool_count,
                scheduler=bool(self.replay and self.replay.scheduler.running),
            )
        elif action == "ask" and not self.repo:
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
                    from datetime import datetime, timezone

                    ticket = self.store.records("ticket", self.build, b.ticket)[0]
                    if (
                        ticket["actor"] != (principal.get() or ("scheduler",))[0]
                        or ticket["body"]["scope"] != b.scope.model_dump()
                        or (
                            datetime.now(timezone.utc)
                            - datetime.fromisoformat(ticket["at"])
                        ).total_seconds()
                        > 1800
                    ):
                        raise ValueError("Stale proposal")
                    rec = Recommendation.model_validate(
                        ticket["body"]["recommendation"]
                    )
                    self.store.submit(
                        b.ticket, rec, (principal.get() or ("demo", "copilot"))[1]
                    )
                elif action == "decision":
                    self.decision(b)
                else:
                    raise ValueError("Unknown endpoint")
            response = {"saved": True}
        self.check()
        return response


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(DIST), **kwargs)

    def log_message(self, *args):
        pass  # paths and headers may contain secrets

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        super().end_headers()

    def access(self):
        return getattr(self.server, "access", None) or Access(
            "local", self.server.server_port
        )

    def do_GET(self, head=False):
        try:
            self.access().identify(self.headers)
            path = self.path.split("?")[0]
            if path != "/" and not (DIST / path.lstrip("/")).resolve().is_relative_to(
                DIST.resolve()
            ):
                raise PermissionError
            if path != "/" and not (DIST / path.lstrip("/")).is_file():
                raise PermissionError
        except Exception:
            self.send_error(403)
            return
        if head:
            super().do_HEAD()
        else:
            super().do_GET()

    def do_HEAD(self):
        self.do_GET(True)

    def do_POST(self):
        try:
            identity = self.access().allow(self.headers, self.path[5:])
        except Exception:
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
            token = principal.set(identity)
            try:
                response = self.server.product.handle(self.path[5:], body)
            finally:
                principal.reset(token)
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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--mode", choices=["local", "named", "temporary"], default="local"
    )
    parser.add_argument(
        "--zone", default=os.getenv("AGRIINTEL_TIMEZONE", "America/Chicago")
    )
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
    if args.sample:
        from tests.e2e.fixture_entry import investigate
        from tests.services.fixture_snapshot import make

        root = args.root or LOCAL / "browser-sample"
        if not args.root and not (root / "gold/active.json").exists():
            make(root)
        ledger = LOCAL / "sample.sqlite"
        provider = investigate
    else:
        root = args.root or paths.data_root()
        ledger = root / "ops/ops.sqlite"
        provider = (
            copilot.load_investigate() if not os.getenv(copilot.ENTRY_ENV) else None
        )
    os.environ["AGRIINTEL_DATA_ROOT"] = str(root.resolve())
    if args.mode != "local" and not args.data_repo:
        parser.error("Remote access requires isolated v2")
    access = Access(args.mode, args.port)
    if args.data_repo:
        os.environ.update(
            AGRIINTEL_RUNTIME=str(args.data_repo.resolve()),
            HF_HUB_OFFLINE="1",
            AGRIINTEL_INDEX_ID="idx_43f1ae99b483",
        )
        from agents.workflow import investigate

        provider = None if args.mode == "temporary" else investigate
        os.environ["AGRIINTEL_LEDGER_MODE"] = args.mode
        ledger = root / "ops" / (args.mode + ".sqlite")
    product = Product(
        root.resolve(),
        ledger,
        sample=args.sample,
        repo=args.data_repo.resolve() if args.data_repo else None,
        provider=provider,
    )
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    server.product = product
    server.access = access
    product.check()
    if args.data_repo:
        product.verify()
    if args.data_repo and args.mode != "temporary":
        product.replay = Replay(product, args.zone, access.base)
        product.replay.scheduler.start()
        product.pool.submit(product.warm)
    print(f"AgriIntel on http://127.0.0.1:{args.port} · {product.build}", flush=True)
    try:
        server.serve_forever()
    finally:
        server.server_close()
        if product.replay:
            product.replay.scheduler.shutdown(wait=False)


if __name__ == "__main__":
    main()
