"""P0.4 ingestion regressions: no chunk may exceed the embedding model's input, and an altered index is refused."""
import json
import shutil
import tempfile
import unittest
from datetime import date
from pathlib import Path

import pandas as pd

from rag.chunking import section_chunks, split_to_tokens
from rag.corpus import Document
from rag.index import build_index
from rag.search import KnowledgeIndex
from tests.rag.fixtures import FixtureEmbedder

LONG = "[page 1]\n" + " ".join(f"word{i}" for i in range(700)) + "\n[page 2]\n" + "us-gaap:Thing0001" * 200
DOC = Document("dev_doc", "Dev", "p", "u", "filing", date(2026, 3, 1), LONG, date(2026, 3, 2), "abc123")


def tokenizer():
    from transformers import AutoTokenizer
    return AutoTokenizer.from_pretrained("BAAI/bge-small-en-v1.5")


class TokenBoundTests(unittest.TestCase):
    def test_every_chunk_fits_the_cap_including_special_tokens_and_unbroken_blobs(self):
        tok = tokenizer()
        self.assertTrue(any(len(tok(c.text)["input_ids"]) > 512 for c in section_chunks(DOC)))  # the defect
        for cap in (128, 480):
            out = split_to_tokens(section_chunks(DOC), tok, cap=cap, overlap=16)
            self.assertLessEqual(max(len(tok(c.text)["input_ids"]) for c in out), cap)
            self.assertEqual([c.chunk_id for c in out], [f"dev_doc#{i:04d}" for i in range(len(out))])

    def test_splitting_keeps_the_text_and_the_page_span(self):
        out = split_to_tokens(section_chunks(DOC), tokenizer(), cap=128, overlap=0)
        joined = " ".join(c.text for c in out)
        for word in ("word0", "word350", "word699"):
            self.assertIn(word, joined.split())
        self.assertEqual((out[0].page, out[-1].page_end), (1, 2))


class IndexIdentityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.path = build_index([DOC], FixtureEmbedder(), root=self.tmp)

    def load(self, path=None):
        return KnowledgeIndex.load(path or self.path, FixtureEmbedder())

    def test_an_untouched_index_loads_and_passages_carry_their_lineage(self):
        hit = self.load().search("word5 word6", date(2026, 10, 31), k=1)[0]
        self.assertEqual((hit.index_id, hit.source_version), (self.path.name, "abc123"))

    def test_a_changed_identity_text_date_or_directory_is_refused(self):
        def meta(d):
            m = json.loads((d / "meta.json").read_text())
            (d / "meta.json").write_text(json.dumps({**m, "index_id": "idx_000000000000"}))

        def column(name, value):
            def change(d):
                f = pd.read_parquet(d / "chunks.parquet")
                f.loc[0, name] = value
                f.to_parquet(d / "chunks.parquet", index=False)
            return change
        for label, change in (("meta id", meta), ("text", column("text", "altered")),
                              ("date", column("published_on", "2020-01-01"))):
            with self.subTest(label):
                copy = self.tmp / "work" / label / self.path.name
                shutil.copytree(self.path, copy)
                change(copy)
                with self.assertRaises(ValueError):
                    self.load(copy)
        renamed = self.tmp / "idx_111111111111"
        shutil.copytree(self.path, renamed)
        with self.assertRaises(ValueError):
            self.load(renamed)


if __name__ == "__main__":
    unittest.main()
