"""Invented test data. Names start with fixture_; application code never imports this module."""
import hashlib
from datetime import date

import numpy as np

from rag.corpus import Document

DIM = 64


class FixtureEmbedder:
    """Hashed bag-of-words vectors: deterministic, offline, and similar for shared words."""
    model_id = "fixture-bow-64"

    def _vec(self, text: str) -> np.ndarray:
        v = np.zeros(DIM, dtype=np.float32)
        for w in text.lower().split():
            v[int(hashlib.md5(w.encode()).hexdigest(), 16) % DIM] += 1.0
        n = np.linalg.norm(v)
        return v / n if n else v

    def encode_documents(self, texts):
        return np.stack([self._vec(t) for t in texts])

    def encode_query(self, query):
        return self._vec(query)


def fixture_docs() -> list[Document]:
    mk = lambda i, cat, d, text, r=date(2026, 9, 15): Document(
        i, f"Title {i}", "Fixture Publisher", f"https://example.invalid/{i}", cat, d, text, r)
    return [
        mk("fixture_old", "ag_market_report", date(2026, 9, 3), "corn price harvest forecast income receipts"),
        mk("fixture_future", "ag_market_report", date(2026, 11, 10), "corn price harvest forecast wasde november"),
        mk("fixture_undated", "fendt_product", None, "tractor cabin horsepower corn harvest transmission"),
        mk("fixture_undated_unknown_retrieval", "fendt_product", None, "tractor cabin horsepower unknown", None),
        mk("fixture_other", "agco_annual_report", date(2025, 2, 24), "annual report segments dealers inventory"),
    ]
