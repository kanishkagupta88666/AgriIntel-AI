"""Data Health and provenance: what the snapshot is, how fresh it is, what was checked and what is missing.

Everything is read from the published artifacts at run time (active.json, manifest.json, the public manifests); no
figure from an audit report is written into the application.
"""
import csv
import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from database import paths

STALE_AFTER_DAYS = 7   # assumption: a dashboard snapshot older than a week is flagged stale


@dataclass
class Health:
    build_id: str
    as_of_date: date
    source_kind: str | None = None
    generator_version: str | None = None
    profile: str | None = None
    history_start: date | None = None
    history_end: date | None = None
    generated_at: str | None = None
    published_at: str | None = None
    freshness_days: int | None = None
    stale: bool = False
    validation_status: str = "unknown"
    validation_checks: int | None = None
    validated_by: str | None = None
    total_rows: int | None = None
    row_counts: dict[str, int] = field(default_factory=dict)
    models: dict[str, str | None] = field(default_factory=dict)
    public_documents: int | None = None
    public_documents_undated: int | None = None
    public_series: int | None = None
    limitations: list[str] = field(default_factory=list)


def _d(x):
    return date.fromisoformat(x) if isinstance(x, str) and x else None


def _csv_rows(path: Path) -> list[dict] | None:
    try:
        with path.open(newline="") as f:
            return list(csv.DictReader(f))
    except FileNotFoundError:
        return None


def load(root: Path | None = None, today: date | None = None) -> Health | None:
    active = paths.read_active(root)
    if not active or not active.get("data_build_id") or not active.get("as_of_date"):
        return None
    base = root or paths.data_root()
    h = Health(build_id=active["data_build_id"], as_of_date=_d(active["as_of_date"]), published_at=active.get("published_at"))
    h.models = {"risk model": active.get("risk_model_id"), "forecast model": active.get("forecast_model_id"),
                "search index": active.get("index_id")}
    h.freshness_days = ((today or date.today()) - h.as_of_date).days
    h.stale = h.freshness_days > STALE_AFTER_DAYS
    try:
        m = json.loads((paths.gold_dir(root) / h.build_id / "manifest.json").read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        m = None
        h.limitations.append("The build manifest is missing, so provenance and validation status are unknown.")
    if m:
        if m.get("data_build_id", h.build_id) != h.build_id:
            h.limitations.append("Manifest identity differs from the active snapshot. Metadata withheld.")
            return h
        h.generator_version = m.get("generator_version")
        h.source_kind, h.profile = m.get("source_kind"), m.get("profile")
        h.history_start, h.history_end = _d(m.get("history_start")), _d(m.get("history_end"))
        h.generated_at, h.total_rows = m.get("generated_at_utc"), m.get("total_rows")
        v = m.get("validation") or {}
        h.validation_status = v.get("status", "unknown")
        h.validation_checks = len(v.get("checks", [])) or None
        h.validated_by = (m.get("gold") or {}).get("validated_by")
        h.row_counts = (m.get("gold") or {}).get("row_counts", {})
        if m.get("note"):
            h.limitations.append(m["note"])
    for name, value in h.models.items():
        if not value:
            h.limitations.append(f"No {name} is published: anything that needs it is shown as unavailable.")
    if h.stale:
        h.limitations.append(f"The snapshot ends {h.freshness_days} days before today (stale after {STALE_AFTER_DAYS} days).")
    docs = _csv_rows(base / "manifests" / "public_documents.csv")
    series = _csv_rows(base / "manifests" / "public_data_sources.csv")
    if docs is not None:
        h.public_documents = len(docs)
        h.public_documents_undated = sum(1 for r in docs if not (r.get("publication_date") or "").strip())
        if h.public_documents_undated:
            h.limitations.append(f"{h.public_documents_undated} public documents state no publication date: usable for "
                                 "product context, not for time-based claims.")
    if series is not None:
        h.public_series = len(series)
    return h
