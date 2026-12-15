import tempfile
import unittest
from datetime import date
from pathlib import Path

from contracts.models import RetrievedPassage
from rag.index import build_index
from rag.search import KnowledgeIndex
from tests.rag.fixtures import FixtureEmbedder, fixture_docs


class SearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.emb = FixtureEmbedder()
        cls.dir = build_index(fixture_docs(), cls.emb, Path(cls.tmp.name))
        cls.idx = KnowledgeIndex.load(cls.dir, cls.emb)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def ids(self, mode, as_of, q="corn price harvest forecast", **kw):
        return {p.doc_id for p in self.idx.search(q, as_of, mode=mode, **kw)}

    def test_documents_after_knowledge_as_of_are_never_returned_in_any_mode(self):
        for mode in ("bm25", "vector", "hybrid"):
            ids = self.ids(mode, date(2026, 10, 31), k=10)
            self.assertNotIn("fixture_future", ids, mode)
            self.assertIn("fixture_old", ids, mode)

    def test_document_dated_on_the_cutoff_day_is_included(self):
        self.assertIn("fixture_future", self.ids("hybrid", date(2026, 11, 10), k=10))

    def test_strict_policy_excludes_undated_documents_before_their_retrieval_date(self):
        # fixture_undated was retrieved 2026-09-15: replaying 2026-09-01 must not see it.
        for mode in ("bm25", "vector", "hybrid"):
            ids = {p.doc_id for p in self.idx.search("tractor cabin horsepower", date(2026, 9, 1), mode=mode, k=10)}
            self.assertNotIn("fixture_undated", ids, mode)
            ids = {p.doc_id for p in self.idx.search("tractor cabin horsepower", date(2026, 9, 15), mode=mode, k=10)}
            self.assertIn("fixture_undated", ids, mode)

    def test_strict_policy_excludes_undated_documents_with_unknown_retrieval_date(self):
        ids = {p.doc_id for p in self.idx.search("tractor cabin horsepower unknown", date(2030, 1, 1), k=10)}
        self.assertNotIn("fixture_undated_unknown_retrieval", ids)

    def test_allow_policy_keeps_the_original_behaviour_and_is_explicit(self):
        ids = {p.doc_id for p in self.idx.search("tractor cabin horsepower", date(2026, 9, 1), k=10, undated="allow")}
        self.assertIn("fixture_undated", ids)
        with self.assertRaises(ValueError):
            self.idx.search("x", date(2026, 9, 1), undated="sometimes")

    def test_undated_documents_are_returned_and_flagged_by_a_null_date(self):
        hits = self.idx.search("tractor cabin horsepower", date(2026, 10, 31), k=5)
        undated = [h for h in hits if h.doc_id == "fixture_undated"]
        self.assertTrue(undated)
        self.assertTrue(all(h.published_on is None for h in undated))

    def test_filter_runs_before_ranking_so_k_is_filled_from_eligible_documents(self):
        # The future document is the best match; if filtering ran after ranking, k=1 would return nothing.
        hits = self.idx.search("wasde november corn", date(2026, 10, 31), k=1)
        self.assertEqual(len(hits), 1)
        self.assertNotEqual(hits[0].doc_id, "fixture_future")

    def test_category_filter(self):
        hits = self.idx.search("corn", date(2026, 12, 1), categories=["fendt_product"], k=5)
        self.assertEqual({h.doc_id for h in hits}, {"fixture_undated"})

    def test_returns_contract_type_with_citation_fields(self):
        h = self.idx.search("corn", date(2026, 10, 31), k=1)[0]
        self.assertIsInstance(h, RetrievedPassage)
        self.assertTrue(h.chunk_id.startswith(h.doc_id + "#"))
        self.assertTrue(h.url and h.title and h.publisher and h.text)

    def test_at_most_three_chunks_per_document(self):
        from rag.corpus import Document
        long = Document("fixture_long", "T", "P", "u", "c", date(2026, 1, 1), "corn price " * 2000)
        with tempfile.TemporaryDirectory() as t:
            idx = KnowledgeIndex.load(build_index([long] + fixture_docs(), self.emb, Path(t)), self.emb)
            hits = idx.search("corn price", date(2026, 10, 31), k=10)
        self.assertLessEqual(sum(h.doc_id == "fixture_long" for h in hits), 3)

    def test_unknown_mode_and_bad_k_raise(self):
        with self.assertRaises(ValueError):
            self.idx.search("x", date(2026, 1, 1), mode="magic")
        with self.assertRaises(ValueError):
            self.idx.search("x", date(2026, 1, 1), k=0)

    def test_index_id_is_content_addressed(self):
        with tempfile.TemporaryDirectory() as t:
            self.assertEqual(build_index(fixture_docs(), self.emb, Path(t)).name, self.dir.name)
