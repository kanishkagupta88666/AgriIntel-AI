import json
import unittest
from pathlib import Path

from evaluation.retrieval_eval import is_hit
from rag.corpus import load_documents
from contracts.models import RetrievedPassage

QUESTIONS = Path("src/evaluation/retrieval_questions.json")


def _p(doc, text):
    return RetrievedPassage(doc_id=doc, chunk_id=doc + "#0000", title="t", publisher="p", url="u", text=text, score=1.0)


class RetrievalEvalTests(unittest.TestCase):
    def test_hit_needs_both_the_right_document_and_the_answer_text(self):
        q = {"doc_ids": ["a"], "answer_regex": "net sales of \\$2\\.3 billion"}
        self.assertTrue(is_hit(_p("a", "Net sales of $2.3 billion in Q3"), q))
        self.assertFalse(is_hit(_p("b", "Net sales of $2.3 billion in Q3"), q))
        self.assertFalse(is_hit(_p("a", "something else"), q))

    def test_question_set_size_and_unanswerable_share(self):
        qs = json.loads(QUESTIONS.read_text())["questions"]
        self.assertGreaterEqual(len(qs), 25)
        self.assertGreaterEqual(sum(not q["doc_ids"] for q in qs), 5)
        self.assertEqual(len({q["id"] for q in qs}), len(qs))

    def test_every_answerable_question_is_answerable_from_the_cached_text(self):
        """Guards the gold set: each regex must match some chunk text of its document(s)."""
        import re
        from rag.chunking import chunk_document
        docs = {d.doc_id: d for d in load_documents()}
        for q in json.loads(QUESTIONS.read_text())["questions"]:
            if q["doc_ids"]:
                texts = [c.text for i in q["doc_ids"] for c in chunk_document(docs[i])]
                self.assertTrue(any(re.search(q["answer_regex"], t, re.I | re.S) for t in texts), q["id"])
