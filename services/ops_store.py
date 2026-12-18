"""C9 operational store: append-only human decisions and the action lifecycle (README section 17), in SQLite.

Only Agent 3 writes here (`$AGRIINTEL_DATA_ROOT/ops/ops.sqlite`). Every change is one transactional insert into
`decisions`; the current state is the last row's `to_state`. A `request_id` is unique, so a retry returns the stored
decision and never creates a second action. A simulated work item only: nothing here executes a real transaction.
"""
import hashlib
import json
from contextvars import ContextVar

# Bound by the HTTP adapter, never populated from request JSON.
principal = ContextVar("principal", default=None)

import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, time, timezone
from pathlib import Path
from typing import Callable

from pydantic import BaseModel, ConfigDict

from contracts.models import Recommendation
from database import paths

# (event) -> (allowed from-states, to-state). Human decisions on a proposal come first.
TRANSITIONS: dict[str, tuple[tuple[str, ...], str]] = {
    "propose": (("(new)",), "Proposed"),
    "approve": (("Proposed",), "Approved"),
    "reject": (("Proposed",), "Rejected"),
    "defer": (("Proposed",), "Deferred"),
    "revalidate": (("Proposed",), "Proposed"),
    "request_review": (("Proposed",), "Proposed"),
    "modify": (("Proposed",), "Proposed"),
    "reassess": (("Deferred",), "Proposed"),
    "assign_owner": (("Approved",), "InProgress"),
    "complete": (("InProgress",), "Completed"),
    "cancel": (("InProgress",), "Cancelled"),
    "review_outcome": (("Completed",), "OutcomeReview"),
    "close": (("OutcomeReview", "Rejected", "Cancelled"), "Closed"),
}
NEEDS_REASON = {"reject", "defer", "modify", "cancel"}
HUMAN_DECISIONS = ("approve", "reject", "modify", "defer")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS operations (
 seq INTEGER PRIMARY KEY, kind TEXT NOT NULL, key TEXT NOT NULL, actor TEXT NOT NULL,
 build TEXT NOT NULL, body TEXT NOT NULL, at TEXT NOT NULL, UNIQUE(kind,key));
CREATE TRIGGER IF NOT EXISTS operations_immutable BEFORE UPDATE ON operations
 BEGIN SELECT RAISE(ABORT, 'immutable operation'); END;
CREATE TRIGGER IF NOT EXISTS operations_retain BEFORE DELETE ON operations
 BEGIN SELECT RAISE(ABORT, 'immutable operation'); END;
