import unittest
from datetime import date

from rag.chunking import chunk_document
from rag.corpus import Document


def _doc(text):
    return Document("fixture_d", "T", "P", "u", "c", date(2026, 1, 1), text)


class ChunkingTests(unittest.TestCase):
    def test_windows_overlap_and_cover_all_words(self):
        words = [f"w{i}" for i in range(600)]
        chunks = chunk_document(_doc(" ".join(words)), size=100, overlap=20)
        self.assertEqual(chunks[0].text.split()[:2], ["w0", "w1"])
        self.assertEqual(chunks[1].text.split()[0], "w80")          # starts 20 words before the end of chunk 0
        self.assertEqual(chunks[-1].text.split()[-1], "w599")
        self.assertTrue(all(len(c.text.split()) <= 100 for c in chunks))

    def test_chunk_ids_are_stable_and_sequential(self):
        a = chunk_document(_doc("x " * 500), size=100, overlap=10)
        b = chunk_document(_doc("x " * 500), size=100, overlap=10)
        self.assertEqual([c.chunk_id for c in a], [c.chunk_id for c in b])
        self.assertEqual(a[0].chunk_id, "fixture_d#0000")
        self.assertEqual(a[1].chunk_id, "fixture_d#0001")

    def test_page_markers_set_page_and_are_not_in_text(self):
        text = "[page 1]\n" + "alpha " * 120 + "\n[page 2]\n" + "beta " * 120
        chunks = chunk_document(_doc(text), size=100, overlap=10)
        self.assertEqual(chunks[0].page, 1)
        self.assertTrue(any(c.page == 2 for c in chunks))
        self.assertFalse(any("[page" in c.text for c in chunks))

    def test_repeated_short_lines_are_dropped_as_boilerplate(self):
        text = "\n".join(["Skip to main content"] * 4 + [f"real sentence number {i} with enough words to pass the length cut" for i in range(4)])
        joined = " ".join(c.text for c in chunk_document(_doc(text)))
        self.assertNotIn("Skip to main content", joined)
        self.assertIn("real sentence", joined)

    def test_overlap_not_smaller_than_size_is_rejected(self):
        with self.assertRaises(ValueError):
            chunk_document(_doc("a b c"), size=10, overlap=10)


class SectionChunkTests(unittest.TestCase):
    def doc(self, text):
        from datetime import date
        from rag.corpus import Document
        return Document("fixture_d", "t", "p", "u", "filing", date(2026, 1, 1), text)

    def test_a_chunk_never_crosses_a_heading_and_later_windows_keep_the_title(self):
        from rag.chunking import section_chunks
        body = " ".join(f"alpha{i}" for i in range(100))
        other = " ".join(f"beta{i}" for i in range(400))
        chunks = section_chunks(self.doc(f"Market Update\n{body}\nRegional Results\n{other}"))
        self.assertFalse(any("alpha" in c.text and "beta" in c.text for c in chunks))
        self.assertTrue(chunks[-1].text.startswith("Regional Results: "))
        self.assertEqual([c.seq for c in chunks], list(range(len(chunks))))

    def test_table_rows_and_sentences_are_not_headings(self):
        from rag.chunking import is_heading
        self.assertTrue(is_heading("Item 1A. Risk Factors"))
        self.assertTrue(is_heading("SAFE HARBOR STATEMENT"))
        self.assertFalse(is_heading("Retained earnings5,790.3 6,047.2"))
        self.assertFalse(is_heading("We provide our dealers with volume incentives."))
