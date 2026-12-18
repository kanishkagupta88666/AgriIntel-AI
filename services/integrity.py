"""Pinned S42 candidate. Legacy builds retain their existing contracts."""

import json
from functools import lru_cache

from database import paths
from pipelines.gold.package_candidate import sha
from services.metrics import ModelUnavailable

BUILD = "syn-interview-s42-v2.0-3a0ed2a85d"
PIN = paths.CHECKOUT_ROOT / "config" / "candidate_integrity.json"
KEYS = ("risk_model_id", "forecast_model_id", "demand_model_id", "opportunity_bundle_id", "applicability_id")


@lru_cache(maxsize=256)
def _digest(path, stamp):
    return sha(path)


def verify(a, root):
    if not a or (a.get("data_build_id") != BUILD and not any("3a0ed2a85d" in str(a.get(k)) for k in KEYS)):
        return
    if not any(a.get(k) for k in KEYS):
        return  # warehouse without predictions
    try:
        pin = json.loads(PIN.read_text())
        if a["data_build_id"] != BUILD or any(a[k] != pin[k] for k in (*KEYS, "policy_sha256")):
            raise ValueError("unapproved dependency set")
        for rel, expected in pin["files"].items():
            path = (root or paths.data_root()) / rel
            st = path.stat()
            if _digest(path, (st.st_ino, st.st_ctime_ns, st.st_size)) != expected:
                raise ValueError(f"changed {rel}")
        for k in KEYS:
            card = json.loads(((root or paths.data_root()) / "models" / a[k] / "card.json").read_text())
            if (
                card["model_id"] != a[k]
                or card["data_build_id"] != BUILD
                or card["compatible_data_build_ids"] != [BUILD]
            ):
                raise ValueError("incompatible card")
        if card["models"] != {k: a[k] for k in KEYS[:-1]}:
            raise ValueError("incompatible policy")
    except (OSError, KeyError, ValueError, TypeError) as exc:
        raise ModelUnavailable(f"candidate integrity failure: {exc}") from exc
