"""Shared helpers for public data acquisition: HTTP fetch, hashing, manifest rows.

All data fetched here is REAL PUBLIC data (source_kind="public"). Nothing in this
package generates or imputes observations.
"""
import csv
import hashlib
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BRONZE = ROOT / "data" / "bronze" / "public"          # raw downloads, git-ignored
SILVER = ROOT / "data" / "silver" / "public"          # normalized observations, git-ignored
MANIFEST_DIR = ROOT / "data" / "manifests"            # committed metadata only
UA = "Mozilla/5.0 (AgriIntel-PoC research prototype; public data cache)"
# SEC EDGAR rejects browser-like agents; it asks for "name contact". No personal data used.
SEC_UA = "AgriIntel-PoC research prototype admin@agriintel-poc.invalid"

MANIFEST_FIELDS = [
    "source_id", "kind", "title", "publisher", "url", "publication_date",
    "retrieved_utc", "geography", "coverage_start", "coverage_end", "record_count",
    "unit", "local_path", "bytes", "sha256", "license_notes", "commit_raw",
    "status", "notes",
]


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def fetch(url: str, dest: Path, timeout: int = 60) -> tuple[int, str]:
    """Download url to dest. Returns (bytes, sha256). Raises on HTTP error."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": SEC_UA if "sec.gov" in url else UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read()
    dest.write_bytes(data)
    return len(data), hashlib.sha256(data).hexdigest()


def rel(p: Path) -> str:
    return str(p.relative_to(ROOT))


def write_manifest(name: str, rows: list[dict]) -> Path:
    MANIFEST_DIR.mkdir(parents=True, exist_ok=True)
    path = MANIFEST_DIR / name
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=MANIFEST_FIELDS)
        w.writeheader()
        for row in rows:
            w.writerow({k: row.get(k, "") for k in MANIFEST_FIELDS})
    return path
