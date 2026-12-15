"""Runs against the real 21-document corpus and the real BGE model (needs the cached text and model)."""
import unittest
from datetime import date

from rag.corpus import load_documents


class RealCorpusTests(unittest.TestCase):
    def test_corpus_has_27_documents_8_undated_and_a_retrieval_date_for_all(self):
        docs = load_documents()
        self.assertEqual(len(docs), 27)  # 21 original + 3 Deere + 3 CNH
        self.assertEqual(sum(d.published_on is None for d in docs), 8)
        self.assertTrue(all(d.retrieved_on for d in docs))

    def test_deere_and_cnh_documents_are_present_with_filing_dates(self):
        by_id = {d.doc_id: d for d in load_documents()}
        self.assertEqual(by_id["cnh_10q_2026q3"].published_on, date(2026, 11, 9))   # after the 2026-10-31 snapshot
        self.assertEqual(by_id["deere_10q_fy2026q3"].published_on, date(2026, 8, 27))

    def test_three_documents_are_after_the_2026_10_31_snapshot(self):
        late = {d.doc_id for d in load_documents() if d.published_on and d.published_on > date(2026, 10, 31)}
        self.assertEqual(late, {"usda_wasde_2026_11", "purdue_barometer_2026_10", "cnh_10q_2026q3"})


class RealIndexTests(unittest.TestCase):
    """Real documents, real BGE embeddings. The first run builds the index (about 40 s); later runs reuse it."""

    @classmethod
    def setUpClass(cls):
        from rag.index import BgeEmbedder, build_index
        from rag.search import KnowledgeIndex
        emb = BgeEmbedder()
        cls.idx = KnowledgeIndex.load(build_index(load_documents(), emb), emb)

    def test_late_documents_never_returned_at_the_snapshot_date(self):
        late = {"usda_wasde_2026_11", "purdue_barometer_2026_10", "cnh_10q_2026q3"}
        queries = ["WASDE corn ending stocks", "farmer sentiment barometer", "farm income forecast",
                   "input costs fertilizer", "AGCO third quarter 2026 results"]
        for mode in ("bm25", "vector", "hybrid"):
            for q in queries:
                ids = {h.doc_id for h in self.idx.search(q, date(2026, 10, 31), k=10, mode=mode)}
                self.assertFalse(ids & late, (mode, q, ids & late))

    def test_late_document_is_reachable_once_the_cutoff_moves(self):
        ids = {h.doc_id for h in self.idx.search("WASDE November 2026 corn ending stocks", date(2026, 11, 30), k=5)}
        self.assertIn("usda_wasde_2026_11", ids)

    def test_strict_replay_excludes_all_8_undated_pages_at_the_snapshot_date(self):
        # They were retrieved on 2026-11-30, so their content can't be attributed to 2026-10-31.
        for mode in ("bm25", "vector", "hybrid"):
            hits = self.idx.search("Fendt 200 Vario compact tractor cabin", date(2026, 10, 31), k=10, mode=mode)
            self.assertTrue(all(h.published_on is not None for h in hits), mode)

    def test_undated_product_pages_are_returned_with_null_date_once_retrieved(self):
        hits = self.idx.search("Fendt 200 Vario compact tractor cabin", date(2026, 11, 30), k=5)
        undated = [h for h in hits if h.published_on is None]
        self.assertTrue(undated)
        self.assertTrue(all(h.doc_id.startswith(("fendt", "mf_", "precision")) for h in undated))

    def test_no_document_dominates_the_result_list(self):
        hits = self.idx.search("AGCO revenue and dealer inventory", date(2026, 10, 31), k=5)
        from collections import Counter
        self.assertLessEqual(max(Counter(h.doc_id for h in hits).values()), 2)

    def test_a_named_company_limits_retrieval_to_its_documents(self):
        hits = self.idx.search("What were CNH's agriculture net sales in the third quarter of 2026?",
                               date(2026, 11, 30), k=10)
        self.assertTrue(hits and all(h.doc_id.startswith("cnh_") for h in hits))
        deere = self.idx.search("How many employees did Deere have?", date(2026, 10, 31), k=10)
        self.assertTrue(deere and all(h.doc_id.startswith("deere_") for h in deere))

    def test_a_question_naming_no_company_is_not_restricted(self):
        ids = {h.doc_id for h in self.idx.search("net sales decreased compared with the prior year quarter",
                                                 date(2026, 11, 30), k=10)}
        self.assertGreater(len({i.split("_")[0] for i in ids}), 1)

    def test_entity_filter_can_be_switched_off(self):
        q = "What were CNH's agriculture net sales in the third quarter of 2026?"
        off = {h.doc_id for h in self.idx.search(q, date(2026, 11, 30), k=10, entity_filter=False)}
        self.assertTrue(any(not d.startswith("cnh_") for d in off))