CREATE TABLE IF NOT EXISTS delivery_claims (key TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS decisions (
  seq INTEGER PRIMARY KEY AUTOINCREMENT,
  request_id TEXT NOT NULL UNIQUE,
  fingerprint TEXT NOT NULL,
  proposal_id TEXT NOT NULL,
  event TEXT NOT NULL,
  from_state TEXT NOT NULL,
  to_state TEXT NOT NULL,
  actor_role TEXT NOT NULL,
  reason TEXT NOT NULL,
  owner TEXT,
  next_review_at TEXT,
  needs_revalidation INTEGER NOT NULL,
  data_build_id TEXT NOT NULL,
  recommendation_json TEXT NOT NULL,
  decided_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS outcomes (
  seq INTEGER PRIMARY KEY AUTOINCREMENT, request_id TEXT NOT NULL UNIQUE, fingerprint TEXT NOT NULL,
  proposal_id TEXT NOT NULL, metric TEXT NOT NULL, baseline_value REAL NOT NULL, follow_up_value REAL NOT NULL,
  unit TEXT NOT NULL, observed_on TEXT NOT NULL, horizon_days INTEGER NOT NULL, actor_role TEXT NOT NULL,
  note TEXT NOT NULL, recorded_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS feedback (
  seq INTEGER PRIMARY KEY AUTOINCREMENT, request_id TEXT NOT NULL UNIQUE, fingerprint TEXT NOT NULL,
  proposal_id TEXT NOT NULL, actor_role TEXT NOT NULL, rating TEXT NOT NULL, comment TEXT NOT NULL,
  proposed_change TEXT, status TEXT NOT NULL, recorded_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS notification_log (
  seq INTEGER PRIMARY KEY AUTOINCREMENT, idempotency_key TEXT NOT NULL UNIQUE, channel TEXT NOT NULL, subject TEXT NOT NULL,
  severity TEXT NOT NULL, status TEXT NOT NULL, detail TEXT NOT NULL, data_build_id TEXT NOT NULL, recorded_at TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS notification_no_update BEFORE UPDATE ON notification_log
  BEGIN SELECT RAISE(ABORT, 'notification_log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS notification_no_delete BEFORE DELETE ON notification_log
  BEGIN SELECT RAISE(ABORT, 'notification_log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS outcomes_no_update BEFORE UPDATE ON outcomes
  BEGIN SELECT RAISE(ABORT, 'outcomes is append-only'); END;
CREATE TRIGGER IF NOT EXISTS outcomes_no_delete BEFORE DELETE ON outcomes
  BEGIN SELECT RAISE(ABORT, 'outcomes is append-only'); END;
CREATE TRIGGER IF NOT EXISTS feedback_no_update BEFORE UPDATE ON feedback
  BEGIN SELECT RAISE(ABORT, 'feedback is append-only'); END;
CREATE TRIGGER IF NOT EXISTS feedback_no_delete BEFORE DELETE ON feedback
  BEGIN SELECT RAISE(ABORT, 'feedback is append-only'); END;
CREATE INDEX IF NOT EXISTS decisions_proposal ON decisions(proposal_id, seq);
CREATE TRIGGER IF NOT EXISTS decisions_no_update BEFORE UPDATE ON decisions
  BEGIN SELECT RAISE(ABORT, 'decisions is append-only'); END;
CREATE TRIGGER IF NOT EXISTS decisions_no_delete BEFORE DELETE ON decisions
  BEGIN SELECT RAISE(ABORT, 'decisions is append-only'); END;
"""


class IllegalTransition(ValueError):
    pass


class RequestConflict(ValueError):
    """The request_id was already used for a different decision."""


class Decision(BaseModel):
    model_config = ConfigDict(frozen=True)
    request_id: str
    proposal_id: str
    event: str
    from_state: str
    to_state: str
    actor_role: str
    reason: str
    owner: str | None = None
    next_review_at: datetime | None = None
    needs_revalidation: bool = False
    data_build_id: str
    recommendation: Recommendation
    decided_at: datetime

    @property
    def next_review_date(self) -> date | None:
        return self.next_review_at.date() if self.next_review_at else None


class Outcome(BaseModel):
    """A before/after observation after an action. It is not evidence of uplift without a comparison group."""
    model_config = ConfigDict(frozen=True)
    request_id: str
    proposal_id: str
    metric: str
    baseline_value: float
    follow_up_value: float
    unit: str
    observed_on: date
    horizon_days: int
    actor_role: str
    note: str
    recorded_at: datetime

    @property
    def change(self) -> float:
        return self.follow_up_value - self.baseline_value

    basis: str = "simulated before/after observation; no comparison group, so not evidence of uplift"


class Feedback(BaseModel):
    model_config = ConfigDict(frozen=True)
    request_id: str
    proposal_id: str
    actor_role: str
    rating: str
    comment: str
    proposed_change: str | None = None
    status: str
    recorded_at: datetime


def default_path() -> Path:
    return paths.data_root() / "ops" / "ops.sqlite"


def proposal_id_for(rec: Recommendation) -> str:
    key = "|".join([rec.action_id, ",".join(sorted(rec.subject_ids)), rec.data_build_id])
    return "prop_" + hashlib.sha256(key.encode()).hexdigest()[:12]


def _row(r: sqlite3.Row) -> Decision:
    return Decision(request_id=r["request_id"], proposal_id=r["proposal_id"], event=r["event"],
                    from_state=r["from_state"], to_state=r["to_state"], actor_role=r["actor_role"], reason=r["reason"],
                    owner=r["owner"], next_review_at=r["next_review_at"],
                    needs_revalidation=bool(r["needs_revalidation"]), data_build_id=r["data_build_id"],
                    recommendation=Recommendation.model_validate_json(r["recommendation_json"]),
                    decided_at=datetime.fromisoformat(r["decided_at"]))


class OpsStore:
    def __init__(self, path: Path | str | None = None, clock: Callable[[], datetime] | None = None):
        self.path = Path(path) if path else default_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        con = sqlite3.connect(self.path, timeout=10)
        try:
            con.execute("PRAGMA journal_mode=WAL")
            con.executescript(_SCHEMA)
        finally:
            con.close()

    @contextmanager
    def _tx(self):
        con = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        con.row_factory = sqlite3.Row
        try:
            con.execute("PRAGMA journal_mode=WAL")
            con.execute("BEGIN IMMEDIATE")
            yield con
            con.execute("COMMIT")
        except BaseException:
            if con.in_transaction:
                con.execute("ROLLBACK")
            raise
        finally:
            con.close()

    def log(self, kind, key, build, body):
        with self._tx() as con:
            return con.execute("INSERT OR IGNORE INTO operations(kind,key,actor,build,body,at) VALUES (?,?,?,?,?,?)",
                (kind,key,(principal.get() or ("scheduler",))[0],build,json.dumps(body,allow_nan=False,default=str),
                 self._clock().isoformat())).rowcount == 1

    def records(self, kind, build, key=None, limit=30):
        with self._tx() as con:
            return [dict(dict(r),body=json.loads(r["body"])) for r in con.execute(
                "SELECT * FROM operations WHERE kind=? AND build=? AND (? IS NULL OR key=?) ORDER BY seq DESC LIMIT ?",
                (kind,build,key,key,limit))]

    def _authorize(self, con, role, request_id, event):
        user = principal.get()
        if user is None:  # trusted in-process Streamlit and fixture clients
            return
        name, authority = user
        if authority != "regional_manager" or role != authority:
            raise IllegalTransition("Manager required")
        if not request_id.strip():
            raise IllegalTransition("Request ID required")
        con.execute("INSERT OR IGNORE INTO operations(kind,key,actor,build,body,at) VALUES ('actor',?,?,?, ?,?)",
                    (request_id,name,"ledger",json.dumps(event),self._clock().isoformat()))
        row=con.execute("SELECT actor,body FROM operations WHERE kind='actor' AND key=?", (request_id,)).fetchone()
        if (row["actor"],json.loads(row["body"])) != (name,event):
            raise RequestConflict("Request already used")

    def _append(self, request_id: str, proposal_id: str, event: str, rec: Recommendation | None, actor_role: str,
                reason: str, owner: str | None = None, next_review_at: datetime | None = None, plan=None) -> Decision:
        if not request_id.strip():
            raise ValueError("request_id is required")
        if not actor_role.strip():
            raise ValueError("actor_role is required")
        if event in NEEDS_REASON and not reason.strip():
            raise ValueError(f"a reason is required to {event}")
        if event == "assign_owner" and not (owner and owner.strip()):
            raise ValueError("an owner is required to assign_owner")
        if event == "defer" and next_review_at is None:
            raise ValueError("next_review_date or next_review_at is required to defer")
        now = self._clock()
        if now.utcoffset() is None:
            raise ValueError("the store clock must be timezone-aware")
        if next_review_at is not None:
            if next_review_at.utcoffset() is None:
                raise ValueError("next_review_at must be timezone-aware")

        with self._tx() as con:
            self._authorize(con, actor_role, request_id, event)
            if plan and not con.execute("SELECT 1 FROM decisions WHERE request_id=?",(request_id,)).fetchone():
                if event!="approve" or plan["days"] not in (30,60) or not plan["unit"] or not plan["metric"]:
                    raise IllegalTransition("Missing simulated outcome plan")
                existing=con.execute("SELECT body FROM operations WHERE kind='plan' AND key=?",(proposal_id,)).fetchone()
                if existing and json.loads(existing[0])!=plan:
                    raise RequestConflict("Plan changed")
                con.execute("INSERT OR IGNORE INTO operations(kind,key,actor,build,body,at) VALUES ('plan',?,?,?,?,?)",
                            (proposal_id,(principal.get() or (actor_role,))[0],rec.data_build_id,json.dumps(plan,allow_nan=False),now.isoformat()))
            fp = hashlib.sha256(repr((proposal_id, event, actor_role, reason, owner, str(next_review_at),
                                      rec.model_dump_json() if rec else None)).encode()).hexdigest()
            if plan:
                fp=hashlib.sha256((fp+json.dumps(plan,sort_keys=True)).encode()).hexdigest()
            seen = con.execute("SELECT * FROM decisions WHERE request_id=?", (request_id,)).fetchone()
            if seen:
                if seen["fingerprint"] != fp:
                    raise RequestConflict(f"request_id {request_id} was already used for a different decision")
                return _row(seen)
            if next_review_at is not None and next_review_at <= now:
                raise ValueError("the review time must be after the decision time")
            last = con.execute("SELECT * FROM decisions WHERE proposal_id=? ORDER BY seq DESC LIMIT 1",
                               (proposal_id,)).fetchone()
            if rec is None:
                if last is None:
                    raise IllegalTransition(f"unknown proposal {proposal_id}")
                rec = Recommendation.model_validate_json(last["recommendation_json"])
            state = last["to_state"] if last else ("(new)" if event == "propose" else "Proposed")
            if principal.get() and not last and event != "propose":
                raise IllegalTransition("Submit the original proposal first")
            if last and event != "revalidate" and rec != _row(last).recommendation:
                raise IllegalTransition("Proposal changed")
            if event in ("approve","assign_owner","complete","review_outcome","revalidate") and (
                rec.feasibility != "verified" or rec.unresolved_approvals
                or (event != "revalidate" and last and last["needs_revalidation"])
            ):
                raise IllegalTransition("Conditional or infeasible action requires fresh verification and all approvals")
            if event == "request_review" and (not reason.strip() or rec.feasibility != "conditional"):
                raise IllegalTransition("Expected a conditional proposal and review context")
            allowed, to_state = TRANSITIONS[event]
            if state not in allowed:
                raise IllegalTransition(f"cannot {event} from {state}")
            if event == "close" and state == "OutcomeReview" and not con.execute(
                    "SELECT 1 FROM outcomes WHERE proposal_id=? LIMIT 1", (proposal_id,)).fetchone():
                raise IllegalTransition("a measured outcome must be saved before closing from OutcomeReview")
            check = con.execute(
                "SELECT event, request_id, recommendation_json FROM decisions WHERE proposal_id=? "
                "AND event IN ('modify','revalidate') ORDER BY seq DESC LIMIT 1", (proposal_id,)).fetchone()
            pending = bool(check and check["event"] == "modify")
            if event == "revalidate":
                if not pending or reason != check["request_id"] or rec.feasibility != "verified" or proposal_id_for(rec) != proposal_id:
                    raise IllegalTransition("fresh verified feasibility required for this modification")
            if event == "approve" and check:
                if pending or rec != Recommendation.model_validate_json(check["recommendation_json"]):
                    raise IllegalTransition("a fresh feasibility check is required for the modified proposal")
            if event == "approve" and rec.feasibility == "infeasible":
                raise IllegalTransition("cannot approve an infeasible recommendation")
            con.execute(
                "INSERT INTO decisions (request_id, fingerprint, proposal_id, event, from_state, to_state, actor_role,"
                " reason, owner, next_review_at, needs_revalidation, data_build_id, recommendation_json, decided_at)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (request_id, fp, proposal_id, event, state, to_state, actor_role, reason, owner,
                 next_review_at.isoformat() if next_review_at else None, int(event == "modify" or (pending and event in ("defer", "reassess"))),
                 rec.data_build_id, rec.model_dump_json(), now.isoformat()))
            return _row(con.execute("SELECT * FROM decisions WHERE request_id=?", (request_id,)).fetchone())

    def revalidate(self, request_id: str, proposal_id: str, evaluate: Callable[[Decision], Recommendation]) -> Decision:
        """Run the trusted evaluator outside the write lock, then bind its result to the exact edit."""
        edit = next((d for d in reversed(self.history(proposal_id)) if d.event == "modify"), None)
        if edit is None:
            raise IllegalTransition("no modification to evaluate")
        checked = Recommendation.model_validate(evaluate(edit).model_dump())
        return self._append(request_id, proposal_id, "revalidate", checked, "feasibility_service", edit.request_id)

    def record_decision(self, request_id: str, recommendation: Recommendation, decision: str, actor_role: str,
                        reason: str, next_review_date: date | None = None,
                        next_review_at: datetime | None = None, plan=None) -> Decision:
        """`next_review_at` is an aware timestamp (same-day review is fine if it is after the decision time).
        A bare `next_review_date` means the end of that day in UTC."""
        if decision not in HUMAN_DECISIONS:
            raise ValueError(f"decision must be one of {HUMAN_DECISIONS}")
        if next_review_at is None and next_review_date is not None:
            next_review_at = datetime.combine(next_review_date, time(23, 59, 59), tzinfo=timezone.utc)
        return self._append(request_id, proposal_id_for(recommendation), decision, recommendation, actor_role,
                            reason, next_review_at=next_review_at,plan=plan)

    def submit(self, request_id: str, recommendation: Recommendation, actor_role: str) -> Decision:
        """Put a validated recommendation in the approval queue. Once per proposal."""
        pid = proposal_id_for(recommendation)
        with self._tx() as con:
            seen = con.execute("SELECT 1 FROM decisions WHERE proposal_id=? AND request_id<>?", (pid, request_id)).fetchone()
        if seen:
            raise IllegalTransition("this proposal is already in the queue or decided")
        return self._append(request_id, pid, "propose", recommendation, actor_role, "")

    def advance(self, request_id: str, proposal_id: str, event: str, actor_role: str, reason: str,
                owner: str | None = None) -> Decision:
        if event in HUMAN_DECISIONS or event in ("propose", "revalidate") or event not in TRANSITIONS:
            raise ValueError(f"unknown lifecycle event {event}")
        return self._append(request_id, proposal_id, event, None, actor_role, reason, owner=owner)

    def history(self, proposal_id: str) -> list[Decision]:
        with self._tx() as con:
            return [_row(r) for r in con.execute("SELECT * FROM decisions WHERE proposal_id=? ORDER BY seq",
                                                 (proposal_id,))]

    def replay(self, proposal_id: str, cutoff: datetime) -> tuple[list[Decision], list[Outcome]]:
        """Replay events known at cutoff. Suppress future observations and unfinished horizons."""
        if cutoff.utcoffset() is None:
            raise ValueError("replay cutoff must be timezone-aware")
        from datetime import timedelta

        with self._tx() as con:
            events = [_row(r) for r in con.execute(
                "SELECT * FROM decisions WHERE proposal_id=? ORDER BY seq", (proposal_id,))]
            outcomes = [self._outcome(r) for r in con.execute(
                "SELECT * FROM outcomes WHERE proposal_id=? ORDER BY seq", (proposal_id,))]
        events = [e for e in events if e.decided_at <= cutoff]
        completed = next((e.decided_at for e in events if e.event == "complete"), None)
        return events, [o for o in outcomes if completed and o.recorded_at <= cutoff
                        and completed.date() + timedelta(days=o.horizon_days) <= o.observed_on
                        and o.observed_on <= cutoff.astimezone(timezone.utc).date()]

    def proposals(self) -> list[Decision]:
        """The latest decision row of every proposal, newest first."""
        with self._tx() as con:
            return [_row(r) for r in con.execute(
                "SELECT * FROM decisions WHERE seq IN (SELECT max(seq) FROM decisions GROUP BY proposal_id) ORDER BY seq DESC")]

    def record_outcome(self, request_id: str, proposal_id: str, metric: str, baseline: float, follow_up: float, unit: str,
                       observed_on: date, horizon_days: int, actor_role: str, note: str) -> Outcome:
        if not (request_id.strip() and actor_role.strip() and metric.strip()):
            raise ValueError("request_id, actor_role and metric are required")
        if horizon_days <= 0:
            raise ValueError("horizon_days must be positive")
        now = self._clock()
        fp = hashlib.sha256(repr((proposal_id, metric, baseline, follow_up, unit, str(observed_on), horizon_days,
                                  actor_role, note)).encode()).hexdigest()
        with self._tx() as con:
            self._authorize(con,actor_role,request_id,"outcome")
            seen = con.execute("SELECT * FROM outcomes WHERE request_id=?", (request_id,)).fetchone()
            if seen:
                if seen["fingerprint"] != fp:
                    raise RequestConflict(f"request_id {request_id} was already used for a different outcome")
                return self._outcome(seen)
            last = con.execute("SELECT to_state FROM decisions WHERE proposal_id=? ORDER BY seq DESC LIMIT 1",
                               (proposal_id,)).fetchone()
            if not last or last["to_state"] != "OutcomeReview":
                raise IllegalTransition("an outcome can only be saved in the OutcomeReview state")
            if principal.get():
                current = con.execute("SELECT * FROM decisions WHERE proposal_id=? ORDER BY seq DESC LIMIT 1",(proposal_id,)).fetchone()
                if _row(current).recommendation.feasibility != "verified" or horizon_days not in (30,60):
                    raise IllegalTransition("Verified action and 30/60 day review required")
                planned=con.execute("SELECT body FROM operations WHERE kind='plan' AND key=?",(proposal_id,)).fetchone()
                if planned:
                    plan=json.loads(planned[0])
                    if (plan["metric"],plan["unit"],plan["days"])!=(metric,unit,horizon_days):
                        raise IllegalTransition("Review must match the planned metric, unit and window")
                if con.execute("SELECT 1 FROM outcomes WHERE proposal_id=? AND horizon_days=? AND metric=?",
                               (proposal_id,horizon_days,metric)).fetchone():
                    raise IllegalTransition("Observation already recorded")
            con.execute("INSERT INTO outcomes (request_id, fingerprint, proposal_id, metric, baseline_value, follow_up_value,"
                        " unit, observed_on, horizon_days, actor_role, note, recorded_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                        (request_id, fp, proposal_id, metric, baseline, follow_up, unit, observed_on.isoformat(),
                         horizon_days, actor_role, note, now.isoformat()))
            return self._outcome(con.execute("SELECT * FROM outcomes WHERE request_id=?", (request_id,)).fetchone())

    @staticmethod
    def _outcome(r) -> Outcome:
        return Outcome(request_id=r["request_id"], proposal_id=r["proposal_id"], metric=r["metric"],
                       baseline_value=r["baseline_value"], follow_up_value=r["follow_up_value"], unit=r["unit"],
                       observed_on=r["observed_on"], horizon_days=r["horizon_days"], actor_role=r["actor_role"],
                       note=r["note"], recorded_at=datetime.fromisoformat(r["recorded_at"]))

    def outcomes(self, proposal_id: str | None = None) -> list[Outcome]:
        with self._tx() as con:
            q, a = ("SELECT * FROM outcomes WHERE proposal_id=? ORDER BY seq", (proposal_id,)) if proposal_id else \
                   ("SELECT * FROM outcomes ORDER BY seq", ())
            return [self._outcome(r) for r in con.execute(q, a)]

    def record_feedback(self, request_id: str, proposal_id: str, actor_role: str, rating: str, comment: str,
                        proposed_change: str | None = None) -> Feedback:
        """Reviewed feedback only: it is stored as `pending_review` and never changes a ranking by itself."""
        if rating not in ("helpful", "not_helpful"):
            raise ValueError("rating must be 'helpful' or 'not_helpful'")
        if not (request_id.strip() and actor_role.strip() and comment.strip()):
            raise ValueError("request_id, actor_role and comment are required")
        now = self._clock()
        fp = hashlib.sha256(repr((proposal_id, actor_role, rating, comment, proposed_change)).encode()).hexdigest()
        with self._tx() as con:
            self._authorize(con,actor_role,request_id,"feedback")
            seen = con.execute("SELECT * FROM feedback WHERE request_id=?", (request_id,)).fetchone()
            if seen:
                if seen["fingerprint"] != fp:
                    raise RequestConflict(f"request_id {request_id} was already used for different feedback")
                return self._feedback(seen)
            if not con.execute("SELECT 1 FROM decisions WHERE proposal_id=? LIMIT 1", (proposal_id,)).fetchone():
                raise IllegalTransition(f"unknown proposal {proposal_id}")
            con.execute("INSERT INTO feedback (request_id, fingerprint, proposal_id, actor_role, rating, comment, proposed_change,"
                        " status, recorded_at) VALUES (?,?,?,?,?,?,?,?,?)",
                        (request_id, fp, proposal_id, actor_role, rating, comment, proposed_change, "pending_review", now.isoformat()))
            return self._feedback(con.execute("SELECT * FROM feedback WHERE request_id=?", (request_id,)).fetchone())

    @staticmethod
    def _feedback(r) -> Feedback:
        return Feedback(request_id=r["request_id"], proposal_id=r["proposal_id"], actor_role=r["actor_role"],
                        rating=r["rating"], comment=r["comment"], proposed_change=r["proposed_change"], status=r["status"],
                        recorded_at=datetime.fromisoformat(r["recorded_at"]))

    def feedback(self, proposal_id: str | None = None) -> list[Feedback]:
        with self._tx() as con:
            q, a = ("SELECT * FROM feedback WHERE proposal_id=? ORDER BY seq", (proposal_id,)) if proposal_id else \
                   ("SELECT * FROM feedback ORDER BY seq", ())
            return [self._feedback(r) for r in con.execute(q, a)]

    def claim_delivery(self, key: str) -> bool:
        """Reserve before sending. Never retry an ambiguous external write automatically."""
        with self._tx() as con:
            return con.execute("INSERT OR IGNORE INTO delivery_claims SELECT ? WHERE NOT EXISTS "
                               "(SELECT 1 FROM notification_log WHERE idempotency_key=?)", (key, key)).rowcount == 1

    def log_notification(self, key: str, channel: str, subject: str, severity: str, status: str, detail: str,
                         data_build_id: str) -> tuple[dict, bool]:
        """Append once per idempotency key. Returns (row, created); a repeat returns the stored row unchanged."""
        with self._tx() as con:
            seen = con.execute("SELECT * FROM notification_log WHERE idempotency_key=?", (key,)).fetchone()
            if seen:
                return dict(seen), False
            con.execute("INSERT INTO notification_log (idempotency_key, channel, subject, severity, status, detail, data_build_id,"
                        " recorded_at) VALUES (?,?,?,?,?,?,?,?)",
                        (key, channel, subject, severity, status, detail, data_build_id, self._clock().isoformat()))
            return dict(con.execute("SELECT * FROM notification_log WHERE idempotency_key=?", (key,)).fetchone()), True

    def notifications(self, subject: str | None = None) -> list[dict]:
        with self._tx() as con:
            q, a = ("SELECT * FROM notification_log WHERE subject=? ORDER BY seq", (subject,)) if subject else \
                   ("SELECT * FROM notification_log ORDER BY seq", ())
            return [dict(r) for r in con.execute(q, a)]

    def state_of(self, proposal_id: str) -> str | None:
        h = self.history(proposal_id)
        return h[-1].to_state if h else None


def history(store: OpsStore, proposal_id: str) -> list[Decision]:
    return store.history(proposal_id)


def state_of(store: OpsStore, proposal_id: str) -> str | None:
    return store.state_of(proposal_id)
