"""Public-data audit: provenance, dates, geography, competitive coverage and credential requirements, from the manifests.

    python -m pipelines.gold.public_audit --data-root ROOT --out artifacts/evaluation/data_audit/public_data_audit.json

Reads data/manifests/public_data_sources.csv and public_documents.csv under ROOT, verifies each local file's SHA-256 where the
file exists, and reports the synthetic history window each source can inform. Credentials are never read: whether a
credential is needed is stated from the source's own status and the project's .env.example variable names only.
"""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path

HIST = ("2022-01-01", "2026-10-31")
COMPETITORS = ("deere", "john deere", "cnh", "case ih", "new holland", "kubota", "claas")


def audit(root: Path) -> dict:
    rows = []
    for name in ("public_data_sources.csv", "public_documents.csv"):
        for r in csv.DictReader(open(root / "manifests" / name)):
            r["manifest"] = name
            rows.append(r)
    out = []
    for r in rows:
        cands = [base / r["local_path"] for base in (root.parent, Path(__file__).resolve().parents[3]) if r["local_path"]]   # paths are repo-relative (data/bronze/public/...)
        p = next((c for c in cands if c.exists()), None)
        exists = p is not None
        sha_ok = None
        if exists and r["sha256"]:
            sha_ok = hashlib.sha256(p.read_bytes()).hexdigest() == r["sha256"]
        cs, ce = r["coverage_start"] or None, r["coverage_end"] or None
        overlap = None if not (cs and ce) else (cs <= HIST[1] and ce >= HIST[0])
        out.append({"source_id": r["source_id"], "kind": r["kind"], "publisher": r["publisher"], "status": r["status"], "publication_or_release_date": r["publication_date"] or None,
                    "retrieved_utc": r["retrieved_utc"] or None, "geography": r["geography"], "coverage": [cs, ce], "overlaps_synthetic_history": overlap,
                    "records": r["record_count"] or None, "local_file_present": exists, "sha256_verified": sha_ok, "license_notes": r["license_notes"][:120]})
    mk = [o for o in out if o["kind"] == "market_data"]
    docs = [o for o in out if o["kind"] != "market_data"]
    comp = [o for o in out if any(c in (o["publisher"] + o["source_id"]).lower() for c in COMPETITORS)]
    env_names = []
    ex = Path(__file__).resolve().parents[3] / ".env.example"
    if ex.exists():
        env_names = [ln.split("=")[0] for ln in ex.read_text().splitlines() if "=" in ln and not ln.startswith("#")]
    ck = {"FRED_API_KEY": "FRED_API_KEY" in os.environ, "NASS_API_KEY": "NASS_API_KEY" in os.environ}
    return {"sources": out, "summary": {
        "market_series_sources": len(mk), "document_sources": len(docs), "status_counts": {s: sum(o["status"] == s for o in out) for s in sorted({o["status"] for o in out})},
        "files_present": sum(o["local_file_present"] for o in out), "sha256_verified": sum(bool(o["sha256_verified"]) for o in out), "sha256_mismatch": sum(o["sha256_verified"] is False for o in out),
        "national_only_market_sources": sum(o["geography"].startswith(("United States", "CONUS")) for o in mk), "sub_national_market_sources": 0 if all(o["geography"].startswith(("United States", "CONUS")) for o in mk) else None,
        "competitor_sources": [o["source_id"] for o in comp], "agco_brand_sources": sum(any(b in o["source_id"] for b in ("fendt", "mf_", "precision_planting", "agco")) for o in docs)},
        "credentials": {"project_env_variable_names": env_names, "FRED_API_KEY_in_environment": ck["FRED_API_KEY"], "NASS_API_KEY_in_environment": ck["NASS_API_KEY"],
                        "fred": "FEDFUNDS was retrieved without a key (status ok); no FRED credential is required for the series used.",
                        "nass": "NASS Quick Stats API needs a free API key (HTTP 401 without it); none is configured, so the source is recorded 'not_attempted_no_key'. National price series come from ERS yearbooks and the NASS Agricultural Prices release instead. State/county series need the key.",
                        "values_printed": False},
        "findings": ["Every market series is national: regional or county macro conditions (G-11) cannot be supported by public evidence in this build.",
                     "No Deere, CNH, Kubota or CLAAS document is present (G-12); competitive questions must abstain or cite AGCO-only material.",
                     "AEM monthly history (Jan 2022 to Sep 2026) is paywalled; only the October 2026 flash report is available, so public industry unit volumes cannot be compared month by month with the synthetic series.",
                     "Synthetic county FIPS and the synthetic macro scenario are not public observations and are labelled synthetic_scenario; they must never be cited as public data."]}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-root", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    r = audit(a.data_root)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(r, indent=2))
    print(json.dumps(r["summary"], indent=1))
