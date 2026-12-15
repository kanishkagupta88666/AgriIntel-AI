"""C9 operational store: append-only human decisions and the action lifecycle (README section 17), in SQLite.

Only Agent 3 writes here (`$AGRIINTEL_DATA_ROOT/ops/ops.sqlite`). Every change is one transactional insert into
`decisions`; the current state is the last row's `to_state`. A `request_id` is unique, so a retry returns the stored
decision and never creates a second action. A simulated work item only: nothing here executes a real transaction.
"""
import hashlib
import os
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Callable

from pydantic import BaseModel, ConfigDict

from contracts.models import Recommendation

# (event) -> (allowed from-states, to-state). Human decisions on a proposal come first.
TRANSITIONS: dict[str, tuple[tuple[str, ...], str]] = {
    "approve": (("Proposed",), "Approved"),
    "reject": (("Proposed",), "Rejected"),
    "defer": (("Proposed",), "Deferred"),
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
  next_review_date TEXT,
  needs_revalidation INTEGER NOT NULL,
  data_build_id TEXT NOT NULL,
  recommendation_json TEXT NOT NULL,
  decided_at TEXT NOT NULL
);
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
    next_review_date: date | None = None
    needs_revalidation: bool = False
    data_build_id: str
    recommendation: Recommendation
    decided_at: datetime


def default_path() -> Path:
    root = Path(os.environ.get("AGRIINTEL_DATA_ROOT") or "data")
    return root / "ops" / "ops.sqlite"


def proposal_id_for(rec: Recommendation) -> str:
    key = "|".join([rec.action_id, ",".join(sorted(rec.subject_ids)), rec.data_build_id])
    return "prop_" + hashlib.sha256(key.encode()).hexdigest()[:12]


def _row(r: sqlite3.Row) -> Decision:
    return Decision(request_id=r["request_id"], proposal_id=r["proposal_id"], event=r["event"],
                    from_state=r["from_state"], to_state=r["to_state"], actor_role=r["actor_role"], reason=r["reason"],
                    owner=r["owner"], next_review_date=r["next_review_date"],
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

    def _append(self, request_id: str, proposal_id: str, event: str, rec: Recommendation | None, actor_role: str,
                reason: str, owner: str | None = None, next_review_date: date | None = None) -> Decision:
        if not request_id.strip():
            raise ValueError("request_id is required")
        if not actor_role.strip():
            raise ValueError("actor_role is required")
        if event in NEEDS_REASON and not reason.strip():
            raise ValueError(f"a reason is required to {event}")
        if event == "assign_owner" and not (owner and owner.strip()):
            raise ValueError("an owner is required to assign_owner")
        if event == "defer" and next_review_date is None:
            raise ValueError("next_review_date is required to defer")
        now = self._clock()
        if next_review_date is not None and next_review_date <= now.date():
            raise ValueError("next_review_date must be after today")
        with self._tx() as con:
            fp = hashlib.sha256(repr((proposal_id, event, actor_role, reason, owner, str(next_review_date),
                                      rec.model_dump_json() if rec else None)).encode()).hexdigest()
            seen = con.execute("SELECT * FROM decisions WHERE request_id=?", (request_id,)).fetchone()
            if seen:
                if seen["fingerprint"] != fp:
                    raise RequestConflict(f"request_id {request_id} was already used for a different decision")
                return _row(seen)
            last = con.execute("SELECT * FROM decisions WHERE proposal_id=? ORDER BY seq DESC LIMIT 1",
                               (proposal_id,)).fetchone()
            if rec is None:
                if last is None:
                    raise IllegalTransition(f"unknown proposal {proposal_id}")
                rec = Recommendation.model_validate_json(last["recommendation_json"])
            state = last["to_state"] if last else "Proposed"
            allowed, to_state = TRANSITIONS[event]
            if state not in allowed:
                raise IllegalTransition(f"cannot {event} from {state}")
            if event == "approve" and rec.feasibility == "infeasible":
                raise IllegalTransition("cannot approve an infeasible recommendation")
            con.execute(
                "INSERT INTO decisions (request_id, fingerprint, proposal_id, event, from_state, to_state, actor_role,"
                " reason, owner, next_review_date, needs_revalidation, data_build_id, recommendation_json, decided_at)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (request_id, fp, proposal_id, event, state, to_state, actor_role, reason, owner,
                 next_review_date.isoformat() if next_review_date else None, int(event == "modify"),
                 rec.data_build_id, rec.model_dump_json(), now.isoformat()))
            return _row(con.execute("SELECT * FROM decisions WHERE request_id=?", (request_id,)).fetchone())

    def record_decision(self, request_id: str, recommendation: Recommendation, decision: str, actor_role: str,
                        reason: str, next_review_date: date | None = None) -> Decision:
        if decision not in HUMAN_DECISIONS:
            raise ValueError(f"decision must be one of {HUMAN_DECISIONS}")
        return self._append(request_id, proposal_id_for(recommendation), decision, recommendation, actor_role,
                            reason, next_review_date=next_review_date)

    def advance(self, request_id: str, proposal_id: str, event: str, actor_role: str, reason: str,
                owner: str | None = None) -> Decision:
        if event in HUMAN_DECISIONS or event not in TRANSITIONS:
            raise ValueError(f"unknown lifecycle event {event}")
        return self._append(request_id, proposal_id, event, None, actor_role, reason, owner=owner)

    def history(self, proposal_id: str) -> list[Decision]:
        with self._tx() as con:
            return [_row(r) for r in con.execute("SELECT * FROM decisions WHERE proposal_id=? ORDER BY seq",
                                                 (proposal_id,))]

    def state_of(self, proposal_id: str) -> str | None:
        h = self.history(proposal_id)
        return h[-1].to_state if h else None


def history(store: OpsStore, proposal_id: str) -> list[Decision]:
    return store.history(proposal_id)


def state_of(store: OpsStore, proposal_id: str) -> str | None:
    return store.state_of(proposal_id)
