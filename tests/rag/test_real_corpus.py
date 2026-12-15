"""Runs against the real 21-document corpus and the real BGE model (needs the cached text and model)."""
import unittest
from datetime import date

from rag.corpus import load_documents


class RealCorpusTests(unittest.TestCase):
    def test_corpus_has_21_documents_and_8_undated(self):
        docs = load_documents()
        self.assertEqual(len(docs), 21)
        self.assertEqual(sum(d.published_on is None for d in docs), 8)

    def test_two_documents_are_after_the_2026_10_31_snapshot(self):
        late = {d.doc_id for d in load_documents() if d.published_on and d.published_on > date(2026, 10, 31)}
        self.assertEqual(late, {"usda_wasde_2026_11", "purdue_barometer_2026_10"})


class RealIndexTests(unittest.TestCase):
    """Real documents, real BGE embeddings. The first run builds the index (about 40 s); later runs reuse it."""

    @classmethod
    def setUpClass(cls):
        from rag.index import BgeEmbedder, build_index
        from rag.search import KnowledgeIndex
        emb = BgeEmbedder()
        cls.idx = KnowledgeIndex.load(build_index(load_documents(), emb), emb)

    def test_late_documents_never_returned_at_the_snapshot_date(self):
        late = {"usda_wasde_2026_11", "purdue_barometer_2026_10"}
        queries = ["WASDE corn ending stocks", "farmer sentiment barometer", "farm income forecast",
                   "input costs fertilizer", "AGCO third quarter 2026 results"]
        for mode in ("bm25", "vector", "hybrid"):
            for q in queries:
                ids = {h.doc_id for h in self.idx.search(q, date(2026, 10, 31), k=10, mode=mode)}
                self.assertFalse(ids & late, (mode, q, ids & late))

    def test_late_document_is_reachable_once_the_cutoff_moves(self):
        ids = {h.doc_id for h in self.idx.search("WASDE November 2026 corn ending stocks", date(2026, 11, 30), k=5)}
        self.assertIn("usda_wasde_2026_11", ids)

    def test_undated_product_pages_are_returned_with_null_date(self):
        hits = self.idx.search("Fendt 200 Vario compact tractor cabin", date(2026, 10, 31), k=5)
        undated = [h for h in hits if h.published_on is None]
        self.assertTrue(undated)
        self.assertTrue(all(h.doc_id.startswith(("fendt", "mf_", "precision")) for h in undated))

    def test_no_document_dominates_the_result_list(self):
        hits = self.idx.search("AGCO revenue and dealer inventory", date(2026, 10, 31), k=5)
        from collections import Counter
        self.assertLessEqual(max(Counter(h.doc_id for h in hits).values()), 2)
