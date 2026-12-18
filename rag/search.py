"""Hybrid retrieval (C6): BM25 + dense vectors fused by reciprocal rank, filtered BEFORE ranking.

`knowledge_as_of` removes every document published after that date. Undated documents stay
retrievable and come back with published_on=None, which callers must treat as "date not stated":
they can't support a time-based claim.
"""
import re
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from rank_bm25 import BM25Okapi

from contracts.models import RetrievedPassage
from rag.index import Embedder, verify_index

RRF_K = 60
CANDIDATES = 50
MAX_PER_DOC = 3  # was 2; 3 helped single-document questions in evaluation/retrieval_strategies
MODES = ("bm25", "vector", "hybrid")
STRICT, ALLOW = "strict", "allow"
UNDATED_POLICIES = (STRICT, ALLOW)
_TOKEN = re.compile(r"[a-z0-9]+")


ALIASES = {  # company names a question may use -> text found in the publisher or title of that company's documents
    "AGCO": ("agco", "fendt", "massey ferguson", "precision planting", "ptx"),
    "DEERE": ("deere", "john deere"),
    "CNH": ("cnh", "case ih", "new holland"),
}


def tokenize(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())


class KnowledgeIndex:
    def __init__(self, frame: pd.DataFrame, vectors: np.ndarray, embedder: Embedder, index_id: str):
        self.frame, self.vectors, self.embedder, self.index_id = frame, vectors, embedder, index_id
        self._published = [None if pd.isna(v) else date.fromisoformat(v) for v in frame["published_on"]]
        self._retrieved = [None if pd.isna(v) else date.fromisoformat(v) for v in frame["retrieved_on"]]
        self._tokens = [tokenize(t) for t in frame["text"]]
        self._bm25_cache: dict[tuple, tuple[np.ndarray, BM25Okapi]] = {}

    @classmethod
    def load(cls, directory: Path, embedder: Embedder) -> "KnowledgeIndex":
        import json
        meta = json.loads((directory / "meta.json").read_text())
        if meta["embedding_model"] != embedder.model_id:
            raise ValueError(f"index built with {meta['embedding_model']}, not {embedder.model_id}")
        frame, vectors = pd.read_parquet(directory / "chunks.parquet"), np.load(directory / "embeddings.npy")
        verify_index(directory, frame, vectors, meta)
        return cls(frame, vectors, embedder, meta["index_id"])

    def entity_docs(self, query: str) -> set[str] | None:
        """doc_ids of the companies the question names, or None when it names none (no restriction)."""
        q = query.lower()
        names = [k for k, al in ALIASES.items() if any(re.search(rf"\b{re.escape(a)}\b", q) for a in al)]
        if not names:
            return None
        pub = self.frame.drop_duplicates("doc_id")
        docs = {r.doc_id for r in pub.itertuples() if any(n.lower() in (r.publisher + " " + r.title).lower()
                                                           for n in names)}
        return docs or None

    def _eligible(self, knowledge_as_of: date, categories, undated: str = STRICT) -> np.ndarray:
        """Chunks that could have been known on knowledge_as_of.

        A dated document is known from its publication date. An undated one has no publication date, so under
        the strict policy its content is only known from the day this copy was retrieved: replaying an earlier
        date can't use it, because the page may have changed since. "allow" keeps undated documents always
        eligible (the original C6 behaviour): right for live use, a leak risk for historical replay."""
        if undated not in UNDATED_POLICIES:
            raise ValueError(f"undated must be one of {UNDATED_POLICIES}")

        def known(pub, ret):
            if pub is not None:
                return pub <= knowledge_as_of
            return undated == ALLOW or (ret is not None and ret <= knowledge_as_of)
        ok = np.array([known(p, r) for p, r in zip(self._published, self._retrieved)])
        if categories:
            ok &= self.frame["category"].isin(list(categories)).to_numpy()
        return np.flatnonzero(ok)

    def _bm25(self, rows: np.ndarray) -> BM25Okapi:
        # Built over eligible chunks only, so excluded documents don't influence IDF statistics.
        key = tuple(rows.tolist())
        if key not in self._bm25_cache:
            self._bm25_cache[key] = BM25Okapi([self._tokens[i] for i in rows], k1=1.5, b=0.75)
        return self._bm25_cache[key]

    def ranked(self, query: str, knowledge_as_of: date, mode: str = "hybrid", categories=None,
               undated: str = STRICT, entity_filter: bool = True):
        """Eligible chunk row numbers, best first, with per-ranker diagnostics."""
        if mode not in MODES:
            raise ValueError(f"mode must be one of {MODES}")
        rows = self._eligible(knowledge_as_of, categories, undated)
        allowed = self.entity_docs(query) if entity_filter else None
        if allowed is not None:  # a named company limits retrieval to its documents, if any are eligible
            narrowed = rows[np.isin(self.frame["doc_id"].to_numpy()[rows], list(allowed))]
            rows = narrowed if len(narrowed) else rows
        if len(rows) == 0:
            return []
        ranks: dict[str, dict[int, int]] = {}
        cosine = {}
        bm25_score = {}
        if mode in ("bm25", "hybrid"):
            scores = self._bm25(rows).get_scores(tokenize(query))
            bm25_score = dict(zip(rows.tolist(), scores.tolist()))
            order = [i for i in np.argsort(-scores, kind="stable")[:CANDIDATES] if scores[i] > 0]
            ranks["bm25"] = {int(rows[i]): r for r, i in enumerate(order, 1)}
        if mode in ("vector", "hybrid"):
            sims = self.vectors[rows] @ self.embedder.encode_query(query)
            cosine = dict(zip(rows.tolist(), sims.tolist()))
            order = np.argsort(-sims, kind="stable")[:CANDIDATES]
            ranks["vector"] = {int(rows[i]): r for r, i in enumerate(order, 1)}
        fused: dict[int, float] = {}
        for table in ranks.values():
            for row, r in table.items():
                fused[row] = fused.get(row, 0.0) + 1.0 / (RRF_K + r)
        ordered = sorted(fused, key=lambda r: (-fused[r], r))
        return [{"row": r, "score": fused[r], "cosine": cosine.get(r), "bm25": bm25_score.get(r)}
                for r in ordered]

    def published_on(self, doc_id: str) -> date | None:
        row = int(np.flatnonzero(self.frame["doc_id"].to_numpy() == doc_id)[0])
        return self._published[row]

    def retrieved_on(self, doc_id: str) -> date | None:
        row = int(np.flatnonzero(self.frame["doc_id"].to_numpy() == doc_id)[0])
        return self._retrieved[row]

    def vector_top_cosine(self, query: str, knowledge_as_of: date, categories=None, undated: str = STRICT) -> float:
        """Highest cosine between the query and any eligible chunk; 0.0 if none is eligible."""
        rows = self._eligible(knowledge_as_of, categories, undated)
        return float((self.vectors[rows] @ self.embedder.encode_query(query)).max()) if len(rows) else 0.0

    def search(self, query: str, knowledge_as_of: date, categories=None, k: int = 5,
               mode: str = "hybrid", undated: str = STRICT, entity_filter: bool = True) -> list[RetrievedPassage]:
        if k < 1:
            raise ValueError("k must be at least 1")
        per_doc: dict[str, int] = {}
        out = []
        for hit in self.ranked(query, knowledge_as_of, mode, categories, undated, entity_filter):
            r = self.frame.iloc[hit["row"]]
            if per_doc.get(r["doc_id"], 0) >= MAX_PER_DOC:
                continue
            per_doc[r["doc_id"]] = per_doc.get(r["doc_id"], 0) + 1
            out.append(RetrievedPassage(
                doc_id=r["doc_id"], chunk_id=r["chunk_id"], title=r["title"], publisher=r["publisher"],
                url=r["url"], text=r["text"], score=hit["score"],
                published_on=self._published[hit["row"]], index_id=self.index_id,
                source_version=r.get("source_sha256")))
            if len(out) == k:
                break
        return out
