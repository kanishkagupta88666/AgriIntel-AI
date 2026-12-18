"""Tests for public data acquisition. Run: .venv/bin/python -m unittest -v tests.test_public_data
Output checks are skipped if the fetch scripts have not been run locally."""
import csv
import io
import tempfile
import unittest
import zipfile
from pathlib import Path

from pipelines.public_data import fetch_market_data as m

ROOT = Path(__file__).resolve().parents[1]
OBS = ROOT / "data/silver/public/market_observation.csv"
DOCS = ROOT / "data/manifests/public_documents.csv"
SRCS = ROOT / "data/manifests/public_data_sources.csv"

# Minimal NASS table 596 layout (label column at index 2, values start at index 3).
NASS_FIXTURE = '''596,"h","","","","","","","","","",""
596,"h","","All wheat","All wheat","All wheat","Corn","Corn","Corn","Soybeans","Soybeans","Soybeans"
596,"h","","2024","2025","2026","2024","2025","2026","2024","2025","2026"
596,"d","January",6.77,5.52,5.07,4.74,4.29,4.12,12.80,10.00,10.30
596,"d","October",5.47,4.73,,3.99,3.93,,9.91,9.69,
'''


class NassParser(unittest.TestCase):
    def test_columns_align_and_blanks_skipped(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "a.zip"
            with zipfile.ZipFile(p, "w") as z:
                z.writestr("agpr_p09a_t596.csv", NASS_FIXTURE)
            got = {(r["series_id"], r["period_start"]): r["value"] for r in m.parse_nass_agpr(p, "u")}
        self.assertEqual(got[("corn_price_received", "2024-01-01")], "4.74")
        self.assertEqual(got[("soybean_price_received", "2026-01-01")], "10.30")
        self.assertNotIn(("corn_price_received", "2026-10-01"), got)  # blank = not yet estimated
        self.assertEqual(len(got), 10)


@unittest.skipUnless(OBS.exists(), "run fetch_market_data first")
class MarketObservations(unittest.TestCase):
    def setUp(self):
        self.rows = list(csv.DictReader(OBS.open()))

    def test_ids_unique_values_numeric_public(self):
        self.assertEqual(len({r["observation_id"] for r in self.rows}), len(self.rows))
        key = {(r["source_id"], r["series_id"], r["geography_id"], r["period_start"]) for r in self.rows}
        self.assertEqual(len(key), len(self.rows))
        for r in self.rows:
            float(r["value"])
            self.assertEqual(r["source_kind"], "public")
            self.assertLessEqual(r["period_start"], r["period_end"])

    def test_fedfunds_full_monthly_coverage(self):
        months = {r["period_start"] for r in self.rows if r["series_id"] == "FEDFUNDS"}
        self.assertEqual(len(months), 58)  # 2022-01 .. 2026-10

    def test_manifest_counts_match(self):
        counts = {}
        for r in self.rows:
            counts[r["source_id"]] = counts.get(r["source_id"], 0) + 1
        for s in csv.DictReader(SRCS.open()):
            if s["status"] == "ok":
                self.assertEqual(int(s["record_count"]), counts[s["source_id"]])


@unittest.skipUnless(DOCS.exists(), "run fetch_documents first")
class Documents(unittest.TestCase):
    def test_corpus_size_and_metadata(self):
        rows = list(csv.DictReader(DOCS.open()))
        ok = [r for r in rows if r["status"] == "ok"]
        self.assertEqual(len(ok), 27, len(ok))  # 21 original + 3 Deere + 3 CNH (2026-12-15)
        for r in ok:
            for f in ("url", "title", "publisher", "retrieved_utc", "sha256", "license_notes"):
                self.assertTrue(r[f], (r["source_id"], f))
        self.assertEqual(len({r["sha256"] for r in ok}), len(ok))

    @unittest.skipUnless((ROOT / "data/knowledge_base").exists(), "documents not downloaded in this checkout")
    def test_extracted_text_exists(self):
        ok = [r for r in csv.DictReader(DOCS.open()) if r["status"] == "ok"]
        self.assertEqual([r["source_id"] for r in ok if not (ROOT / r["notes"].removeprefix("text=")).exists()], [])


if __name__ == "__main__":
    unittest.main()
