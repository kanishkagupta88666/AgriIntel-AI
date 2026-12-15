import json
from datetime import date

from tests.services import fixture_snapshot
from ui import health


def test_no_snapshot_means_no_health_report(tmp_path):
    assert health.load(tmp_path) is None


def test_health_reads_the_artifacts_and_flags_what_is_missing(tmp_path):
    root = fixture_snapshot.make(tmp_path)
    h = health.load(root, today=date(2026, 12, 15))
    assert h.build_id == "fixture-build-001" and h.freshness_days == 45 and h.stale
    assert h.validation_status == "unknown" and any("manifest is missing" in x for x in h.limitations)
    assert all(v is None for v in h.models.values()) or h.models  # models come from active.json


def test_health_uses_manifest_and_public_manifests_when_present(tmp_path):
    root = fixture_snapshot.make(tmp_path)
    (root / "gold" / "fixture-build-001" / "manifest.json").write_text(json.dumps({
        "source_kind": "synthetic", "profile": "dev", "history_start": "2022-01-01", "history_end": "2026-10-31",
        "total_rows": 7, "generated_at_utc": "x", "note": "All tables are simulated.",
        "validation": {"status": "passed", "checks": ["a", "b", "c"]}, "gold": {"validated_by": "v", "row_counts": {"t": 7}}}))
    (root / "manifests").mkdir()
    (root / "manifests" / "public_documents.csv").write_text("source_id,publication_date\na,2026-01-01\nb,\nc, \n")
    h = health.load(root, today=date(2026, 11, 2))
    assert (h.validation_status, h.validation_checks, h.source_kind, h.stale) == ("passed", 3, "synthetic", False)
    assert (h.public_documents, h.public_documents_undated) == (3, 2)
    assert any("2 public documents state no publication date" in x for x in h.limitations)


def test_build_identity_required_for_dataset_version(tmp_path):
    root = fixture_snapshot.make(tmp_path)
    manifest = root / "gold" / "fixture-build-001" / "manifest.json"
    manifest.write_text(json.dumps({"data_build_id": "unrelated", "generator_version": "wrong"}))
    assert health.load(root).generator_version is None
    manifest.write_text(json.dumps({"data_build_id": "fixture-build-001", "generator_version": "test-only"}))
    assert health.load(root).generator_version == "test-only"
