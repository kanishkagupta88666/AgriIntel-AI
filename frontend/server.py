"""Local product adapter. No commercial execution or publication endpoint."""

import argparse
import base64
import json
import os
import re
import secrets
import threading
import time
from dataclasses import asdict
from datetime import date
from functools import lru_cache
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictFloat

from automation.alerts import from_performance
from contracts.models import Scope, ToolResult
from database import paths
from frontend import preview
from frontend.figures import VIEWS, build_charts, outcome_chart, pack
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
        self.provider = provider if not repo else None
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
                issues["demand"] = "Clear dealer scope for territory-family demand. Dealer-family predictive forecasts are unsupported."
            if scope.product_family:
                for key in ("risks", "priorities", "drivers", "forecast"):
                    issues[key] = "Clear the product family filter for dealer-level risk and revenue forecasts."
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
            "validation": "Independently checked (d25be7d)" if self.repo else status.validation_status,
            "provenance": {
                "Source": "Synthetic demonstration data",
                "Dataset": build,
                "Model package": preview.PACKAGE,
                "Analytical mart": preview.MART,
                "Reviewed runtime": preview.RUNTIME[:7],
                "Independent approval": "d25be7d",
                "Publication": "Isolated preview",
                "Snapshot age": f"{status.freshness_days} days",
                **{key.replace("_id", "").replace("_", " ").title(): self.pointer[key]
                   for key in ("risk_model_id", "forecast_model_id", "demand_model_id",
                               "opportunity_bundle_id", "applicability_id")},
            } if self.repo else None,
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

    def investigate(self, body):
        if not self.provider:
            raise ValueError("Provider unavailable")
        scope = body.scope.resolve(self.cutoff)
        outcome = copilot.run(body.question, scope, investigate=self.provider)
        res = outcome.result
        if not res or copilot.stale_reason(res, self.build):
            raise ValueError("Missing or stale response")
        if not res.validation.passed:
            raise ValueError("Investigation validation failed")
        if any(e.data_build_id != self.build and not e.data_build_id.startswith("index:")
               for result in res.results.values() for e in result.evidence):
            raise ValueError("Mixed investigation evidence")
        response = res.model_dump(mode="json", exclude={"results"})
        response["charts"] = [
            pack(render(spec, res.results[spec.result_ref], self.build))
            for spec in res.chart_specs
        ]
        rec = res.recommendation
        if (
            rec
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
                    self.pending[token] = (time.monotonic(), body.scope, rec)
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
        if event in HUMAN_DECISIONS:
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

    def handle(self, action: str, b: Input):
        self.check()
        if action == "dashboard":
            response = dict(
                self.dashboard(b.scope),
                queue=list(self.queue()),
                notifications=[
                    n
                    for n in self.store.notifications()
                    if n["data_build_id"] == self.build
                ],
            )
        elif b.build != self.build:
            raise ValueError("Stale request")
        elif action == "ask":
            response = self.investigate(b)
        elif action == "scenario":
            if not self.repo or b.price_change is None or b.rate_change is None:
                raise ValueError("Scenario requires the approved preview and both changes.")
            response = preview.read(
                self.repo, self.root, b.scope.resolve(self.cutoff),
                scenario=(b.price_change, b.rate_change),
            )
            checked_wire(response, self.build)
        else:
            with self.lock:
                self.check()
                if action == "submit":
                    issued, filters, rec = self.pending[b.ticket]
                    if filters != b.scope or time.monotonic() - issued > 1800:
                        raise ValueError("Stale proposal")
                    self.store.submit(b.ticket, rec, "copilot")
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

    def authorized(self):
        if not getattr(self.server, "demo", None):
            return True
        expected = b"Basic " + base64.b64encode(b"review:" + self.server.demo)
        if secrets.compare_digest(self.headers.get("Authorization", "").encode(), expected):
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

        host = self.headers.get("Host", "")
        if (host != self.server.domain if demo else host not in {
            f"127.0.0.1:{self.server.server_port}",
            f"localhost:{self.server.server_port}",
        }) or (
            self.headers.get("Origin") != ("https://" if demo else "http://") + host
        ):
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
            response = self.server.product.handle(self.path[5:], body)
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


def main():
    parser = argparse.ArgumentParser()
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
    if args.demo_domain and (not args.sample or args.root or
                             not re.fullmatch(r"[a-z0-9.-]+", args.demo_domain)):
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
        root = args.root or paths.data_root()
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
        product.provider = connect(args.agent_repo.resolve(), product.root, product.repo)
    bind = "0.0.0.0" if args.demo_domain and os.getenv("AGRI_CONTAINER") == "1" else "127.0.0.1"
    server = ThreadingHTTPServer((bind, args.port), Handler)
    server.domain = args.demo_domain
    if args.demo_domain:
        server.demo = Path(os.environ["DEMO_PASSWORD_FILE"]).read_bytes().strip()
        if len(server.demo) < 32:
            parser.error("Use a generated demo password of 32+ characters")
    server.product = product
    print(f"AgriIntel on http://127.0.0.1:{args.port} · {product.build}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
