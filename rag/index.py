"""Build and publish the retrieval index (C1: only this workstream writes to index/).

Layout: $AGRIINTEL_DATA_ROOT/index/<index_id>/{chunks.parquet, embeddings.npy, meta.json}.
index_id hashes the chunk texts, their metadata and the embedding model, so a changed corpus
or model gives a new ID. An existing directory with the same ID is reused: that is the embedding cache.
"""
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import Protocol

import numpy as np
import pandas as pd

from rag.chunking import section_chunks
from rag.corpus import ROOT, Document

BGE_MODEL = "BAAI/bge-small-en-v1.5"
BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


class Embedder(Protocol):
    model_id: str

    def encode_documents(self, texts: list[str]) -> np.ndarray: ...
    def encode_query(self, query: str) -> np.ndarray: ...


class BgeEmbedder:
    """BGE small, L2-normalised so a dot product is cosine similarity. Queries get the BGE prefix."""

    def __init__(self, name: str = BGE_MODEL):
        from sentence_transformers import SentenceTransformer
        self._model = SentenceTransformer(name)
        self.model_id = name

    def encode_documents(self, texts):
        return self._model.encode(texts, batch_size=32, normalize_embeddings=True,
                                  convert_to_numpy=True, show_progress_bar=False).astype(np.float32)

    def encode_query(self, query):
        return self._model.encode(BGE_QUERY_PREFIX + query, normalize_embeddings=True,
                                  convert_to_numpy=True).astype(np.float32)


def index_root() -> Path:
    return Path(os.environ.get("AGRIINTEL_DATA_ROOT") or ROOT / "data") / "index"


def current_index_dir(root: Path | None = None) -> Path:
    """The published index to serve: AGRIINTEL_INDEX_ID, else the one named in index/current.json."""
    root = root or index_root()
    index_id = os.environ.get("AGRIINTEL_INDEX_ID")
    if not index_id:
        pointer = root / "current.json"
        if not pointer.exists():
            raise FileNotFoundError(f"no index published: run `python -m rag.build` ({pointer} missing)")
        index_id = json.loads(pointer.read_text())["index_id"]
    path = root / index_id
    if not (path / "meta.json").exists():
        raise FileNotFoundError(f"index {index_id} not found under {root}")
    return path


def publish_current(index_dir: Path) -> None:
    """Atomically point index/current.json at an existing index directory."""
    pointer = index_dir.parent / "current.json"
    tmp = pointer.with_suffix(".json.tmp")
    tmp.write_text(json.dumps({"index_id": index_dir.name}))
    os.replace(tmp, pointer)


def build_index(docs: list[Document], embedder: Embedder, root: Path | None = None,
                chunker=section_chunks) -> Path:
    root = root or index_root()
    rows = []
    for d in docs:
        for c in chunker(d):
            rows.append({"chunk_id": c.chunk_id, "doc_id": d.doc_id, "seq": c.seq, "page": c.page,
                         "title": d.title, "publisher": d.publisher, "url": d.url, "category": d.category,
                         "published_on": d.published_on.isoformat() if d.published_on else None,
                         "retrieved_on": d.retrieved_on.isoformat() if d.retrieved_on else None,
                         "text": c.text, "sha256": c.sha256})
    if not rows:
        raise ValueError("no chunks to index")
    frame = pd.DataFrame(rows)
    ident = hashlib.sha256()
    ident.update(embedder.model_id.encode())
    for r in rows:
        ident.update(f"{r['chunk_id']}|{r['published_on']}|{r['retrieved_on']}|{r['category']}|{r['sha256']}".encode())
    index_id = "idx_" + ident.hexdigest()[:12]
    final = root / index_id
    if final.exists():
        return final
    root.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=index_id + ".", dir=root))
    try:
        vectors = embedder.encode_documents(frame["text"].tolist())
        if vectors.shape[0] != len(frame):
            raise ValueError("embedder returned a different number of vectors than chunks")
        frame.to_parquet(stage / "chunks.parquet", index=False)
        np.save(stage / "embeddings.npy", vectors)
        (stage / "meta.json").write_text(json.dumps({
            "index_id": index_id, "embedding_model": embedder.model_id, "chunks": len(frame),
            "documents": int(frame["doc_id"].nunique()), "dimensions": int(vectors.shape[1]),
            "source_kind": "public"}, indent=2))
        os.replace(stage, final)  # atomic publish; the directory is immutable from here
    except BaseException:
        shutil.rmtree(stage, ignore_errors=True)
        raise
    return final
