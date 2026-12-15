"""Reads the published-snapshot pointer (C2). Read-only: the app never writes to gold/."""
import json
from datetime import date
from pathlib import Path

from contracts.models import Contract
from database import paths


class ActivePointer(Contract):
    data_build_id: str
    as_of_date: date
    risk_model_id: str | None = None
    forecast_model_id: str | None = None
    index_id: str | None = None
    published_at: str | None = None


def data_root() -> Path:
    return paths.data_root()


def load_active(root: Path | None = None) -> ActivePointer | None:
    """The active snapshot, or None while nothing valid is published (null IDs mean not available yet)."""
    path = (root or data_root()) / "gold" / "active.json"
    try:
        raw = json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return None
    if not raw.get("data_build_id") or not raw.get("as_of_date"):
        return None
    known = {k: v for k, v in raw.items() if k in ActivePointer.model_fields}
    return ActivePointer(**known)
