"""Local simulation only. Roles come from distinct private credentials, never the question or request body."""

from contextlib import contextmanager
from contextvars import ContextVar
import json
import os
import re
import secrets

from contracts.models import Scope
from services.ops_store import IllegalTransition

FINANCE = ["sales_finance_target_approval"]


async def _evaluate(connection, rec, cutoff):
    from mcp_server.client import ToolSession

    async with ToolSession(connection) as session:
        session.data_build_id = rec.data_build_id
        return await session.evaluate_action(
            rec.action_id, Scope(as_of_date=cutoff, dealer_id=rec.subject_ids[0])
        )


def evaluate(rec, cutoff):
    from mcp_server.client import get_service

    return get_service().run(_evaluate, rec, cutoff, timeout=8)


class Review:
    def __init__(self, root, cutoff):
        self.root, self.cutoff = root, cutoff
        self.actor = ContextVar("review_actor", default=None)
        folder = root / "ops" / "access"
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.keys = {}
        for role in ("regional_manager", "sales_finance"):
            path = folder / role
            if not path.exists():
                with os.fdopen(
                    os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w"
                ) as f:
                    f.write(secrets.token_hex(32))
            if (
                path.is_symlink()
                or path.stat().st_mode & 0o077
                or path.stat().st_uid != os.getuid()
            ):
                raise PermissionError("Private review credential required")
            key = path.read_text().strip()
            if not re.fullmatch("[a-f0-9]{64}", key) or key in self.keys.values():
                raise PermissionError("Invalid or duplicate role credential")
            self.keys[role] = key

    @contextmanager
    def authenticate(self, credential, event):
        role = "sales_finance" if event == "resolve_approval" else "regional_manager"
        if not secrets.compare_digest(self.keys[role], credential):
            raise IllegalTransition("Role authentication required")
        token = self.actor.set(role)
        try:
            yield
        finally:
            self.actor.reset(token)

    def simulated(self):
        """A gate for one disposable portfolio sandbox ledger, never the durable one.

        The visitor acts as a labelled simulated reviewer, so the role comes from the event instead of a credential.
        Every other check below still runs: stored proposal and receipt, saved trace, finance resolution before
        revalidation, and a fresh read-only feasibility check."""

        def gate(con, pid, event, role, rec, last):
            token = self.actor.set(
                "sales_finance" if event == "resolve_approval" else "regional_manager"
            )
            try:
                return self(con, pid, event, role, rec, last)
            finally:
                self.actor.reset(token)

        return gate

    def holds(self, credential):
        """True when the credential is one of the private role keys."""
        return bool(credential) and any(
            secrets.compare_digest(key, credential) for key in self.keys.values()
        )

    def __call__(self, con, pid, event, role, rec, last):
        expected = (
            "sales_finance" if event == "resolve_approval" else "regional_manager"
        )
        if not last or self.actor.get() != expected or role != expected:
            raise IllegalTransition("Authenticated role and stored proposal required")
        receipt = con.execute(
            "SELECT * FROM investigation_receipts WHERE proposal_id=?", (pid,)
        ).fetchone()
        if not receipt or not re.fullmatch("[a-f0-9]{32}", receipt["trace_id"]):
            raise IllegalTransition("Missing investigation receipt")
        original = json.loads(receipt["recommendation_json"])
        trace = json.loads(
            (self.root / "ops/traces" / (receipt["trace_id"] + ".json")).read_text()
        )
        if (
            trace["request_id"] != receipt["trace_id"]
            or trace["recommendation"] != original
            or trace["route"] != "investigation"
            or not set(rec.evidence_ids) <= set(trace["evidence_ids"])
            or trace["builds"] != [rec.data_build_id]
            or not trace["validation"]["passed"]
            or trace["validation"]["failures"]
            or any(t["error"] for t in trace["trace"])
            or not any(
                t["tool"] == "evaluate_action"
                and t["arguments"]["action_id"] == rec.action_id
                and t["arguments"]["scope"]["dealer_id"] == rec.subject_ids[0]
                and t["arguments"]["expected_build_id"] == rec.data_build_id
                for t in trace["trace"]
            )
        ):
            raise IllegalTransition("Invalid investigation")
        if con.execute(
            "SELECT 1 FROM decisions WHERE proposal_id=? AND event='modify'", (pid,)
        ).fetchone():
            raise IllegalTransition("Free-text edits require a new investigation")
        resolution = con.execute(
            "SELECT * FROM decisions WHERE proposal_id=? AND event='resolve_approval' AND actor_role='sales_finance'",
            (pid,),
        ).fetchone()
        if event == "resolve_approval":
            if (
                resolution
                or rec.action_id != "ACT-10"
                or rec.feasibility != "conditional"
                or rec.unresolved_approvals != FINANCE
            ):
                raise IllegalTransition(
                    "Only target review has a resolvable finance prerequisite"
                )
        if event == "revalidate" and (
            not resolution or last["seq"] != resolution["seq"]
        ):
            raise IllegalTransition(
                "A separate authenticated finance resolution is required"
            )
        resolved = bool(resolution)
        if resolved:
            if (
                original["action_id"] != "ACT-10"
                or original["unresolved_approvals"] != FINANCE
            ):
                raise IllegalTransition("Incorrect resolution")
            original.update(
                feasibility="verified",
                unresolved_approvals=[],
                rationale="Simulated target review only. Finance resolution recorded. No target change.",
            )
        if original != rec.model_dump(mode="json") or len(rec.subject_ids) != 1:
            raise IllegalTransition("Unverified revision")
        # Fresh read-only MCP check while the ledger writer holds BEGIN IMMEDIATE.
        check = evaluate(rec, self.cutoff)
        if (
            not check.get("checked", True)
            or check.get("attainment") is None
            or not check.get("window")
            or check["window"]["period_end"] != self.cutoff.isoformat()
            or check["dealer_id"] != rec.subject_ids[0]
            or check["action_id"] != rec.action_id
            or check["data_build_id"] != rec.data_build_id
            or check["playbook_version"] != rec.playbook_version
            or not set(rec.evidence_ids) <= set(check["evidence_ids"])
        ):
            raise IllegalTransition("Evidence or prerequisites missing")
        if resolved or event == "resolve_approval":
            if (
                check["variant"] != "review_target"
                or check["feasibility"] != "conditional"
                or check["unresolved_approvals"] != FINANCE
            ):
                raise IllegalTransition("Finance review no longer applicable")
        elif (
            check["feasibility"] != "verified"
            or check["unresolved_approvals"]
            or rec.action_id not in {"ACT-03", "ACT-10"}
        ):
            raise IllegalTransition("Feasibility not verified")
