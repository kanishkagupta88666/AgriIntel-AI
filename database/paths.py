"""Where published artifacts live (C1). One directory shared by all worktrees."""
import json
import os
from pathlib import Path

CHECKOUT_ROOT = Path(__file__).resolve().parents[1]


def data_root() -> Path:
    """AGRIINTEL_DATA_ROOT, or `data/` in this checkout (right for tests)."""
    env = os.environ.get("AGRIINTEL_DATA_ROOT")
    return Path(env).expanduser() if env else CHECKOUT_ROOT / "data"


def gold_dir(root: Path | None = None) -> Path:
    return (root or data_root()) / "gold"


def read_active(root: Path | None = None) -> dict | None:
    """The published pointer, or None when nothing has been published."""
    p = gold_dir(root) / "active.json"
    return json.loads(p.read_text()) if p.exists() else None
